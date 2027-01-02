# Putting a version live, and undoing it

Nothing in this branch is live. Going live is your decision.

## How deployment works

- **Render** runs `backend/` with `uvicorn server:app --host 0.0.0.0 --port $PORT`.
- **Vercel** builds `frontend/` and serves it.
- Each watches one Git branch. New commits on that branch go live automatically. **Check which branch each one watches** before you merge anything.

## Step 1: staging (a private copy)

1. **Database:** make a new, empty database. Never point staging at the production one.
2. **Render:** create a second web service from `dev/autonomous-sprint`. Copy the settings, but use the staging database and a new `JWT_SECRET`. A second free service shares your free hours, so check Render's pricing page first.
3. **`frontend/vercel.json`:** the staging backend has a different address, so the website's security policy will block it. On a staging-only branch, add that address to `connect-src`.
4. **Vercel:** set `REACT_APP_BACKEND_URL` for *Preview* to the staging backend.
5. **Render:** put the exact preview address in `CORS_ORIGINS`.

### Staging checklist

- [ ] Sign up, sign out, sign in. A wrong password 6 times shows "too many attempts"
- [ ] **Visitor address:** after that lockout, sign in to the same account from another network (phone data). It should work. If everyone is locked out together, `X-Forwarded-For` is being read wrongly: don't go live
- [ ] **Fake address:** send 6 wrong logins with a made-up `X-Forwarded-For` header, a different one each time. The 6th must still say "too many attempts"
- [ ] Google sign-in works for a new email
- [ ] Register an email with a password, then use Google with the same email. It asks for the password once, connects, and next time opens directly
- [ ] In one browser, sign in with Google, then sign in to a *different* password account. Every page shows the second account
- [ ] In the browser tools (F12 → Application → Cookies) both login cookies say `Secure` and `HttpOnly`
- [ ] With email on (see below): sign up with a code, reset a password, and get the "password was changed" email. Check the spam folder
- [ ] With email on: an account that has a password, opened with Google, then "Get a code by email". Afterwards Google opens it directly
- [ ] The Coach answers, counts down the daily limit, and "Try again" works
- [ ] Every menu page opens on a phone and a computer, with no red errors in the browser console (F12)
- [ ] Add income, a bill, an expense and a bank balance. The Cashflow numbers match your own sums
- [ ] Paste a few real messages (account numbers covered). Duplicates are caught
- [ ] Change password: another browser is signed out, this one isn't
- [ ] Download your data, then delete the account. You can't sign in again
- [ ] Render's log shows no errors and only one `Started server process`

## Step 2: production

1. **Back up the database** (Atlas: *Backup*, or `mongodump`). Check that the backup exists.
2. Write down the live commit: `git rev-parse origin/<live-branch>`.
3. Confirm production `CORS_ORIGINS` lists your website exactly. **Not `*`**, which turns off the cross-site protection.
4. Open a pull request from this branch to the live branch. Read the changes. Merge.
5. **Backend first, then frontend.** The new website uses routes the old backend doesn't have. If both deploy from one merge, expect a minute or two of "Couldn't load this right now".
6. Repeat the first five checks above on the live site with a test account.

### What users will notice

- Existing logins keep working.
- **Health scores can change.** The emergency part now counts only the emergency fund, and active SIPs count as investing.
- The forecast starts from Net Worth. Without a bank balance it asks for one instead of assuming ₹30,000.
- **People with a password who use Google are asked for the password once.** Those who forgot it can't connect Google or reset the password until email is switched on. They can still use a password they remember, and nothing is lost.
- Someone signed in to two accounts in one browser may have to log in again.
- New passwords need 8 characters. Existing shorter ones still work.

### What changes in the database

Only additions: new fields (`session_version`, `google_linked_at`, `email_verified_at`, `sessions_after`, `notice`, `deleting`, `done_ops` and `ops` on users; `due_day`, `type` and `debt_id` on recurring items; `import_key` and `cycle_key` on expenses; `ops` on goals, debts and lessons),
a small `deleted_accounts` collection, `email_codes` and `email_limits` (both empty themselves), and a few indexes on `expenses` and `users`.
Nothing is renamed or removed. Old records work without the new fields.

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

## Undoing it

| Problem | Do this |
|---|---|
| Website broken | Vercel → Deployments → the last good one → *Promote* (or *Rollback*) |
| Backend broken | Render → Events → the last good deploy → *Rollback*. Render then stops automatic deploys: turn them back on later |
| Both | Website first, then backend |
| To keep it undone | `git revert -m 1 <merge-commit>` on a new branch, then a pull request. Never force-push |

The older version runs on the new data. Effects of going back:
- **Recurring income would be treated as an expense**, because the old code doesn't know the `type` field. Pause those items first, or fix this within a day.
- "Sign out other devices" stops having an effect.
- **Google would again open password accounts by email alone.** Treat that as a security problem and return to the new version soon.
- A deletion that was interrupted would leave that account usable. First run the new version until no user has a `deleting` field.

Restoring a database backup loses everything entered since. Use it only if data is damaged.
