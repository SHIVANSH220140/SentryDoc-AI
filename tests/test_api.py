import re
import time
import unittest

from tests.helpers import HAS_FASTAPI, VALID_REPORT, png_bytes, tmp_settings

if HAS_FASTAPI:
    from fastapi.testclient import TestClient

    from app import gemini
    from app.main import create_app


def otp_from(app, i=-1):
    return re.search(r"code: (\d{6})", app.state.mailer.outbox[i].text).group(1)


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed")
class ApiTests(unittest.TestCase):
    def setUp(self):
        self.s = tmp_settings(otp_cooldown=0, max_docs_per_user=2)
        self.app = create_app(self.s)
        self.c = TestClient(self.app)
        self._orig = (gemini.analyze, gemini.chat)
        gemini.analyze = lambda pages, model, settings, **k: __import__("copy").deepcopy(VALID_REPORT)
        gemini.chat = lambda *a, **k: "From the document: ok."

    def tearDown(self):
        gemini.analyze, gemini.chat = self._orig

    def login(self, client=None, email="a@example.com"):
        c = client or self.c
        r = c.post("/api/auth/request-otp", json={"email": email, "accept_terms": True, "confirm_adult": True})
        self.assertEqual(r.status_code, 200)
        r = c.post("/api/auth/verify-otp", json={"email": email, "code": otp_from(self.app)})
        self.assertEqual(r.status_code, 200)
        return {"X-CSRF-Token": r.json()["csrf_token"]}

    def upload(self, h, client=None):
        return (client or self.c).post("/api/analyze", headers=h, data={"confirm_authorized": "true"},
                                       files={"file": ("a.png", png_bytes(), "image/png")})

    # ---- auth ----
    def test_unauthorized(self):
        for m, p in [("get", "/api/auth/me"), ("post", "/api/analyze"), ("get", "/api/session/x"), ("post", "/api/chat"), ("get", "/api/account")]:
            self.assertEqual(getattr(self.c, m)(p).status_code, 401, p)

    def test_consent_required_and_generic_response(self):
        r = self.c.post("/api/auth/request-otp", json={"email": "a@example.com", "accept_terms": False, "confirm_adult": True})
        self.assertEqual(r.status_code, 422)
        r1 = self.c.post("/api/auth/request-otp", json={"email": "new@example.com", "accept_terms": True, "confirm_adult": True})
        self.login(email="old@example.com")
        r2 = self.c.post("/api/auth/request-otp", json={"email": "old@example.com", "accept_terms": True, "confirm_adult": True})
        self.assertEqual(r1.json()["message"], r2.json()["message"])  # registered vs not: indistinguishable

    def test_wrong_expired_reused_and_attempt_limit(self):
        self.c.post("/api/auth/request-otp", json={"email": "a@example.com", "accept_terms": True, "confirm_adult": True})
        good = otp_from(self.app)
        bad = "000000" if good != "000000" else "111111"
        self.assertEqual(self.c.post("/api/auth/verify-otp", json={"email": "a@example.com", "code": bad}).status_code, 400)
        self.assertEqual(self.c.post("/api/auth/verify-otp", json={"email": "a@example.com", "code": good}).status_code, 200)
        self.assertEqual(self.c.post("/api/auth/verify-otp", json={"email": "a@example.com", "code": good}).status_code, 400)  # reuse
        self.c.post("/api/auth/request-otp", json={"email": "b@example.com", "accept_terms": True, "confirm_adult": True})
        good = otp_from(self.app)
        bad = "000000" if good != "000000" else "111111"
        for _ in range(self.s.otp_max_attempts + 1):
            self.c.post("/api/auth/verify-otp", json={"email": "b@example.com", "code": bad})
        self.assertEqual(self.c.post("/api/auth/verify-otp", json={"email": "b@example.com", "code": good}).status_code, 400)  # locked

    def test_expired_otp(self):
        self.c.post("/api/auth/request-otp", json={"email": "a@example.com", "accept_terms": True, "confirm_adult": True})
        self.app.state.db._run("UPDATE otps SET expires_at=?", (time.time() - 1,))
        self.assertEqual(self.c.post("/api/auth/verify-otp", json={"email": "a@example.com", "code": otp_from(self.app)}).status_code, 400)

    def test_new_code_invalidates_old(self):
        for _ in range(2):
            self.c.post("/api/auth/request-otp", json={"email": "a@example.com", "accept_terms": True, "confirm_adult": True})
        old, new = otp_from(self.app, 0), otp_from(self.app, 1)
        if old != new:
            self.assertEqual(self.c.post("/api/auth/verify-otp", json={"email": "a@example.com", "code": old}).status_code, 400)

    def test_otp_rate_limit_per_ip(self):
        codes = [self.c.post("/api/auth/request-otp", json={"email": f"u{i}@example.com", "accept_terms": True, "confirm_adult": True}).status_code for i in range(22)]
        self.assertEqual(codes[:20], [200] * 20)
        self.assertEqual(codes[20], 429)

    def test_cookie_flags_session_and_logout(self):
        h = self.login()
        raw = self.c.post("/api/auth/request-otp", json={"email": "z@example.com", "accept_terms": True, "confirm_adult": True})
        self.assertEqual(raw.status_code, 200)
        self.assertEqual(self.c.get("/api/auth/me").status_code, 200)
        self.assertEqual(self.c.post("/api/auth/logout").status_code, 403)  # CSRF enforced
        self.assertEqual(self.c.post("/api/auth/logout", headers=h).status_code, 200)
        self.assertEqual(self.c.get("/api/auth/me").status_code, 401)

    def test_session_cookie_httponly_samesite(self):
        c = TestClient(self.app)
        c.post("/api/auth/request-otp", json={"email": "q@example.com", "accept_terms": True, "confirm_adult": True})
        r = c.post("/api/auth/verify-otp", json={"email": "q@example.com", "code": otp_from(self.app)})
        sc = r.headers["set-cookie"].lower()
        self.assertIn("httponly", sc)
        self.assertIn("samesite=lax", sc)

    def test_session_expiry(self):
        self.login()
        self.app.state.db._run("UPDATE sessions SET expires_at=?", (time.time() - 1,))
        self.assertEqual(self.c.get("/api/auth/me").status_code, 401)

    def test_csrf_and_origin(self):
        h = self.login()
        r = self.c.post("/api/chat", json={"session_id": "x", "message": "hi"})
        self.assertEqual(r.status_code, 403)
        r = self.c.post("/api/chat", json={"session_id": "x", "message": "hi"}, headers={**h, "Origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)

    # ---- documents / privacy ----
    def test_analyze_get_delete_and_chat(self):
        h = self.login()
        r = self.upload(h)
        self.assertEqual(r.status_code, 200, r.text)
        sid = r.json()["session_id"]
        self.assertEqual(self.c.get(f"/api/session/{sid}").status_code, 200)
        self.assertEqual(self.c.get(f"/api/session/{sid}/page/1").headers["content-type"], "image/png")
        self.assertEqual(self.c.get(f"/api/session/{sid}/page/9").status_code, 404)
        self.assertEqual(self.c.post("/api/chat", headers=h, json={"session_id": sid, "message": "What is this?"}).status_code, 200)
        self.assertEqual(self.c.delete(f"/api/session/{sid}", headers=h).status_code, 200)
        self.assertEqual(self.c.get(f"/api/session/{sid}").status_code, 404)

    def test_requires_authorisation_confirmation_and_bad_files(self):
        h = self.login()
        r = self.c.post("/api/analyze", headers=h, data={"confirm_authorized": "false"}, files={"file": ("a.png", png_bytes(), "image/png")})
        self.assertEqual(r.status_code, 422)
        r = self.c.post("/api/analyze", headers=h, data={"confirm_authorized": "true"}, files={"file": ("a.png", b"MZ" + b"0" * 50, "image/png")})
        self.assertEqual(r.status_code, 415)
        r = self.c.post("/api/analyze", headers=h, data={"confirm_authorized": "true"}, files={"file": ("a.png", b"", "image/png")})
        self.assertEqual(r.status_code, 422)

    def test_session_isolation_between_users(self):
        h1 = self.login()
        sid = self.upload(h1).json()["session_id"]
        other = TestClient(self.app)
        h2 = self.login(other, "b@example.com")
        self.assertEqual(other.get(f"/api/session/{sid}").status_code, 404)
        self.assertEqual(other.get(f"/api/session/{sid}/page/1").status_code, 404)
        self.assertEqual(other.delete(f"/api/session/{sid}", headers=h2).status_code, 404)
        self.assertEqual(other.post("/api/chat", headers=h2, json={"session_id": sid, "message": "x"}).status_code, 404)
        self.assertEqual(self.c.get(f"/api/session/{sid}").status_code, 200)

    def test_document_expiry(self):
        h = self.login()
        sid = self.upload(h).json()["session_id"]
        self.app.state.store._s[sid].expires = time.time() - 1
        self.assertEqual(self.c.get(f"/api/session/{sid}").status_code, 404)

    def test_open_document_limit_and_listing(self):
        h = self.login()
        self.upload(h), self.upload(h)
        self.assertEqual(self.upload(h).status_code, 409)
        self.assertEqual(len(self.c.get("/api/session").json()["sessions"]), 2)

    def test_logout_deletes_documents(self):
        h = self.login()
        sid = self.upload(h).json()["session_id"]
        self.c.post("/api/auth/logout", headers=h)
        self.assertNotIn(sid, self.app.state.store._s)

    def test_account_deletion_removes_everything(self):
        h = self.login()
        sid = self.upload(h).json()["session_id"]
        self.assertEqual(self.c.request("DELETE", "/api/account", headers=h, json={"confirm": "no"}).status_code, 422)
        self.assertEqual(self.c.request("DELETE", "/api/account", headers=h, json={"confirm": "DELETE"}).status_code, 200)
        db = self.app.state.db
        self.assertEqual((db.count("users"), db.count("sessions"), db.count("otps")), (0, 0, 0))
        self.assertNotIn(sid, self.app.state.store._s)
        self.assertEqual(self.c.get("/api/auth/me").status_code, 401)

    def test_preferences(self):
        h = self.login()
        self.assertEqual(self.c.put("/api/privacy/preferences", headers=h, json={"preferred_model": "nope"}).status_code, 422)
        m = self.s.allowed_models[1]
        self.assertEqual(self.c.put("/api/privacy/preferences", headers=h, json={"preferred_model": m}).status_code, 200)
        self.assertEqual(self.c.get("/api/privacy/preferences").json()["preferred_model"], m)

    # ---- hygiene ----
    def test_security_headers_and_no_input_echo(self):
        r = self.c.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("default-src 'self'", r.headers["content-security-policy"])
        self.assertEqual(r.headers["x-content-type-options"], "nosniff")
        r = self.c.post("/api/auth/verify-otp", json={"email": "a@example.com", "code": "SECRETSTUFF"})
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("SECRETSTUFF", r.text)

    def test_all_pages_served(self):
        for p in ["/", "/app", "/privacy", "/terms", "/cookies", "/refunds", "/accessibility", "/about", "/static/css/styles.css", "/static/js/app.js"]:
            self.assertEqual(self.c.get(p).status_code, 200, p)

    # ---- history / dashboard / language ----
    def test_history_records_summary_only_and_is_private(self):
        h = self.login()
        self.assertEqual(self.c.get("/api/history").json()["items"], [])
        self.assertEqual(self.upload(h).status_code, 200)
        data = self.c.get("/api/history").json()
        self.assertEqual(data["stats"]["total"], 1)
        item = data["items"][0]
        self.assertEqual((item["filename"], item["document_type"], item["risk_category"]), ("a.png", "Invoice", "elevated"))
        self.assertNotIn("extracted_fields", item)
        self.assertEqual(data["stats"]["flagged"], 1)
        other = TestClient(self.app)
        self.login(client=other, email="b@example.com")
        self.assertEqual(other.get("/api/history").json()["items"], [])
        self.assertEqual(other.delete(f"/api/history/{item['id']}", headers={"X-CSRF-Token": other.get("/api/auth/me").json()["csrf_token"]}).status_code, 404)

    def test_history_delete_and_clear(self):
        h = self.login()
        self.upload(h)
        self.c.delete("/api/session/" + self.c.get("/api/session").json()["sessions"][0]["session_id"], headers=h)
        self.upload(h)
        items = self.c.get("/api/history").json()["items"]
        self.assertEqual(len(items), 2)
        self.assertEqual(self.c.delete(f"/api/history/{items[0]['id']}", headers=h).status_code, 200)
        self.assertEqual(self.c.delete("/api/history", headers=h).json()["deleted"], 1)
        self.assertEqual(self.c.get("/api/history").json()["items"], [])

    def test_language_preference(self):
        h = self.login()
        self.assertIsNone(self.c.get("/api/auth/me").json()["language"])
        self.assertEqual(self.c.put("/api/privacy/preferences", headers=h, json={"language": "hi"}).status_code, 200)
        self.assertEqual(self.c.get("/api/auth/me").json()["language"], "hi")
        self.assertEqual(self.c.put("/api/privacy/preferences", headers=h, json={"language": "xx"}).status_code, 422)
        # setting only the model must not wipe the language, and vice versa
        self.c.put("/api/privacy/preferences", headers=h, json={"preferred_model": self.s.allowed_models[0]})
        self.assertEqual(self.c.get("/api/auth/me").json()["language"], "hi")
        self.c.put("/api/privacy/preferences", headers=h, json={"language": "en"})
        self.assertEqual(self.c.get("/api/auth/me").json()["preferred_model"], self.s.allowed_models[0])

    def test_account_deletion_removes_history(self):
        h = self.login()
        self.upload(h)
        self.assertEqual(self.c.request("DELETE", "/api/account", headers=h, json={"confirm": "DELETE"}).status_code, 200)
        self.assertEqual(self.app.state.db.count("analyses"), 0)


    def test_logs_contain_no_codes(self):
        import logging

        records = []
        h = logging.Handler()
        h.emit = records.append
        logging.getLogger("sentrydoc").addHandler(h)
        logging.getLogger("sentrydoc").setLevel(logging.DEBUG)
        self.login()
        code = otp_from(self.app)
        self.assertFalse(any(code in r.getMessage() for r in records))


if __name__ == "__main__":
    unittest.main()
