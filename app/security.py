"""Authentication primitives: OTPs, tokens, rate limiting."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import defaultdict, deque

_EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")


def normalize_email(raw: str) -> str | None:
    email = (raw or "").strip().lower()
    if len(email) > 254 or not _EMAIL_RE.match(email):
        return None
    return email


def generate_otp() -> str:
    """6-digit code from the OS CSPRNG."""
    return f"{secrets.randbelow(10**6):06d}"


def hash_otp(secret_key: str, email: str, code: str) -> str:
    """Keyed hash (HMAC-SHA256) bound to the email; OTPs are never stored in plaintext."""
    return hmac.new(secret_key.encode(), f"otp:{email}:{code}".encode(), hashlib.sha256).hexdigest()


def check_otp(secret_key: str, email: str, code: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_otp(secret_key, email, code), stored_hash)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Session tokens are high-entropy, so a plain SHA-256 is sufficient at rest."""
    return hashlib.sha256(token.encode()).hexdigest()


class RateLimiter:
    """In-memory sliding window. Single-process only; see SECURITY.md for scaling notes."""

    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= now - window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            if len(self._hits) > 20000:
                self._prune(now, window)
            return True

    def _prune(self, now: float, window: float) -> None:
        for k in [k for k, q in self._hits.items() if not q or q[-1] <= now - window]:
            del self._hits[k]
