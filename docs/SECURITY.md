# Security and privacy notes

Secrets live only in Render's environment settings. Never commit `.env` files, keys or database addresses. The frontend holds no secrets.

## What protects users now

| Protection | Value | Where |
|---|---|---|
| Failed logins, one email from one address | 5 per 15 minutes | `security.py`, `LoginLimiter` |
| Failed logins, one address, any email | 50 per 15 minutes | same |
| New passwords | 8 to 72 characters, stored as bcrypt hashes | `security.py` |
| Login length | 7 days, ended early by "Sign out other devices" or a password change | `make_token`, `session_version` |
| Cookie-only changes from unknown websites | refused | `_block_cross_site` |
| Coach | 5 answers a day, 1,000 characters a message | `server.py` |
| Website security policy | only our own scripts; connects only to our backend | `frontend/vercel.json` |
| API answers | never cached by browsers | `SecurityHeadersMiddleware` |
| Account deletion and password change | ask for the password again, with the same guess limit | `_confirm_password` |

Adding an outside service (analytics, images, another API) means adding its address to `vercel.json`. Otherwise browsers block it.

## Privacy

- **Coach:** the question, recent chat and a summary of the user's finances go to Google Gemini. Email and password don't. The Coach page says this.
- **Pasted messages:** the text is read once and not stored or logged. Only the items the user saves are kept. A website can't read SMS by itself.
- **Hide amounts** covers the screen only. It doesn't encrypt anything.
- **Export** leaves out the password hash and session tokens.
- **Deletion** removes the user's records from every collection in `USER_COLLECTIONS`. Database backups may keep a copy until they expire. An older `checkins` collection is listed in `DEPLOYMENT_CHECKPOINT.md` but not used by today's code. **Owner: check whether it holds personal data**, because deletion doesn't touch it.

## Known limits

1. **Login counters are in memory.** They reset when the server restarts, and each server process counts separately. Keep one process: if you upgrade the Render plan, add `--workers 1` to the start command, because Render can set `WEB_CONCURRENCY` and start several.
2. **The visitor's address** is read from `X-Forwarded-For`, skipping known proxies. This follows community reports, not official Render documentation. Check it in staging (see the checklist in DEPLOYMENT_AND_ROLLBACK.md).
3. **The token is in `localStorage`**, where a malicious script could read it. The security policy is the main defence.
4. **Email addresses aren't verified.** Someone could register with another person's email. If that person later uses Google sign-in, both would share one account. Verification (below) fixes this.
5. **There is no password reset**, because it needs an email service.
6. **Google sign-in depends on Emergent's service** (`demobackend.emergentagent.com`).
7. **The demo password is public** on purpose. The demo account can't be deleted or have its password changed by visitors.

## Planned sign-in upgrade (not started on purpose)

A half-finished change here could lock everyone out, so these are designs only.

**A. Email verification and password reset.** Needs an email provider and a sending domain, which may cost money.
Add `email_verified` to users and a collection of hashed one-time codes: 10-minute life, 5 tries, deleted automatically.
Google sign-in must not join an unverified password account. Reset always says "if this email exists, we sent a code", then raises `session_version`.
*Undo:* stop checking the flag. The extra fields do no harm.

**B. Website and API on one address.** Today they are different sites, so browsers may block the login cookie. Forward `/api` through Vercel, or
use `app.` and `api.` on one domain. Check first that slow Coach answers don't hit Vercel's time limit.
*Undo:* point `REACT_APP_BACKEND_URL` back at Render.

**C. Short logins with refresh tokens, after B.** A 15-minute access token, plus a refresh cookie that changes on each use and is stored hashed.
Two tabs refreshing together must not sign the user out, so the previous refresh token stays valid for about 30 seconds.
The old token type keeps working for 7 days after release. The cookie-only request check becomes essential here.
*Undo:* keep accepting the old token type until C has been stable for a week.

**D. Device list.** Once C exists, each refresh record is a device, so users can see and remove them one by one.
