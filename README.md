# SentryDoc AI

AI-assisted, privacy-conscious document risk assessment. Upload a PDF/PNG/JPG; get a risk signal, findings with approximate on-page regions, extracted fields, rule-based metadata observations, grounded Q&A and a downloadable report. It never claims to authenticate a document.

Stack: Python 3.10+, FastAPI, vanilla HTML/CSS/JS, Google Gemini (`google-genai`), PyMuPDF, Pillow, Pydantic, SQLite (accounts only).

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # set GEMINI_API_KEY; EMAIL_PROVIDER=dev prints codes to the server console
uvicorn app.main:get_app --factory --reload
# open http://localhost:8000
```
Run tests: `python -m pytest` (or `python -m unittest discover -s tests -t .`).
Rebuild legal/landing pages after editing `content/*.html`: `python scripts/build_pages.py`.
Find unfilled legal placeholders: `python scripts/check_placeholders.py`.

## Implementation status (honest)
See the table in the delivery message and TESTING.md. In short: the code is complete for the scoped features, but **in the authoring environment (no network) only the dependency-light tests could be executed**; the FastAPI/Pydantic/PyMuPDF/Gemini paths were written and reviewed but not run. Run the full suite yourself first.

## Before you launch
1. Fill every `[PLACEHOLDER]` (`scripts/check_placeholders.py`) and have a lawyer review the policies.
2. Read Google's current Gemini API terms for your tier and update the Privacy Policy accordingly.
3. Resolve the PyMuPDF AGPL licensing question (THIRD_PARTY_AUDIT.md).
4. Generate a lock file and run `pip-audit`.
5. Configure a real email provider and a verified sending domain.
See SETUP.md, SECURITY.md, ARCHITECTURE.md, PRIVACY_IMPLEMENTATION.md, API_DOCUMENTATION.md, TESTING.md, ASSET_LICENSES.md, THIRD_PARTY_AUDIT.md.

## Known limitations
- Document sessions, rate limits live in one process's memory: run a single worker; a restart deletes open documents (a privacy feature, and a scaling limit).
- Self-declared 18+ only; no age verification or parental-consent flow.
- No marketing email, payments, analytics or issuer verification exist (deliberately).
- Detection accuracy has not been measured. `eval/run_eval.py` is provided; no results are claimed.
