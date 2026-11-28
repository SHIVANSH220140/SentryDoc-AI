# Testing
Run: `pip install -r requirements-dev.txt && python -m pytest -q`.
| Area | File | Authoring-environment result |
|---|---|---|
| OTP crypto, email normalisation, rate limiter, DB OTP/session/consent/deletion, document store isolation/expiry/limits | tests/test_security.py | **Executed, passed** |
| Upload validation, EXIF rotation, transparency, resize, oversize, spoofed extension/MIME, corruption (images) | tests/test_files.py | **Executed, passed** (PDF test skipped: PyMuPDF unavailable offline) |
| Metadata rules and extraction | tests/test_metadata.py | **Executed, passed** |
| Schema validation (bbox, unexpected/missing fields), Gemini retry/backoff, quota/key/timeout mapping, malformed output, prompt-injection handling (mocked model) | tests/test_ai.py | Written; **skipped (pydantic not installed offline) — not run** |
| Auth flows, CSRF/Origin, cookie flags, expiry, session isolation, deletion, headers, page serving, log inspection (mocked model) | tests/test_api.py | Written; **skipped (fastapi/httpx not installed offline) — not run** |
62 tests discovered, 25 executed and passing, 37 skipped for missing packages. Do not treat the skipped tests as passing.
Not done: real Gemini calls, real email delivery, browser/keyboard testing, screen-reader testing, contrast measurement tool run, load testing, detection accuracy (`eval/run_eval.py` needs your dataset).
Accessibility manual checklist: Tab through every screen; operate boxes/findings with Enter/Space; confirm focus ring visible; zoom to 200–400%; test with NVDA/VoiceOver; run axe/Lighthouse; check contrast of the palette in `styles.css`.
