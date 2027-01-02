# Handover: for the next developer or AI agent

Read this, then [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) (the one place for current status), then the code you will touch.

## Rules from the owner

1. Work only on `dev/autonomous-sprint`, or a branch made from it. Never on `main` or `competition-deployment`. No force-push, no rewritten history, no deleted branches.
2. **Ask first** before: spending money, registering a domain, creating accounts, deploying, touching the production database, handling keys, anything that can't be undone, legal or business commitments.
3. Email stays off (`EMAIL_PROVIDER` unset) until the owner approves it. No domain yet.
4. Never run tests against a deployed address. Use invented data.
5. Never delete or weaken a test to make it pass. Report failures and what wasn't tested.
6. No bank login collection, SMS scraping, payments, or advice on specific investments.
7. Keep the look: green `#61a56a`, blue `#4495c7`, orange `#f7852d`.
8. The owner is new to coding. Explain changes in plain words and keep LEARNING_GUIDE true.

## Start

[DEVELOPMENT_SETUP.md](DEVELOPMENT_SETUP.md) to run it. Before changing anything, run both test suites and compare with the numbers in DEVELOPMENT_PROGRESS.

## Where things are

| You want to change | Open |
|---|---|
| A route, or what the Coach sees | `backend/server.py` (long; sections are marked `# ----- NAME -----`) |
| A calculation | `backend/finance.py`, with a test that states the sum by hand |
| Login limits, headers | `backend/security.py` |
| A page | `frontend/src/pages/` |
| How pages load and save | `frontend/src/lib/useLoad.js`, `postOnce.js` |
| What the website may connect to | `frontend/vercel.json` |

## Things that are easy to break

| Rule | Why | Test that catches it |
|---|---|---|
| Every query has `"user_id": user["id"]` | Otherwise people see each other's money | `test_access_control` |
| New "add" routes use `_create_once`; new money changes store the retry key **in the same step** as the change | Lost answers count twice | `test_retry_safety` |
| A collection with personal data is in `USER_COLLECTIONS` | Export and deletion | `test_account_safety` |
| Unknown stays unknown, never 0 | The app would invent finances | `test_payday` |
| Days and months are India time | Totals move at 5:30 am otherwise | `test_features` |
| Nothing goes to Gemini before `_coach_allowed` | Promise made to users | `test_coach_consent` |
| An email code never opens an unconfirmed account | It could show someone else's money | `test_email_recovery` |
| Google never opens a password account by email alone | Same | `test_account_safety` |
| New fields are optional, and read with a default | Old records don't have them | |
| One server process | Limits and deletion tracking are in memory | |

## Decisions, and what was rejected

| Decision | Rejected | Why |
|---|---|---|
| Retry key saved with the change itself | A separate table of used keys | A crash between the two saves would still count twice |
| Notes (`ops`) finished later | MongoDB transactions | They need a replica set, which local setups lack |
| One file for the routes | Splitting `server.py` now | Big risk of breaking things, no gain for users. Split by section when two people work on it |
| Health score only from recorded parts | Zero, or full marks, for missing parts | Both mislead |
| "Left until payday" counts each EMI once | Adding bills and debts | The same loan would be paid twice |
| Income never counts before its date | Counting overdue pay | It may not come |
| Points buy badges | Sample vouchers | They looked like an offer |
| Unconfirmed accounts can't recover by email | A warning only | The mailbox owner might not be the one who entered the data |
| Google asks for the password once | Joining by email | Registering an email proves nothing |
| Resend | Brevo, ordinary email servers | Retry keys; Render's free plan blocks email ports |
| Coach asks once, checked on the server | A note on the page | A note isn't a yes |
| `CORS_ORIGINS=*` is ignored | Allowing it | Any website could read a signed-in visitor's data |
| Keep Create React App | Moving to Vite now | Not needed for launch |

## Ready-made request for an independent review

> Review branch `dev/autonomous-sprint` against `origin/competition-deployment`. Don't change code. Read docs/AGENT_HANDOVER.md first. Look for:
> money counted twice or lost (`_create_once`, `_finish_op`, `_post_cycle`, `pay_debt`, `quick_start`); wrong sums (`payday_outlook`, `match_emis`, `_health_data`);
> ways to reach another person's data; ways around Coach permission and the daily allowance; anything in `_recover_ops` or the indexes that could hurt existing data at start-up.
> For each finding give the file and line, steps to reproduce, and severity. Say what you did not check.
