# API
JSON unless noted. Non-GET requests need cookie + `X-CSRF-Token` (from verify-otp / `GET /api/auth/me`). Errors: `{"detail": "..."}`.
| Method & path | Auth | Notes |
|---|---|---|
| POST `/api/auth/request-otp` | – | `{email, accept_terms:true, confirm_adult:true}` → 200 generic message (same whether registered or not); 422 invalid; 429 IP limit |
| POST `/api/auth/verify-otp` | – | `{email, code}` → sets cookie, `{email, csrf_token}`; 400 generic failure |
| POST `/api/auth/logout` | cookie+CSRF | Deletes session and open documents |
| GET `/api/auth/me` | ✔ | profile, models, limits, csrf |
| POST `/api/analyze` | ✔ | multipart: `file`, `confirm_authorized=true`, optional `model` → `{session_id, expires_at, page_count, report, metadata, chat}`. 413/415/422 file errors, 409 open-doc limit, 429 rate/quota, 502/503 provider |
| GET `/api/session` | ✔ | list your open sessions (added; needed to restore the UI after reload) |
| GET `/api/session/{id}` | ✔ owner | session payload |
| GET `/api/session/{id}/page/{n}` | ✔ owner | `image/png` (added; serves page previews) |
| DELETE `/api/session/{id}` | ✔ owner | immediate deletion |
| POST `/api/chat` | ✔ owner | `{session_id, message}` → `{answer, expires_at}` |
| GET `/api/account` | ✔ | data held about you |
| DELETE `/api/account` | ✔ | `{confirm:"DELETE"}` deletes account + sessions + documents |
| GET/PUT `/api/privacy/preferences` | ✔ | `{preferred_model}` |
| GET `/api/health` | – | liveness |
`POST /api/privacy/deletion-request` from the original brief is intentionally **not** implemented: deletion is self-serve and immediate via `DELETE /api/account`. Interactive docs at `/api/docs` are disabled in production.
Report schema: see `app/schemas.py` (`Report`, `Finding`; bbox `[ymin,xmin,ymax,xmax]` 0–1000).
