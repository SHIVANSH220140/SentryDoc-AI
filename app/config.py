"""Central configuration. All secrets come from environment variables."""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

try:  # python-dotenv is optional at runtime
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

POLICY_VERSION = "2026-11-28-draft"


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        raise RuntimeError(f"{name} must be an integer")


def _bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes"}


@dataclass(frozen=True)
class Settings:
    env: str
    secret_key: str
    gemini_api_key: str
    default_model: str
    allowed_models: tuple
    data_dir: Path
    doc_ttl: int
    otp_ttl: int
    otp_max_attempts: int
    otp_cooldown: int
    session_ttl: int
    max_upload_bytes: int
    max_pages: int
    render_dpi: int
    max_image_side: int
    max_docs_per_user: int
    email_provider: str
    email_from: str
    resend_api_key: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    trust_proxy: bool
    support_email: str
    gemini_timeout_ms: int = 120_000
    gemini_fallback_models: tuple = ("gemini-2.5-flash", "gemini-2.5-flash-lite")
    gemini_image_side: int = 1800  # longest side of page images SENT to Gemini (stored/display pages keep full size)
    gemini_thinking_budget: int = -1  # -1 = do not send; 0 disables thinking on models that allow it (opt-in)

    @property
    def is_prod(self) -> bool:
        return self.env == "production"

    @property
    def cookie_secure(self) -> bool:
        return self.is_prod


def load_settings(**overrides) -> Settings:
    env = os.environ.get("APP_ENV", "development").lower()
    secret = os.environ.get("SECRET_KEY", "")
    if not secret and env != "production":
        secret = secrets.token_urlsafe(48)  # ephemeral: dev sessions reset on restart
    models = tuple(
        m.strip()
        for m in os.environ.get(
            "ALLOWED_MODELS", "gemini-2.5-flash-lite,gemini-2.5-flash,gemini-2.5-pro"
        ).split(",")
        if m.strip()
    )
    s = Settings(
        env=env,
        secret_key=secret,
        gemini_api_key=os.environ.get("GEMINI_API_KEY", ""),
        default_model=os.environ.get("DEFAULT_MODEL", models[0]),
        allowed_models=models,
        data_dir=Path(os.environ.get("DATA_DIR", "./data")),
        doc_ttl=_int("DOC_TTL_SECONDS", 1800),
        otp_ttl=_int("OTP_TTL_SECONDS", 600),
        otp_max_attempts=_int("OTP_MAX_ATTEMPTS", 5),
        otp_cooldown=_int("OTP_COOLDOWN_SECONDS", 60),
        session_ttl=_int("SESSION_TTL_SECONDS", 8 * 3600),
        max_upload_bytes=_int("MAX_UPLOAD_MB", 15) * 1024 * 1024,
        max_pages=_int("MAX_PAGES", 10),
        render_dpi=_int("RENDER_DPI", 150),
        max_image_side=_int("MAX_IMAGE_SIDE", 2200),
        max_docs_per_user=_int("MAX_DOCS_PER_USER", 3),
        email_provider=os.environ.get("EMAIL_PROVIDER", "dev").lower(),
        email_from=os.environ.get("EMAIL_FROM", ""),
        resend_api_key=os.environ.get("RESEND_API_KEY", ""),
        smtp_host=os.environ.get("SMTP_HOST", ""),
        smtp_port=_int("SMTP_PORT", 587),
        smtp_user=os.environ.get("SMTP_USER", ""),
        smtp_password=os.environ.get("SMTP_PASSWORD", ""),
        trust_proxy=_bool("TRUST_PROXY"),
        support_email=os.environ.get("SUPPORT_EMAIL", ""),
        gemini_timeout_ms=_int("GEMINI_TIMEOUT_SECONDS", 120) * 1000,
        gemini_fallback_models=tuple(
            m.strip() for m in os.environ.get("GEMINI_FALLBACK_MODELS", "gemini-2.5-flash,gemini-2.5-flash-lite").split(",") if m.strip()
        ),
        gemini_image_side=_int("GEMINI_IMAGE_SIDE", 1800),
        gemini_thinking_budget=_int("GEMINI_THINKING_BUDGET", -1),
    )
    if overrides:
        s = replace(s, **overrides)
    if not s.email_from and s.smtp_user:
        s = replace(s, email_from=s.smtp_user)  # most SMTP servers (e.g. Gmail) require From == login
    validate(s)
    return s


def validate(s: Settings) -> None:
    if s.default_model not in s.allowed_models:
        raise RuntimeError("DEFAULT_MODEL must be listed in ALLOWED_MODELS")
    if s.email_provider not in {"dev", "resend", "smtp"}:
        raise RuntimeError(f"Unknown EMAIL_PROVIDER '{s.email_provider}' (use dev, resend or smtp)")
    if s.email_provider == "smtp" and not (s.smtp_host and s.smtp_user and s.smtp_password):
        raise RuntimeError("EMAIL_PROVIDER=smtp needs SMTP_HOST, SMTP_USER and SMTP_PASSWORD in .env")
    if s.email_provider == "resend" and not (s.resend_api_key and s.email_from):
        raise RuntimeError("EMAIL_PROVIDER=resend needs RESEND_API_KEY and EMAIL_FROM in .env")
    if s.is_prod:
        problems = []
        if len(s.secret_key) < 32:
            problems.append("SECRET_KEY must be set (>=32 chars)")
        if s.email_provider == "dev":
            problems.append("EMAIL_PROVIDER=dev is not allowed in production")
        if not s.gemini_api_key:
            problems.append("GEMINI_API_KEY is required")
        if not s.support_email or not s.email_from:
            problems.append("SUPPORT_EMAIL and EMAIL_FROM are required")
        if problems:
            raise RuntimeError("; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return load_settings()
