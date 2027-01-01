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
- [ ] Google sign-in works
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
- New passwords need 8 characters. Existing shorter ones still work.

### What changes in the database

Only additions: new fields (`session_version`, `due_day`, `type` on recurring items, `import_key`) and two indexes on `expenses`.
Nothing is renamed or removed. Old records work without the new fields.

## Undoing it

| Problem | Do this |
|---|---|
| Website broken | Vercel → Deployments → the last good one → *Promote* (or *Rollback*) |
| Backend broken | Render → Events → the last good deploy → *Rollback*. Render then stops automatic deploys: turn them back on later |
| Both | Website first, then backend |
| To keep it undone | `git revert -m 1 <merge-commit>` on a new branch, then a pull request. Never force-push |

The older version runs on the new data. Two effects of going back:
- **Recurring income would be treated as an expense**, because the old code doesn't know the `type` field. Pause those items first, or fix this within a day.
- "Sign out other devices" stops having an effect.

Restoring a database backup loses everything entered since. Use it only if data is damaged.
