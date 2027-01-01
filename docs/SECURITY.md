# Security and privacy notes

Secrets live only in Render's environment settings. Never commit `.env` files, keys or database addresses. The frontend holds no secrets.

## What protects users now

| Protection | Value | Where |
|---|---|---|
| Failed logins, one email from one address | 5 per 15 minutes | `security.py`, `LoginLimiter` |
| Failed logins, one address, any email | 50 per 15 minutes | same |
| New passwords | 8 to 72 characters, stored as bcrypt hashes | `security.py` |
| Login length | 7 days, ended early by "Sign out other devices" or a password change | `make_token`, `session_version` |
| Google sign-in on a password account | refused until the password is entered once | `google_session`, `google_link` |
| Login cookies on the live site | `Secure`, `HttpOnly` (plain `http://localhost` is the only exception) | `_set_login_cookie` |
| Mixed credentials | the `Authorization` header decides alone; cookies for two different people are refused | `_authenticate` |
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
- **Deletion** removes the user's records from every collection in the database that stores a `user_id`, not only the ones today's code uses. Backups may keep a copy until they expire. See "How deletion works" below.

## Known limits

1. **Login counters are in memory.** They reset when the server restarts, and each server process counts separately. Keep one process: if you upgrade the Render plan, add `--workers 1` to the start command, because Render can set `WEB_CONCURRENCY` and start several.
2. **The visitor's address** is read from `X-Forwarded-For` only when the connection comes from a trusted proxy. The default is Cloudflare's published addresses plus private networks (Render's router); change it with `TRUSTED_PROXIES`. That Render looks like this comes from community reports, not official documentation, so it **must be checked in staging**. If Render's router had a public address, all visitors would share one login limit. Cloudflare's list can change: compare it with cloudflare.com/ips once a year.
3. **The token is in `localStorage`**, where a malicious script could read it. The security policy is the main defence.
4. **Email addresses aren't verified.** Someone can still register with your address. They can't get into an account you open with Google, and you won't be dropped into theirs, but their account blocks yours until verification exists. See "Google and password accounts".
5. **There is no password reset**, because it needs an email service.
6. **Google sign-in depends on Emergent's service** (`demobackend.emergentagent.com`).
7. **The demo password is public** on purpose. The demo account can't be deleted or have its password changed by visitors.

## Google and password accounts

| Account | What Google sign-in does |
|---|---|
| None with this email | Creates one |
| Created by Google (no password) | Opens it, as before |
| Has a password, never connected | Answers 409 with a 10-minute proof. The website asks for the NugVio password once, then connects them |
| Has a password, connected | Opens it |

Why: registering an email doesn't prove you own it. Connecting needs Google *and* the password, which only the real owner has.
Nothing is merged, moved or deleted. Existing accounts are not changed by the release.

**People this affects:** anyone with a password account who has been using Google is asked for the password once. If they forgot it,
they can't connect, because there is no password reset yet. We can't connect them automatically: a past Google sign-in looks exactly
the same whether the account is theirs or was registered by a stranger.

**What is needed to help them (not built, needs an email service):** send a one-time code to the address. A correct code proves ownership, so it can
(a) set a new password, or (b) for an account registered by someone else, sign out its sessions and remove its password.
What should happen to the stranger's records in (b) is an owner decision. Until then, check identity by hand before changing any account.

## How deletion works

1. The account is marked `deleting`. Every login and token stops working at once.
2. Its random id (no name or email) is noted in `deleted_accounts`.
3. Records are removed from every collection, then the user, then every collection is checked again.
4. A request that was already running checks when it ends, and removes anything it saved.
5. Everything from the last day is checked again 150 seconds later and at each server start. An interrupted deletion is finished then.

If step 1 fails, nothing has changed. After step 1 the deletion can't be undone.

Limits: an old collection that stores people under another name than `user_id` would be missed. No version of this code ever wrote to
`checkins`; `DEPLOYMENT_CHECKPOINT.md` only lists its name. **Owner:** look at one record's field names in it, if it exists.
The database user must be allowed to list collections (the usual `readWrite` role is).

## Planned sign-in upgrade (not started on purpose)

A half-finished change here could lock everyone out, so these are designs only.

**A. Email verification and password reset.** Needs an email provider and a sending domain, which may cost money.
Add `email_verified` to users and a collection of hashed one-time codes: 10-minute life, 5 tries, deleted automatically.
A verified address can then replace the password step when connecting Google. Reset always says "if this email exists, we sent a code", then raises `session_version`.
*Undo:* stop checking the flag. The extra fields do no harm.

**B. Website and API on one address.** Today they are different sites, so browsers may block the login cookie. Forward `/api` through Vercel, or
use `app.` and `api.` on one domain. Check first that slow Coach answers don't hit Vercel's time limit.
*Undo:* point `REACT_APP_BACKEND_URL` back at Render.

**C. Short logins with refresh tokens, after B.** A 15-minute access token, plus a refresh cookie that changes on each use and is stored hashed.
Two tabs refreshing together must not sign the user out, so the previous refresh token stays valid for about 30 seconds.
The old token type keeps working for 7 days after release. The cookie-only request check becomes essential here.
*Undo:* keep accepting the old token type until C has been stable for a week.

**D. Device list.** Once C exists, each refresh record is a device, so users can see and remove them one by one.
