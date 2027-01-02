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
| Email codes | 8 digits, 10 minutes, 5 tries, work once | `email_codes.py` |
| Emails to one address | 1 a minute, 5 an hour, 20 a day | `email_codes.py` |
| One visitor | 30 code requests and 60 code tries an hour | `email_codes.py` |
| Cookie-only changes from unknown websites | refused | `_block_cross_site` |
| Coach | 5 answers a day, 1,000 characters a message | `server.py` |
| Requests from one user | 300 a minute | `request_limiter` |
| New accounts from one address | 60 an hour | `register_limiter` |
| Size of one request | 256 KB | `BodyLimitMiddleware` |
| Records per user | 50 to 100 goals, debts, bills and so on | `LIMITS` |
| Websites that may use the API with a login | only those in `CORS_ORIGINS`; `*` is ignored | `allowed_origins` |
| API documentation page | off, unless `ENABLE_API_DOCS=1` | `server.py` |
| Website security policy | only our own scripts; connects only to our backend | `frontend/vercel.json` |
| API answers | never cached by browsers | `SecurityHeadersMiddleware` |
| Account deletion and password change | ask for the password again, with the same guess limit | `_confirm_password` |

Adding an outside service (analytics, images, another API) means adding its address to `vercel.json`. Otherwise browsers block it.

## Privacy

- **Coach:** the question, recent chat and a summary of the user's finances go to Google Gemini. Email and password don't. **Nothing is sent before the user says yes** and confirms being 18 or older. The server checks this, not only the page. "Stop sharing" on the Coach page takes it back. Google's free service may use and read what it gets, so real users need a billed project: [PRIVACY_AND_REGULATION.md](PRIVACY_AND_REGULATION.md).
- **Pasted messages:** the text is read once and not stored or logged. Only the items the user saves are kept. A website can't read SMS by itself.
- **Hide amounts** covers the screen only. It doesn't encrypt anything.
- **Export** leaves out the password hash and session tokens.
- **Deletion** removes the user's records from every collection in the database that stores a `user_id`, not only the ones today's code uses. Backups may keep a copy until they expire. See "How deletion works" below.

## Known limits

1. **Login and speed counters are in memory.** They reset when the server restarts, and each server process counts separately. Keep one process: if you upgrade the Render plan, add `--workers 1` to the start command, because Render can set `WEB_CONCURRENCY` and start several.
2. **The visitor's address** is read from `X-Forwarded-For` only when the connection comes from a trusted proxy. The default is Cloudflare's published addresses plus private networks (Render's router); change it with `TRUSTED_PROXIES`. That Render looks like this comes from community reports, not official documentation, so it **must be checked in staging**. If Render's router had a public address, all visitors would share one login limit. Cloudflare's list can change: compare it with cloudflare.com/ips once a year.
3. **The token is in `localStorage`**, where a malicious script could read it. The security policy is the main defence.
4. **Older accounts have unconfirmed emails**, and so do new ones while email is off. See "Email codes".
5. **Email is off** until the owner approves it (Resend, see DEPLOYMENT_AND_ROLLBACK.md). Until then there is no password reset, new emails aren't verified, and sign-up says when an email is already registered.
   A stranger can also use up the hourly emails for someone's address. The owner then waits up to an hour (a day at worst). Codes already sent keep working.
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

**People this affects:** anyone with a password account who has been using Google is asked for the password once. We can't connect them
automatically: a past Google sign-in looks the same whether the account is theirs or was registered by a stranger.
If they forgot it, they choose "Get a code by email" and set a new password. Google is connected in the same step, but only if the same browser
has just proved that Google account too. A reset alone never connects Google. This needs email to be switched on.

## Email codes

**Sign-up.** Nothing is saved as an account until the code comes back, so nobody can register or reserve an address they can't read.
**Forgotten password.** The code sets a new password. In one database step this also signs out every device, makes all other reset codes useless and confirms the email. A security notice follows. If sending it fails, it is sent at the next server start.

| Attack | What stops it |
|---|---|
| Guessing | 5 tries per code, counted before comparing, so many guesses at once don't help |
| Using a code twice, or many requests at once | The code is deleted in one step; only one request gets it |
| Signing up with the victim's address and waiting for them to confirm | Each page has its own secret ticket. A code works only with the page that asked for it, so the victim's code can't finish the stranger's sign-up |
| Finding out who has an account | Same answer and same work for every address. Only the email says which case it was |
| Stealing the database | Only keyed hashes of codes, tickets, addresses in counters and IPs are stored. A waiting sign-up (30 minutes) holds its email, name and bcrypt password hash |
| Reading logs | Codes, addresses and provider replies are never logged |
| Flooding | The limits above, and a daily total that keeps you inside the free plan |

**Older accounts** (made before email codes, or while email is off) keep working with no change and no deadline. But we don't know that their email belongs to the person
who entered the data: a stranger may have typed it. So **a code sent to that address never opens or resets such an account**. The email explains this instead.

| Situation | What happens |
|---|---|
| They know the password | Log in, then Settings → "Confirm your email". From then on, reset by email works |
| They use Google on that account already | Keeps working |
| They forgot the password and never confirmed | **No way in.** Safe, but hard on a real owner |

Before switching email on: announce it, and ask people to confirm in Settings first. No change to the database is needed, and switching email off again undoes it.
**A decision for the owner:** later, someone who proves the mailbox could *start fresh*: the old account is set aside unopened, and they get an empty one. Not built, because it makes old records unreachable. Never reset such an account by hand because someone asks: you can't tell who they are.

A code proves someone can read the mailbox, so a stolen mailbox can still reset a confirmed account. That is true of every site with email recovery.

The code is in `email_codes.py` (rules), `emailer.py` (providers and wording) and "EMAIL CODES" in `server.py`.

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

**A. Email verification and password reset.** Built. See "Email codes".

**B. Website and API on one address.** Today they are different sites, so browsers may block the login cookie. Forward `/api` through Vercel, or
use `app.` and `api.` on one domain. Check first that slow Coach answers don't hit Vercel's time limit.
*Undo:* point `REACT_APP_BACKEND_URL` back at Render.

**C. Short logins with refresh tokens, after B.** A 15-minute access token, plus a refresh cookie that changes on each use and is stored hashed.
Two tabs refreshing together must not sign the user out, so the previous refresh token stays valid for about 30 seconds.
The old token type keeps working for 7 days after release. The cookie-only request check becomes essential here.
*Undo:* keep accepting the old token type until C has been stable for a week.

**D. Device list.** Once C exists, each refresh record is a device, so users can see and remove them one by one.
