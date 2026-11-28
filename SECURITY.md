# Security summary
Review against OWASP Top 10; status of each control (implemented ≠ penetration-tested).
| Risk | Control | Verified in authoring env? |
|---|---|---|
| Broken authentication | CSPRNG 6-digit OTP, HMAC-SHA256 keyed hash, 10 min expiry, 5 attempts, one-time atomic consume, 60 s cooldown, per-IP and per-email limits, generic responses | Logic tests ran (db/crypto); API tests written, not run |
| Session theft / CSRF | HttpOnly, SameSite=Lax, `__Host-`+Secure in prod, hashed token at rest, CSRF header, Origin check, no tokens in localStorage | Written, not run |
| Broken access control | Every document endpoint needs session + ownership; foreign IDs return 404 | Store logic tested; API tests not run |
| Unrestricted upload | Extension + magic-byte + MIME agreement, size/page/pixel caps, encrypted PDFs rejected, render pixel cap, decompression-bomb limit | Image paths tested; PDF path not run (PyMuPDF missing) |
| XSS | CSP `script-src 'self'`, no inline script/style, all dynamic text via `textContent`, report download HTML-escaped | Not browser-tested |
| Injection (SQL) | Parameterised queries only | Tested via db tests |
| SSRF / path traversal | No user-supplied URLs fetched; no user-supplied paths; filenames are never stored or used | By design |
| Resource exhaustion | Limits above, 3 open docs/user, hourly analyze/chat limits, Content-Length checks (**add proxy body limit**) | Partly |
| Sensitive exposure | No document/OTP/filename logging; generic errors; validation errors never echo input; `Cache-Control: no-store` on API | Test written |
| Prompt injection | Untrusted-data instructions, no model tools, strict schema, output rendered as text. This is mitigation, not a guarantee | Schema test ran only with pydantic (not available) |
| Headers | CSP, nosniff, no-referrer, frame denial, COOP, Permissions-Policy, HSTS (prod) | Test written |
Known gaps: in-memory limiter (single process); dev email provider prints codes (dev only); OTP-by-email inherits mailbox security; no audit of dependencies (run `pip-audit`); no external pentest; the `GET /api/session/{id}/page/{n}` response is `no-store` but remains in the user's browser memory while viewed.
Report vulnerabilities to <span>[SECURITY CONTACT]</span>.
