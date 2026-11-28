"""Minimal SQLite store: accounts, hashed OTPs, sessions. Never holds documents."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  created_at REAL NOT NULL,
  preferred_model TEXT,
  terms_version TEXT NOT NULL,
  terms_accepted_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS otps(
  email TEXT PRIMARY KEY,
  code_hash TEXT NOT NULL,
  expires_at REAL NOT NULL,
  created_at REAL NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions(
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  csrf TEXT NOT NULL,
  created_at REAL NOT NULL,
  expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS analyses(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at REAL NOT NULL,
  filename TEXT NOT NULL,
  document_type TEXT NOT NULL,
  risk_score INTEGER NOT NULL,
  risk_category TEXT NOT NULL,
  finding_count INTEGER NOT NULL,
  page_count INTEGER NOT NULL,
  model TEXT NOT NULL,
  summary TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_analyses_user ON analyses(user_id, created_at);
"""

HISTORY_LIMIT = 200  # newest entries kept per user


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conn()) as c, c:
            c.executescript(SCHEMA)
            cols = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
            if "language" not in cols:  # migrate databases created before the language preference existed
                c.execute("ALTER TABLE users ADD COLUMN language TEXT")

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return c

    def _run(self, sql: str, args: tuple = ()):
        with closing(self._conn()) as c, c:
            return c.execute(sql, args)

    def _one(self, sql: str, args: tuple = ()):
        with closing(self._conn()) as c:
            return c.execute(sql, args).fetchone()

    # --- OTPs (one active code per email; a new request replaces the old one) ---
    def put_otp(self, email: str, code_hash: str, expires_at: float, now: float) -> None:
        self._run(
            "INSERT OR REPLACE INTO otps(email,code_hash,expires_at,created_at,attempts) VALUES(?,?,?,?,0)",
            (email, code_hash, expires_at, now),
        )

    def get_otp(self, email: str):
        return self._one("SELECT * FROM otps WHERE email=?", (email,))

    def bump_attempts(self, email: str) -> int:
        with closing(self._conn()) as c, c:
            c.execute("UPDATE otps SET attempts=attempts+1 WHERE email=?", (email,))
            r = c.execute("SELECT attempts FROM otps WHERE email=?", (email,)).fetchone()
        return r["attempts"] if r else 10**6

    def delete_otp(self, email: str) -> bool:
        """True only for the caller that actually removed the row (atomic one-time use)."""
        with closing(self._conn()) as c, c:
            return c.execute("DELETE FROM otps WHERE email=?", (email,)).rowcount == 1

    # --- users ---
    def upsert_user(self, email: str, now: float, terms_version: str):
        with closing(self._conn()) as c, c:
            row = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if row is None:
                c.execute(
                    "INSERT INTO users(email,created_at,terms_version,terms_accepted_at) VALUES(?,?,?,?)",
                    (email, now, terms_version, now),
                )
            elif row["terms_version"] != terms_version:
                c.execute(
                    "UPDATE users SET terms_version=?, terms_accepted_at=? WHERE id=?",
                    (terms_version, now, row["id"]),
                )
            return c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()

    def get_user(self, user_id: int):
        return self._one("SELECT * FROM users WHERE id=?", (user_id,))

    def set_model(self, user_id: int, model) -> None:
        self._run("UPDATE users SET preferred_model=? WHERE id=?", (model, user_id))

    def set_language(self, user_id: int, language) -> None:
        self._run("UPDATE users SET language=? WHERE id=?", (language, user_id))

    # --- analysis history (summary only: never page images, extracted fields or chat) ---
    def add_history(self, user_id: int, now: float, filename: str, report: dict, page_count: int, model: str) -> int:
        with closing(self._conn()) as c, c:
            cur = c.execute(
                "INSERT INTO analyses(user_id,created_at,filename,document_type,risk_score,risk_category,"
                "finding_count,page_count,model,summary) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (user_id, now, filename[:120], report["document_type"][:200], int(report["risk_score"]),
                 report["risk_category"], len(report["findings"]), page_count, model, report["summary"][:600]),
            )
            c.execute(
                "DELETE FROM analyses WHERE user_id=? AND id NOT IN "
                "(SELECT id FROM analyses WHERE user_id=? ORDER BY id DESC LIMIT ?)",
                (user_id, user_id, HISTORY_LIMIT),
            )
            return cur.lastrowid

    def list_history(self, user_id: int) -> list:
        with closing(self._conn()) as c:
            rows = c.execute("SELECT * FROM analyses WHERE user_id=? ORDER BY created_at DESC, id DESC", (user_id,)).fetchall()
        return [dict(r) for r in rows]

    def delete_history(self, user_id: int, item_id: int) -> bool:
        with closing(self._conn()) as c, c:
            return c.execute("DELETE FROM analyses WHERE user_id=? AND id=?", (user_id, item_id)).rowcount == 1

    def clear_history(self, user_id: int) -> int:
        with closing(self._conn()) as c, c:
            return c.execute("DELETE FROM analyses WHERE user_id=?", (user_id,)).rowcount

    def delete_user(self, user_id: int) -> None:
        self._run("DELETE FROM analyses WHERE user_id=?", (user_id,))
        self._run("DELETE FROM sessions WHERE user_id=?", (user_id,))
        row = self.get_user(user_id)
        if row:
            self._run("DELETE FROM otps WHERE email=?", (row["email"],))
        self._run("DELETE FROM users WHERE id=?", (user_id,))

    # --- sessions ---
    def create_session(self, token_hash: str, user_id: int, csrf: str, now: float, expires_at: float) -> None:
        self._run(
            "INSERT INTO sessions(token_hash,user_id,csrf,created_at,expires_at) VALUES(?,?,?,?,?)",
            (token_hash, user_id, csrf, now, expires_at),
        )

    def get_session(self, token_hash: str, now: float):
        return self._one(
            "SELECT s.csrf, s.expires_at, u.id AS id, u.email, u.preferred_model, u.language "
            "FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>?",
            (token_hash, now),
        )

    def delete_session(self, token_hash: str) -> None:
        self._run("DELETE FROM sessions WHERE token_hash=?", (token_hash,))

    def purge_expired(self, now: float) -> None:
        self._run("DELETE FROM sessions WHERE expires_at<=?", (now,))
        self._run("DELETE FROM otps WHERE expires_at<=?", (now,))

    def count(self, table: str, where: str = "1=1", args: tuple = ()) -> int:
        assert table in {"users", "otps", "sessions", "analyses"}
        return self._one(f"SELECT COUNT(*) AS n FROM {table} WHERE {where}", args)["n"]
