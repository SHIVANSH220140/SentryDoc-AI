"""SentryDoc AI - FastAPI application."""
from __future__ import annotations

import hmac
from contextlib import asynccontextmanager
import logging
import re
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import gemini
from .config import POLICY_VERSION, Settings, get_settings
from .db import Database
from .emailer import build_provider, otp_message
from .files import FileError, process_upload
from .metadata import extract_metadata
from .schemas import AccountDelete, ChatRequest, OtpRequest, PreferencesUpdate, VerifyRequest
from .security import RateLimiter, check_otp, generate_otp, hash_otp, hash_token, new_token, normalize_email
from .store import DocStore, TooManyDocuments

log = logging.getLogger("sentrydoc")
STATIC = Path(__file__).resolve().parent.parent / "static"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
PAGES = {
    "/": "index.html", "/app": "app.html", "/privacy": "privacy.html", "/terms": "terms.html",
    "/cookies": "cookies.html", "/refunds": "refunds.html", "/accessibility": "accessibility.html",
    "/about": "about.html",
}


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    s = settings or get_settings()
    db = Database(s.data_dir / "sentrydoc.db")
    store = DocStore(s.doc_ttl, s.max_docs_per_user)
    limiter = RateLimiter()
    mailer = build_provider(s)
    cookie_name = "__Host-sd_session" if s.cookie_secure else "sd_session"

    @asynccontextmanager
    async def lifespan(_app):
        if s.email_provider == "dev":
            log.warning("EMAIL_PROVIDER=dev: verification codes are printed in this terminal and NOT emailed. "
                        "Set EMAIL_PROVIDER=smtp (or resend) in .env to send real emails.")
        else:
            log.info("verification emails will be sent via %s", s.email_provider)
        store.start_cleaner(extra=lambda: db.purge_expired(time.time()))
        yield

    app = FastAPI(
        lifespan=lifespan,
        title="SentryDoc AI",
        docs_url=None if s.is_prod else "/api/docs",
        redoc_url=None,
        openapi_url=None if s.is_prod else "/api/openapi.json",
    )
    app.state.settings, app.state.db, app.state.store, app.state.mailer, app.state.limiter = s, db, store, mailer, limiter



    # ---------- helpers ----------
    def client_ip(request: Request) -> str:
        if s.trust_proxy:
            fwd = request.headers.get("x-forwarded-for", "")
            if fwd:
                return fwd.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def current_user(request: Request) -> dict:
        token = request.cookies.get(cookie_name)
        row = db.get_session(hash_token(token), time.time()) if token else None
        if not row:
            raise HTTPException(401, "Please sign in.")
        if request.method not in SAFE_METHODS and not hmac.compare_digest(request.headers.get("x-csrf-token", ""), row["csrf"]):
            raise HTTPException(403, "Security check failed. Reload the page and try again.")
        user = dict(row)
        user["token_hash"] = hash_token(token)
        return user

    def set_cookie(resp: Response, token: str):
        resp.set_cookie(cookie_name, token, max_age=s.session_ttl, httponly=True, secure=s.cookie_secure, samesite="lax", path="/")

    def clear_cookie(resp: Response):
        resp.delete_cookie(cookie_name, path="/", secure=s.cookie_secure, httponly=True, samesite="lax")

    def user_lang(user: dict, override: Optional[str] = None) -> str:
        lang = override if override in ("en", "hi") else user.get("language")
        return lang if lang in ("en", "hi") else "en"

    def clean_filename(name: str) -> str:
        name = re.sub(r"[\x00-\x1f\x7f]", "", (name or "").replace("\\", "/").split("/")[-1]).strip()
        return name[:120] or "document"

    def session_payload(sess) -> dict:
        return {
            "session_id": sess.id, "expires_at": sess.expires, "page_count": len(sess.pages),
            "report": sess.report, "metadata": sess.metadata, "chat": sess.chat,
        }

    # ---------- middleware ----------
    @app.middleware("http")
    async def guard(request: Request, call_next):
        path, method = request.url.path, request.method
        if path.startswith("/api/") and method not in SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin and urlparse(origin).netloc != request.headers.get("host", ""):
                return JSONResponse({"detail": "Cross-origin request blocked."}, status_code=403)
            length = request.headers.get("content-length")
            if length is not None and not length.isdigit():
                return JSONResponse({"detail": "Bad request."}, status_code=400)
            if path == "/api/analyze":
                if length is None:
                    return JSONResponse({"detail": "Content-Length required."}, status_code=411)
                if int(length) > s.max_upload_bytes + 1024 * 1024:
                    return JSONResponse({"detail": "The file is too large."}, status_code=413)
            elif length and int(length) > 16 * 1024:
                return JSONResponse({"detail": "Request too large."}, status_code=413)
        response = await call_next(request)
        h = response.headers
        h["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; "
            "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        )
        h["X-Content-Type-Options"] = "nosniff"
        h["Referrer-Policy"] = "no-referrer"
        h["X-Frame-Options"] = "DENY"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        if s.is_prod:
            h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if path.startswith("/api/"):
            h["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        fields = sorted({str(e["loc"][-1]) for e in exc.errors() if e.get("loc")})
        return JSONResponse({"detail": "Invalid request.", "fields": fields}, status_code=422)  # never echo input

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        log.error("unhandled %s on %s", type(exc).__name__, request.url.path)
        return JSONResponse({"detail": "Something went wrong. Please try again."}, status_code=500)

    # ---------- auth ----------
    def send_otp(email: str, code: str):
        try:
            mailer.send(otp_message(email, code, s.otp_ttl // 60, s.support_email))
        except Exception as exc:  # the code itself is never logged in real-provider modes
            log.error("otp email FAILED provider=%s type=%s detail=%s", s.email_provider, type(exc).__name__, str(exc)[:300])

    @app.post("/api/auth/request-otp")
    def request_otp(body: OtpRequest, request: Request, bg: BackgroundTasks):
        if not limiter.allow(f"otp-ip:{client_ip(request)}", 20, 3600):
            raise HTTPException(429, "Too many requests. Please try again later.")
        email = normalize_email(body.email)
        if not email:
            raise HTTPException(422, "Enter a valid email address.")
        if not (body.accept_terms and body.confirm_adult):
            raise HTTPException(422, "Accept the Terms and Privacy Policy and confirm you are 18 or older.")
        generic = {"message": f"If the address is valid, a verification code has been sent. It expires in {s.otp_ttl // 60} minutes.",
                   "cooldown_seconds": s.otp_cooldown, "expires_minutes": s.otp_ttl // 60}
        now = time.time()
        existing = db.get_otp(email)
        if existing and now - existing["created_at"] < s.otp_cooldown:
            return generic
        if not limiter.allow(f"otp-email:{email}", 5, 3600):
            return generic
        code = generate_otp()
        db.put_otp(email, hash_otp(s.secret_key, email, code), now + s.otp_ttl, now)
        bg.add_task(send_otp, email, code)
        return generic

    @app.post("/api/auth/verify-otp")
    def verify_otp(body: VerifyRequest, request: Request, response: Response):
        if not limiter.allow(f"verify-ip:{client_ip(request)}", 40, 3600):
            raise HTTPException(429, "Too many attempts. Please try again later.")
        bad = HTTPException(400, "That code is incorrect or has expired. Request a new code.")
        email = normalize_email(body.email)
        if not email:
            raise bad
        row = db.get_otp(email)
        now = time.time()
        if not row or row["expires_at"] <= now:
            if row:
                db.delete_otp(email)
            raise bad
        if db.bump_attempts(email) > s.otp_max_attempts:
            db.delete_otp(email)
            raise bad
        if not check_otp(s.secret_key, email, body.code, row["code_hash"]):
            raise bad
        if not db.delete_otp(email):  # lost a race with a concurrent verification: one-time use
            raise bad
        user = db.upsert_user(email, now, POLICY_VERSION)
        token, csrf = new_token(), new_token()
        db.create_session(hash_token(token), user["id"], csrf, now, now + s.session_ttl)
        set_cookie(response, token)
        return {"email": user["email"], "csrf_token": csrf}

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response):
        token = request.cookies.get(cookie_name)
        if token:
            row = db.get_session(hash_token(token), time.time())
            if row:
                if not hmac.compare_digest(request.headers.get("x-csrf-token", ""), row["csrf"]):
                    raise HTTPException(403, "Security check failed.")
                store.delete_user(row["id"])  # documents do not outlive the sign-in
            db.delete_session(hash_token(token))
        clear_cookie(response)
        return {"ok": True}

    @app.get("/api/auth/me")
    def me(user: dict = Depends(current_user)):
        return {
            "email": user["email"], "csrf_token": user["csrf"],
            "preferred_model": user["preferred_model"] or s.default_model, "language": user.get("language"),
            "models": list(s.allowed_models), "doc_ttl_seconds": s.doc_ttl,
            "max_upload_mb": s.max_upload_bytes // (1024 * 1024), "max_pages": s.max_pages,
            "policy_version": POLICY_VERSION,
        }

    # ---------- analysis ----------
    @app.post("/api/analyze")
    def analyze(
        file: UploadFile = File(...),
        confirm_authorized: bool = Form(False),
        model: Optional[str] = Form(None),
        language: Optional[str] = Form(None),
        user: dict = Depends(current_user),
    ):
        if not confirm_authorized:
            raise HTTPException(422, "Confirm that you are authorised to upload this document.")
        if not limiter.allow(f"analyze:{user['id']}", 10, 3600):
            raise HTTPException(429, "Hourly analysis limit reached. Please try again later.")
        chosen = model or user["preferred_model"] or s.default_model
        if chosen not in s.allowed_models:
            raise HTTPException(422, "Unsupported model.")
        if store.count(user["id"]) >= s.max_docs_per_user:
            raise HTTPException(409, "You have reached the limit of open documents. Delete one first.")
        data = file.file.read(s.max_upload_bytes + 1)
        try:
            processed = process_upload(data, file.filename or "", file.content_type, s)
            meta = extract_metadata(data, processed.kind)
        except FileError as e:
            raise HTTPException(e.status, e.message)
        finally:
            del data
        try:
            report = gemini.analyze(processed.pages, chosen, s, language=user_lang(user, language))
        except gemini.AnalysisError as e:
            raise HTTPException(e.status, e.message)
        try:
            sess = store.create(user["id"], processed.pages, meta, report)
        except TooManyDocuments:
            raise HTTPException(409, "You have reached the limit of open documents. Delete one first.")
        try:
            db.add_history(user["id"], time.time(), clean_filename(file.filename), report, len(processed.pages), chosen)
        except Exception as exc:  # history is a convenience; never fail a finished analysis because of it
            log.error("history save failed type=%s", type(exc).__name__)
        log.info("analysis ok user=%s pages=%d", user["id"], len(processed.pages))
        return session_payload(sess)

    def owned(session_id: str, user: dict):
        sess = store.get(session_id, user["id"])
        if not sess:
            raise HTTPException(404, "Document session not found or expired.")
        return sess

    @app.get("/api/session")
    def list_sessions(user: dict = Depends(current_user)):
        return {"sessions": store.list(user["id"])}

    @app.get("/api/session/{session_id}")
    def get_session(session_id: str, user: dict = Depends(current_user)):
        return session_payload(owned(session_id, user))

    @app.get("/api/session/{session_id}/page/{n}")
    def get_page(session_id: str, n: int, user: dict = Depends(current_user)):
        sess = owned(session_id, user)
        if not 1 <= n <= len(sess.pages):
            raise HTTPException(404, "Page not found.")
        return Response(sess.pages[n - 1], media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.delete("/api/session/{session_id}")
    def delete_session(session_id: str, user: dict = Depends(current_user)):
        if not store.delete(session_id, user["id"]):
            raise HTTPException(404, "Document session not found or expired.")
        return {"deleted": True}

    @app.post("/api/chat")
    def chat(body: ChatRequest, user: dict = Depends(current_user)):
        sess = owned(body.session_id, user)
        if not limiter.allow(f"chat:{user['id']}", 60, 3600):
            raise HTTPException(429, "Hourly chat limit reached. Please try again later.")
        model = user["preferred_model"] if user["preferred_model"] in s.allowed_models else s.default_model
        try:
            answer = gemini.chat(sess.report, sess.chat, body.message, sess.pages, model, s, language=user_lang(user))
        except gemini.AnalysisError as e:
            raise HTTPException(e.status, e.message)
        sess.chat.extend([{"role": "user", "content": body.message}, {"role": "assistant", "content": answer}])
        del sess.chat[:-12]
        return {"answer": answer, "expires_at": sess.expires}

    # ---------- dashboard / history ----------
    @app.get("/api/history")
    def history(user: dict = Depends(current_user)):
        items = db.list_history(user["id"])
        by_cat = {k: 0 for k in ("low", "moderate", "elevated", "high", "inconclusive")}
        scored = [i["risk_score"] for i in items if i["risk_category"] != "inconclusive"]
        for i in items:
            by_cat[i["risk_category"]] = by_cat.get(i["risk_category"], 0) + 1
        return {
            "items": items,
            "stats": {
                "total": len(items), "average_score": round(sum(scored) / len(scored)) if scored else None,
                "by_category": by_cat, "flagged": by_cat["elevated"] + by_cat["high"],
            },
        }

    @app.delete("/api/history/{item_id}")
    def delete_history_item(item_id: int, user: dict = Depends(current_user)):
        if not db.delete_history(user["id"], item_id):
            raise HTTPException(404, "History entry not found.")
        return {"deleted": True}

    @app.delete("/api/history")
    def clear_history(user: dict = Depends(current_user)):
        return {"deleted": db.clear_history(user["id"])}

    # ---------- account & privacy ----------
    @app.get("/api/account")
    def account(user: dict = Depends(current_user)):
        row = db.get_user(user["id"])
        return {
            "email": row["email"], "created_at": row["created_at"],
            "terms_version": row["terms_version"], "terms_accepted_at": row["terms_accepted_at"],
            "open_documents": store.count(user["id"]), "history_count": len(db.list_history(user["id"])),
            "data_held": ["email address", "consent record (version and time)", "preferred model and language",
                          "active sign-in sessions", "analysis history (file name, document type, risk score, summary)"],
        }

    @app.delete("/api/account")
    def delete_account(body: AccountDelete, response: Response, user: dict = Depends(current_user)):
        store.delete_user(user["id"])
        db.delete_user(user["id"])
        clear_cookie(response)
        return {"deleted": True}

    @app.get("/api/privacy/preferences")
    def get_prefs(user: dict = Depends(current_user)):
        return {"preferred_model": user["preferred_model"] or s.default_model, "allowed_models": list(s.allowed_models),
                "language": user.get("language")}

    @app.put("/api/privacy/preferences")
    def put_prefs(body: PreferencesUpdate, user: dict = Depends(current_user)):
        sent = body.model_fields_set
        if body.preferred_model is not None and body.preferred_model not in s.allowed_models:
            raise HTTPException(422, "Unsupported model.")
        if "preferred_model" in sent:
            db.set_model(user["id"], body.preferred_model)
        if "language" in sent:
            db.set_language(user["id"], body.language)
        row = db.get_user(user["id"])
        return {"preferred_model": row["preferred_model"] or s.default_model, "language": row["language"]}

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    # ---------- static ----------
    def page_route(filename: str):
        def handler():
            return FileResponse(STATIC / filename, media_type="text/html")
        return handler

    for route, fname in PAGES.items():
        app.add_api_route(route, page_route(fname), methods=["GET"], include_in_schema=False)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def get_app() -> FastAPI:  # uvicorn app.main:get_app --factory
    return create_app()
