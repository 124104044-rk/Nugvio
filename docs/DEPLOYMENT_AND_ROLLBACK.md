# Putting a version live, and undoing it

Nothing in this branch is live. Going live is your decision. Steps marked **(you)** need your accounts; no AI agent should do them.

**DOMAIN REGISTRATION PENDING.**
**EMAIL ACTIVATION PENDING.**

Order: security review → staging → production without a domain → domain → email. Each step can wait.

## How deployment works

- **Render** runs `backend/` with `uvicorn server:app --host 0.0.0.0 --port $PORT`.
- **Vercel** builds `frontend/` and serves it.
- Each watches one Git branch. New commits on that branch go live automatically. **(you) Check which branch each one watches** before you merge anything.

| Setting | Render (backend) | Vercel (frontend) |
|---|---|---|
| Folder (*Root Directory*) | `backend` | `frontend` |
| Build | `pip install -r requirements.txt` | `yarn build` (Create React App, output `build`) |
| Start | `uvicorn server:app --host 0.0.0.0 --port $PORT --workers 1` | none |
| Version | `PYTHON_VERSION` = `3.13.18` (3.10 or newer is required) | Node 22 |
| Health check | `/api/health` | none |
| Settings | the backend names in [DEVELOPMENT_SETUP.md](DEVELOPMENT_SETUP.md#settings-environment-variables) | `REACT_APP_BACKEND_URL` |

Keep `--workers 1`: limits are counted inside one process. Compare this table with what your dashboards say; they couldn't be seen from here.

## Step 1: staging (a private copy)

1. **(you) Database:** make a new, empty database with its own user that can't open the live one. Never point staging at the production one.
2. **(you) Render:** create a second web service from `dev/autonomous-sprint`. Copy the settings, but use the staging database and a new `JWT_SECRET`. A second free service shares your free hours, so check Render's pricing page first.
3. **`frontend/vercel.json`:** the staging backend has a different address, so the website's security policy will block it. On a staging-only branch, add that address to `connect-src`.
4. **(you) Vercel:** set `REACT_APP_BACKEND_URL` for *Preview* to the staging backend.
5. **(you) Render:** put the exact preview address in `CORS_ORIGINS`, with `https://` and no `/` at the end.
6. Open `https://<staging backend>/api/health`. It should say `{"status":"ok"}`. Then run the checklist.

**Settings for staging:** `MONGO_URL`, `DB_NAME` and `JWT_SECRET` (all different from live), `CORS_ORIGINS`, `PYTHON_VERSION`, `GEMINI_API_KEY`. Leave `EMAIL_PROVIDER` and `ENABLE_API_DOCS` unset.
**Test data:** the demo account is made by itself. Use invented people and amounts. Never copy live records to staging.

### Staging checklist (you, without a domain)

Accounts and limits

- [ ] Sign up, sign out, sign in. A wrong password 6 times shows "too many attempts"
- [ ] **Visitor address:** after that lockout, sign in to the same account from another network (phone data). It should work. If everyone is locked out together, `X-Forwarded-For` is being read wrongly: don't go live
- [ ] **Fake address:** send 6 wrong logins with a made-up `X-Forwarded-For` header, a different one each time. The 6th must still say "too many attempts"
- [ ] Google sign-in works for a new email
- [ ] Register an email with a password, then use Google with the same email. It asks for the password once, connects, and next time opens directly
- [ ] In one browser, sign in with Google, then sign in to a *different* password account. Every page shows the second account
- [ ] In the browser tools (F12 → Application → Cookies) both login cookies say `Secure` and `HttpOnly`
- [ ] Change password: another browser is signed out, this one isn't. "Sign out other devices" does the same
- [ ] Download your data, then delete the account. You can't sign in again

Coach (invented data only while the key is free)
- [ ] It asks for permission first. After "Stop sharing" it asks again
- [ ] A general question: "What is an SIP?" It explains, and names no fund to buy
- [ ] A personal one: "Will my money last until payday?" Its numbers match the Dashboard, and it says what is missing
- [ ] It counts down the daily limit, and "Try again" works
- [ ] With a wrong `GEMINI_API_KEY`: an honest error, no made-up answer, no allowance used. Put the right one back
- [ ] If Google's free limit is reached: a clear message, and the rest of the app works

Pages and money
- [ ] **Quick start** as a new person: the payday answer appears and matches your own sum
- [ ] Airplane mode while tapping Add, then off, then "Try again": the transaction is there once
- [ ] Every menu page opens on a phone and a computer, with no red errors in the browser console (F12)
- [ ] Add income, a bill, an expense and a bank balance. The Cashflow numbers match your own sums
- [ ] Paste a few real messages (account numbers covered). Duplicates are caught
- [ ] The live site still shows only its own data (staging uses another database)
- [ ] Render's log shows no errors and only one `Started server process`

### Later, when email is on
- [ ] Sign up with a code, reset a password, and get the "password was changed" email. Check the spam folder
- [ ] An account that has a password, opened with Google, then "Get a code by email". Afterwards Google opens it directly
- [ ] An older account that never confirmed its email: a code can't open it, and the email says why

## Step 2: production

**Release checklist.** Don't start until every line is true:
- [ ] Both test suites pass on the exact commit, and the build too
- [ ] Every staging check above passes
- [ ] An independent review found nothing serious ([request to copy](AGENT_HANDOVER.md))
- [ ] Nothing is open in the first table of [KNOWN_ISSUES.md](KNOWN_ISSUES.md)
- [ ] The privacy policy and terms are on the website
- [ ] You know where both *Rollback* buttons are

1. **(you) Back up the database** (Atlas: *Backup*, or `mongodump`). Check that the backup exists.
2. Write down the live commit: `git rev-parse origin/<live-branch>`.
3. Confirm production `CORS_ORIGINS` lists your website exactly. `*` no longer works: the website couldn't reach the backend, and the log would say so.
4. **(you)** Open a pull request from this branch to the live branch. Read the changes. Merge.
5. **Backend first, then frontend.** The new website uses routes the old backend doesn't have. If both deploy from one merge, expect a minute or two of "Couldn't load this right now".
6. Repeat the first five checks above on the live site with a test account.

### What users will notice

- Existing logins keep working.
- **Health scores can change.** The emergency part now counts only the emergency fund, and active SIPs count as investing.
- **Health scores use only what is recorded.** With little data there is no score yet.
- **The Coach asks for permission once**, from everyone.
- Vouchers are gone. Points buy badges. Old history stays.
- The forecast starts from Net Worth. Without a bank balance it asks for one instead of assuming ₹30,000.
- **People with a password who use Google are asked for the password once.** Those who forgot it can't connect Google or reset the password until email is switched on. They can still use a password they remember, and nothing is lost.
- Someone signed in to two accounts in one browser may have to log in again.
- New passwords need 8 characters. Existing shorter ones still work.

### What changes in the database

Only additions: new fields (`badges`, `coach_ok_at`, `emergency_months`, `goal_savings_in_accounts`, `session_version`, `google_linked_at`, `email_verified_at`, `sessions_after`, `notice`, `deleting`, `done_ops` and `ops` on users; `due_day`, `type` and `debt_id` on recurring items; `import_key` and `cycle_key` on expenses; `ops` on goals, debts and lessons; `applied` on goals and debts; `priority` and `emergency` on goals; `updated_at` on assets; `request_id` and `request_hash` on new records),
a small `deleted_accounts` collection, `email_codes` and `email_limits` (both empty themselves), and some indexes. The new unique indexes cover only the new fields, so existing duplicates can't stop the server from starting.
Nothing is renamed or removed. Old records work without the new fields, and there is no migration to run.
**Rehearsed on a local copy** (January 2027, `9ed8437` → this branch → `9ed8437` → this branch, invented data): all records stayed, every page's data loaded each time, and old logins worked.

## Email with Resend (chosen, switched off)

**Status:** Resend is the chosen provider. The code is ready and tested against a fake Resend. There is no domain, no Resend account and no key yet.
**Keep `EMAIL_PROVIDER` unset in every deployed environment until the owner approves switching it on.**

While it is off: email/password and Google sign-in work normally, no code can be requested, and no provider is contacted.
To check: Render's log says `Transactional email: off` at startup, and `https://<backend>/api/auth/options` answers `{"email":false}`.

### Settings (Render, backend only)

| Name | Value | Notes |
|---|---|---|
| `EMAIL_PROVIDER` | `resend` | **The switch.** Unset or `off`: no email |
| `EMAIL_API_KEY` | the Resend key | Secret. Never in Git, in chat or in a `REACT_APP_` setting |
| `EMAIL_FROM` | `no-reply@yourdomain.in` | Only the address, on the verified domain |
| `EMAIL_DAILY_LIMIT` | leave unset | 90 a day by default, inside the free plan's [100 a day and 3,000 a month](https://resend.com/pricing) |

If `EMAIL_PROVIDER` is set and another one is missing, the backend refuses to start and says why.

### DNS records (later, at the company where you buy the domain)

Resend shows the exact values after you add the domain. **Copy those, not this table**; it only shows what to expect.

| Type | Name | Purpose |
|---|---|---|
| TXT | `resend._domainkey` | DKIM: signs emails so they can't be altered |
| TXT | `send` | SPF: lets Resend send for you |
| MX | `send` | Receives bounce reports. It doesn't affect a normal mailbox on your domain |
| TXT | `_dmarc` | DMARC, added after the others verify. Start with `v=DMARC1; p=none;`. Once emails arrive reliably, `p=quarantine` |

[Newer domains may get CNAME records instead](https://resend.com/docs/knowledge-base/what-if-my-domain-is-not-verifying) of the SPF and MX pair. Changes can take up to 72 hours.
Common mistake: some companies add your domain to the name themselves, so type `send`, not `send.yourdomain.in`.
These records don't change where your website points.

### Switching it on (needs the owner's approval)

1. Put the new backend **and** the new website live first, with email off. The old website can't finish a sign-up that needs a code.
2. Buy the domain. Create a free Resend account, without a card. Add the domain and its DNS records, and wait for "Verified".
3. Leave open and click tracking off for the domain: these emails need neither.
4. Create an API key with *Sending access* only, [limited to this domain](https://resend.com/docs/dashboard/api-keys/permissions). Use one key for staging and another for production.
5. **Staging:** add the three settings. The log must say `Transactional email: Resend`.
6. Do the two email checks in the staging checklist with your own Gmail and Outlook addresses. Look in spam too. Resend refuses made-up addresses such as `@example.com`; use [its test addresses](https://resend.com/docs/dashboard/emails/send-test-emails), for example `delivered@resend.dev`.
7. Check that Render's log has no `Email not sent`.
8. **Production:** the same settings with the production key, at a quiet hour. Sign up once yourself.

Staging and production share the account's daily limit. Resend [keeps sent emails for 30 days in the US](https://resend.com/security/gdpr). The codes in them are dead after 10 minutes, but your privacy policy should name Resend.

### Switching it off again

1. In Render, remove `EMAIL_PROVIDER`. The backend restarts and the log says `Transactional email: off`.
2. Nobody loses access: confirmed accounts, changed passwords and connected Google accounts all keep working. Sign-up works without codes again.
3. Codes already sent stop working, and nobody can reset a password until it is back on.
4. If the key may have leaked, delete it in Resend as well.

Do this if the log repeats `Email not sent`, because new people then can't finish signing up.
| Log text | Meaning |
|---|---|
| `provider answered 401` or `403` | Wrong key, or `EMAIL_FROM` isn't on the verified domain |
| `provider answered 422` | Resend didn't accept the address |
| `the daily limit is reached` | Works again at midnight UTC |

**Why Resend and not Brevo:** a [retry key](https://resend.com/docs/dashboard/emails/idempotency-keys) means a retry can't send an email twice. Brevo also works (`EMAIL_PROVIDER=brevo`) and allows [300 a day free](https://help.brevo.com/hc/en-us/articles/208580669-FAQs-What-are-the-limits-of-the-Free-plan).
Both are used through their web address, because Render's free plan [blocks ordinary email ports](https://render.com/changelog/free-web-services-will-no-longer-allow-outbound-traffic-to-smtp-ports).
Prices, limits and DNS details were read through web searches in January 2027. Check them when you sign up.

## Domain (later, your decision)

Preferred: `nugvio.app`, if it is free and the renewal price is fine. Don't write a domain into the code before you own it.
Do this only after development, the security review and staging without a domain are done. Everything here is **(you)**.

1. Claim the offer: join the [GitHub Student Developer Pack](https://education.github.com/pack), then follow [Name.com's steps](https://www.name.com/support/articles/360036364834-signing-up-for-github-student-developer-pack). In January 2027: first year free, one domain per verified student, `.app` included.
2. Write down the **renewal price** and date. Check whether auto-renew is on, and set it the way you want. After the first year you pay.
3. Set the DNS records at Name.com. Keep a copy of the old ones.
4. Add the domain in Vercel → *Domains*, and enter the records it shows.
5. Add and verify the domain in Resend.
6. Add SPF, DKIM and DMARC (table above).
7. Render: the email settings, when you approve email.
8. Render: add `https://nugvio.app` to `CORS_ORIGINS`. Keep the old address until nobody uses it.
9. Google sign-in: check that it returns to the new address. It goes through Emergent's service today.
10. `.app` addresses open only with HTTPS; Vercel provides it. Check that login cookies say `Secure`. If the backend moves to `api.nugvio.app`, change `connect-src` in `vercel.json` and `REACT_APP_BACKEND_URL` together.
11. Test verification emails on staging, with Gmail and Outlook.
12. Test password recovery the same way, including an unconfirmed older account.
13. Undo: point people back to the Vercel address, which keeps working. Put the old DNS records back, and remove `EMAIL_PROVIDER`.

## When something goes wrong

| You see | Look at |
|---|---|
| `/api/health` says 503 | MongoDB Atlas: is it paused? Does *Network Access* allow Render? |
| `/api/` doesn't answer at all | Render → *Logs*, last lines. Free plan: wait a minute first |
| The website loads, but nothing else | F12 → Console. "CORS": check `CORS_ORIGINS`. "Content Security Policy": check `vercel.json` |
| `CORS_ORIGINS is missing or *` in the log | Set the exact website address |
| Everybody gets "too many attempts" | Visitor addresses are read wrongly: `TRUSTED_PROXIES` in SECURITY |
| The build fails on `requirements.txt` | `PYTHON_VERSION` is older than 3.10 |
| Only the Coach fails | The key, or Google's limit. The log names the kind of error, never the question |

Logs never hold passwords, codes, messages or amounts. Keep it that way when you add a log line.

## Undoing it

| Problem | Do this |
|---|---|
| Website broken | Vercel → Deployments → the last good one → *Promote* (or *Rollback*) |
| Backend broken | Render → Events → the last good deploy → *Rollback*. Render then stops automatic deploys: turn them back on later |
| Both | Website first, then backend |
| To keep it undone | `git revert -m 1 <merge-commit>` on a new branch, then a pull request. Never force-push |

The older version runs on the new data. Effects of going back:
- **Recurring income would be treated as an expense**, because the old code doesn't know the `type` field. Pause those items first, or fix this within a day.
- Retries can count twice again, and the Coach sends data without asking. Don't stay on the old version longer than needed.
- "Sign out other devices" stops having an effect.
- **Google would again open password accounts by email alone.** Treat that as a security problem and return to the new version soon.
- A deletion that was interrupted would leave that account usable. First run the new version until no user has a `deleting` field.

Restoring a database backup loses everything entered since. Use it only if data is damaged.
