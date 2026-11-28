# Privacy implementation
| Promise (as shown to users) | Mechanism | Code |
|---|---|---|
| Documents not stored permanently / not in a DB | Page bytes only in `DocStore` dict | `app/store.py` |
| Auto-delete after 30 min | `expires` check on every access + cleaner thread every 30 s | `store.py` |
| Delete immediately | `DELETE /api/session/{id}`, logout, delete-all, account deletion | `main.py` |
| User isolation | `user_id` ownership check; mismatches look like 404 | `store.get` |
| No document content in logs | Logging uses event names/ids/error class only; filenames never stored | `main.py`, `gemini.py` |
| Minimal data | users(email, consent version/time, preferred model) only; no DOB/phone/address; age is a checkbox, not stored data | `db.py` |
| Account deletion | Removes user, sessions, OTP row, in-memory docs synchronously, then reports success | `db.delete_user` |
| Third-party disclosure | Gemini receives page images; email provider receives address+code | Privacy Policy |
Not claimed: that Google does not retain or train on data (depends on API tier/terms — operator must check); that backups are absent (operator-specific); age verification; DPDP compliance (needs legal review).
Consent records: version + timestamp at account creation/new policy version. Marketing email is not implemented, so no marketing consent exists.
Cookies: one necessary cookie; dismissal of the informational notice in localStorage (see /cookies).
