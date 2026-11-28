# Setup
1. **Python**: 3.10+ (developed against 3.12). `python --version`.
2. **Install**: `pip install -r requirements-dev.txt`.
3. **Gemini**: create a key in Google AI Studio, put it in `.env` as `GEMINI_API_KEY`. Confirm the model names in `ALLOWED_MODELS` exist for your key; edit if not.
4. **Email**: development uses `EMAIL_PROVIDER=dev` (prints the message, including the code, to the server's stderr; refused in production). For real delivery:
   - Resend: `EMAIL_PROVIDER=resend`, `RESEND_API_KEY`, `EMAIL_FROM` on a verified domain.
   - SMTP: `EMAIL_PROVIDER=smtp`, `SMTP_HOST/PORT/USER/PASSWORD` (port 587 = STARTTLS, 465 = SSL). `EMAIL_FROM` defaults to `SMTP_USER`. For Gmail use `smtp.gmail.com`, your full address as `SMTP_USER`, and an App Password (Google Account → Security → 2-Step Verification → App passwords) as `SMTP_PASSWORD`.
   - In `.env`, never put a `# comment` on the same line as an empty value (`EMAIL_FROM=   # note`): python-dotenv reads the comment as the value. Put comments on their own line.
   - The app refuses to start with `EMAIL_PROVIDER=smtp` and missing credentials, and logs the real SMTP error if sending fails.
   Add another provider by subclassing `EmailProvider` in `app/emailer.py`.
5. **Run**: `uvicorn app.main:get_app --factory --reload`.
6. **Database**: none to install; SQLite file is created at `DATA_DIR/sentrydoc.db`. Persist `DATA_DIR` on a volume if you want accounts to survive redeploys.

## Deployment
- Container: `docker build -t sentrydoc . && docker run -p 8000:8000 --env-file .env -v sentrydoc-data:/srv/data sentrydoc` (set `APP_ENV=production`; production validates `SECRET_KEY`, `GEMINI_API_KEY`, `SUPPORT_EMAIL`, `EMAIL_FROM` and a non-dev email provider).
- Any host that runs a container or `uvicorn` works (Render, Railway, Fly.io, a VPS). Nothing is pre-configured. Requirements: HTTPS termination, **one worker**, a persistent disk for `DATA_DIR`.
- Set a request-body limit at the proxy (e.g. nginx `client_max_body_size 16m`). The app checks `Content-Length`, but the multipart parser spools bodies before endpoint code runs, so a proxy limit is the real defence against oversize/chunked uploads.
- Set `TRUST_PROXY=true` only if the proxy overwrites `X-Forwarded-For`.
- Log retention is set in your host's settings; state it in the Privacy Policy.

## Gemini errors: 503 "high demand" and 504 "deadline exceeded"
These come from Google, not from this app. A 504 usually means the request ran past `GEMINI_TIMEOUT_SECONDS`; a 503 means the model is overloaded.
The app now (1) retries 503/429 with backoff, (2) switches at once to the next model in `GEMINI_FALLBACK_MODELS` on a timeout, overload or unknown-model error, (3) sends page images at most `GEMINI_IMAGE_SIDE` px on the long edge (stored pages keep full size) and (4) allows `GEMINI_TIMEOUT_SECONDS` (default 120).
Auth errors (403) and bad requests are never retried or switched. Check that `DEFAULT_MODEL` / `ALLOWED_MODELS` are real model names for your key; an unknown name is treated as unavailable and the fallback models are used.
Optional speed-up: `GEMINI_THINKING_BUDGET=0` (only on models that allow disabling thinking; otherwise leave -1).
