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
- **People with a password who use Google are asked for the password once.** Those who forgot it need an emailed code, so switch email on soon after going live.
- Someone signed in to two accounts in one browser may have to log in again.
- New passwords need 8 characters. Existing shorter ones still work.

### What changes in the database

Only additions: new fields (`session_version`, `google_linked_at`, `email_verified_at`, `sessions_after`, `notice`, `deleting`, `done_ops` and `ops` on users; `due_day`, `type` and `debt_id` on recurring items; `import_key` and `cycle_key` on expenses; `ops` on goals, debts and lessons),
a small `deleted_accounts` collection, `email_codes` and `email_limits` (both empty themselves), and a few indexes on `expenses` and `users`.
Nothing is renamed or removed. Old records work without the new fields.

## Switching email on (your decision, off by default)

| | Resend | Brevo |
|---|---|---|
| Free | [3,000 a month, 100 a day](https://resend.com/pricing) | [300 a day](https://help.brevo.com/hc/en-us/articles/208580669-FAQs-What-are-the-limits-of-the-Free-plan) |
| First paid plan | [$20 a month for 50,000](https://resend.com/pricing) | [about $8 to $9 a month for 5,000](https://www.brevo.com/pricing/); its own pages disagree |
| Without your own domain | [Only to yourself](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain) | [Works, but from a replaced address that may look like spam](https://help.brevo.com/hc/en-us/articles/14925263522578-Comply-with-Gmail-Yahoo-and-Microsoft-s-requirements-for-email-senders) |
| Retrying safely | [A key prevents duplicates](https://resend.com/docs/dashboard/emails/idempotency-keys) | We don't send one: a retry may rarely arrive twice |

**Suggestion: Resend**, because retries can't send twice. Choose Brevo if you expect more than about 90 emails a day. Either way you need a domain you own.
Resend [keeps sent emails for 30 days in the US](https://resend.com/security/gdpr); the codes in them are dead after 10 minutes.
Render's free plan [blocks ordinary email ports](https://render.com/changelog/free-web-services-will-no-longer-allow-outbound-traffic-to-smtp-ports), so NugVio uses the providers' web APIs.
Figures were read through web searches in January 2027: check them before signing up.

1. Put the new backend **and** the new website live first. The old website can't finish a sign-up that needs a code.
2. Create the provider account on the free plan, without a card. Add your domain and the DNS records it shows you.
3. Create an API key that can only send.
4. In Render, on **staging** first: set `EMAIL_PROVIDER`, `EMAIL_API_KEY` and `EMAIL_FROM`. A missing one stops the start and says so.
5. Work through the two email checks in the staging list. Then do the same in production.

**To switch it off:** remove `EMAIL_PROVIDER`. Sign-up works without codes again and nobody loses access.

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
