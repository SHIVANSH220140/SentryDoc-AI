"""In-memory, per-user, auto-expiring document sessions. Nothing is written to disk."""
from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field


class TooManyDocuments(Exception):
    pass


@dataclass
class DocSession:
    id: str
    user_id: int
    created: float
    expires: float
    pages: list
    metadata: list
    report: dict | None = None
    chat: list = field(default_factory=list)


class DocStore:
    def __init__(self, ttl: int, max_per_user: int):
        self.ttl, self.max_per_user = ttl, max_per_user
        self._s: dict[str, DocSession] = {}
        self._lock = threading.Lock()
        self._started = False

    def count(self, user_id: int) -> int:
        now = time.time()
        with self._lock:
            return sum(1 for s in self._s.values() if s.user_id == user_id and s.expires > now)

    def list(self, user_id: int) -> list:
        now = time.time()
        with self._lock:
            return [{"session_id": s.id, "expires_at": s.expires, "page_count": len(s.pages)}
                    for s in self._s.values() if s.user_id == user_id and s.expires > now]

    def create(self, user_id: int, pages: list, metadata: list, report: dict) -> DocSession:
        now = time.time()
        with self._lock:
            live = sum(1 for s in self._s.values() if s.user_id == user_id and s.expires > now)
            if live >= self.max_per_user:
                raise TooManyDocuments()
            sid = secrets.token_urlsafe(18)
            sess = DocSession(sid, user_id, now, now + self.ttl, pages, metadata, report)
            self._s[sid] = sess
            return sess

    def get(self, sid: str, user_id: int):
        """Foreign or expired sessions look identical to missing ones (no existence oracle)."""
        with self._lock:
            s = self._s.get(sid)
            if s is None or s.user_id != user_id:
                return None
            if s.expires <= time.time():
                self._wipe(sid)
                return None
            return s

    def _wipe(self, sid: str) -> None:
        s = self._s.pop(sid, None)
        if s:
            s.pages.clear()
            s.chat.clear()
            s.report = None
            s.metadata = []

    def delete(self, sid: str, user_id: int) -> bool:
        with self._lock:
            s = self._s.get(sid)
            if s is None or s.user_id != user_id:
                return False
            self._wipe(sid)
            return True

    def delete_user(self, user_id: int) -> int:
        with self._lock:
            ids = [i for i, s in self._s.items() if s.user_id == user_id]
            for i in ids:
                self._wipe(i)
            return len(ids)

    def purge(self) -> int:
        now = time.time()
        with self._lock:
            ids = [i for i, s in self._s.items() if s.expires <= now]
            for i in ids:
                self._wipe(i)
            return len(ids)

    def start_cleaner(self, interval: int = 30, extra=None) -> None:
        if self._started:
            return
        self._started = True

        def loop():
            while True:
                time.sleep(interval)
                self.purge()
                if extra:
                    extra()

        threading.Thread(target=loop, daemon=True, name="doc-cleaner").start()
