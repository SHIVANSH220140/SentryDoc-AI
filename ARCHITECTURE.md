# Architecture
```
Browser (vanilla JS) ──HTTPS──▶ FastAPI (app/main.py)
   static pages + app.js          ├─ auth: security.py (OTP/HMAC, tokens, rate limiter) + db.py (SQLite) + emailer.py
                                  ├─ files.py   validate (extension + magic bytes + MIME), render PDF/image → PNG pages
                                  ├─ metadata.py deterministic observations (context only)
                                  ├─ gemini.py  multimodal analysis + grounded chat, retries, error mapping
                                  ├─ schemas.py strict Pydantic validation of model output and requests
                                  └─ store.py   in-memory per-user document sessions, TTL 30 min, cleaner thread
```
- **Persistent (SQLite):** users (email, consent version/time, preferred model), hashed OTPs, hashed session tokens. **Never documents.**
- **Memory only:** page PNGs, report, metadata, chat history. Wiped on delete, expiry, logout, account deletion, restart.
- **Auth:** email OTP → random session token in HttpOnly cookie (`__Host-` prefixed and Secure in production); DB stores its SHA-256. Per-session CSRF token returned in JSON and required in `X-CSRF-Token` on every non-GET; Origin header is also checked.
- **Localisation:** model returns `[ymin,xmin,ymax,xmax]` in 0–1000. The UI positions boxes with percentages over the displayed page image, so resizing/zoom cannot misalign them.
- **Trust boundaries:** document content and model output are untrusted. The model has no tools; its output is schema-validated and rendered with `textContent`.
- **Scaling limit:** rate limiter and document store are per-process. To scale out, move them to Redis and keep documents encrypted and TTL'd there.
