# Third-party inventory
Licences below are from my knowledge of each project and **must be verified** against the installed versions (`pip-licenses`). Versions are ranges in requirements.txt; no vulnerability scan was possible offline — run `pip-audit`.
| Component | Purpose | Licence (verify) | Sees user data? | Sends data out? | Needed? | Concern |
|---|---|---|---|---|---|---|
| FastAPI / Starlette | web framework | MIT / BSD-3 | yes (requests) | no | yes | – |
| Uvicorn | ASGI server | BSD-3 | yes | no | yes | – |
| python-multipart | upload parsing | Apache-2.0 | yes (uploads) | no | yes | keep patched; body-size limit at proxy |
| Pydantic | validation | MIT | yes | no | yes | – |
| google-genai | Gemini SDK | Apache-2.0 | document images, prompts | **yes → Google** | yes | data terms depend on API tier |
| PyMuPDF | PDF render/metadata | **AGPL-3.0 or commercial** | documents | no | yes | AGPL obligations apply to network services; either comply (publish corresponding source of your app under AGPL), buy a commercial licence, or swap to a permissively licensed renderer (e.g. pypdfium2) |
| Pillow | image processing | HPND | documents | no | yes | – |
| python-dotenv | .env loading | BSD-3 | no | no | convenience | – |
| Resend API (optional, stdlib urllib) | OTP email | service ToS | email address, code | **yes** | optional | choose one provider |
| SMTP (optional, stdlib) | OTP email | – | email address, code | **yes** | optional | – |
| Dev/test: pytest, httpx | tests | MIT/BSD-3 | no | no | dev only | – |
Frontend: no JS dependencies, no CDN scripts, no external fonts/images, no analytics, no error-monitoring SDK, no ad SDKs, no tracking pixels (the CSP blocks them).
