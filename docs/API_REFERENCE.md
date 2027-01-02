# API reference

Base address: `https://<backend>/api`. Interactive version, on your own computer only: put `ENABLE_API_DOCS=1` in `backend/.env` and open http://localhost:8001/docs

- Send `Authorization: Bearer <token>` with everything except the `/auth/…` routes for signing in, signing up and resetting a password, and `/`.
- Bodies and answers are JSON. Dates are `YYYY-MM-DD`. Amounts are rupees.
- A user only ever sees their own records. Someone else's id gives 404.

| Code | Meaning |
|---|---|
| 400 | Not possible, for example not enough points. `detail` says why |
| 401 | Not signed in, or signed out from another device |
| 403 | Not allowed: the demo account, or a request from an unknown website |
| 404 | No such record |
| 409 | Something changed at the same moment, or a retry key was used for something else. Reload and try again |
| 413 | The request is larger than 256 KB |
| 422 | Invalid data. `detail` lists the fields |
| 429 | Too many tries, requests (300 a minute) or Coach questions. `detail` says how long to wait |
| 503 | A service NugVio depends on isn't answering |

## Example

```
POST /api/expenses
{"description": "Chai", "amount": 20, "type": "expense", "date": "2027-01-01"}

200
{"id": "…", "description": "Chai", "amount": 20.0, "category": "Food", "type": "expense", "date": "2027-01-01", …}
```
`category` and `date` are optional: NugVio picks a category and uses now.

## Retrying safely

Send `Idempotency-Key: <8 to 64 letters, digits, - or _>` with anything that adds a record, adds to a goal, pays a debt, or spends points.
If the answer gets lost, send the **same request with the same key**: it counts once and you get the saved result. Make a new key for each new action.
The same key with different contents gives 409. Keys belong to one user. The website does this in `lib/postOnce.js`.

## Routes

| Method | Path | What it does |
|---|---|---|
| POST | `/auth/register` | Create an account (8+ character password). With email on: 202 with `verify: true` and a `ticket`, and no account yet |
| POST | `/auth/register/verify` | Finish it: `ticket`, `code`. Returns `token` |
| GET | `/auth/options` | `{"email": true}` when codes can be sent |
| POST | `/auth/password/forgot` | `email`. Always the same answer, with a `ticket` |
| POST | `/auth/password/reset` | `ticket`, `code`, `new_password`, optional `link_token`. Ends every session. Returns `google_linked`, `unconfirmed_before` |
| POST | `/auth/code/resend` | `ticket`. A new code; the old one stops working |
| POST | `/account/email/code`, `/account/email/verify` | Confirm the email of an older account (signed in) |
| POST | `/auth/login` | Sign in; returns `token` |
| POST | `/auth/logout` | Sign out on this device |
| POST | `/auth/google/session` | Finish Google sign-in. 409 with `link_token` if the email has an unconnected password account |
| POST | `/auth/google/link` | Connect Google to that account: `link_token`, `password` |
| GET | `/auth/me` | The signed-in user, with `has_password` and `can_confirm_email` |
| PATCH | `/me` | Change name, currency, notifications, `emergency_months` (3 to 12), `goal_savings_in_accounts`, or `coach_ok` (permission to use Gemini) |
| POST | `/account/password` | Change password; signs out other devices; returns a new `token` |
| POST | `/account/logout-others` | Sign out other devices; returns a new `token` |
| GET | `/account/export` | Everything stored about the user |
| POST | `/account/delete` | Delete the account for good (`confirm: "DELETE"`, `password`). `complete: false` means the account is closed and the last records are removed later |
| POST | `/quick-start` | The first-time form: `balance`, `income` with `payday`, `bills`, `emergency_savings`, all optional. Needs an `Idempotency-Key` (8 to 50 characters) |
| GET | `/setup-status` | Which first steps are done |
| POST | `/expenses/categorize` | Suggest a category |
| POST | `/expenses` | Add a transaction |
| GET | `/expenses` | List; filters `q`, `type`, `category`, `date_from`, `date_to`, `limit` |
| PATCH | `/expenses/{eid}` | Edit |
| DELETE | `/expenses/{eid}` | Delete |
| POST | `/expenses/import/parse` | Read pasted messages. Saves nothing |
| POST | `/expenses/import` | Save reviewed items. The same `import_key` is never saved twice |
| GET | `/budgets` | Budgets with this month's spending |
| POST | `/budgets` | Create or replace a budget |
| DELETE | `/budgets/{category}` | Delete |
| GET | `/budgets/suggestions` | Limits suggested from past spending |
| GET | `/goals` | List |
| POST | `/goals` | Create |
| PATCH | `/goals/{gid}` | Edit |
| POST | `/goals/{gid}/contribute` | Add money to a goal |
| DELETE | `/goals/{gid}` | Delete |
| GET | `/debts` | List |
| POST | `/debts` | Add |
| PATCH | `/debts/{did}` | Edit |
| DELETE | `/debts/{did}` | Delete |
| GET | `/debts/strategy` | Payoff plan: `method`, `extra_payment`. `payable: false` means never cleared |
| POST | `/debts/{did}/pay` | Record a payment (409 if the balance just changed) |
| GET | `/health-score` | Score and sub-scores. `overall` is `null` with fewer than 3 recorded parts |
| GET | `/health-score/breakdown` | Score by part, how each is worked out, what changed, next steps |
| GET | `/nudges` | Short tips for the Dashboard |
| GET | `/budget-alerts` | Budgets at 80% or more |
| GET | `/recurring` | List |
| POST | `/recurring` | Add a bill or income |
| PATCH | `/recurring/{rid}` | Edit or pause. `debt_id` sets the debt an EMI pays; `""` removes it |
| DELETE | `/recurring/{rid}` | Delete |
| POST | `/recurring/{rid}/post` | Add it to transactions now. Send `due` (the date shown) so a repeat is harmless: it returns the same transaction with `already_posted: true` |
| POST | `/recurring/run-due` | Add everything due |
| GET | `/investments/summary` | Totals and allocation |
| GET | `/investments/holdings` | List |
| POST | `/investments/holdings` | Add |
| PATCH | `/investments/holdings/{hid}` | Edit |
| DELETE | `/investments/holdings/{hid}` | Delete |
| GET | `/investments/sips` | List |
| POST | `/investments/sips` | Add |
| PATCH | `/investments/sips/{sid}` | Edit or pause |
| DELETE | `/investments/sips/{sid}` | Delete |
| GET | `/investments/projection` | Illustration using the user's assumed returns |
| GET | `/cashflow/predict` | 30-day forecast, notes, upcoming items (`status`: `expected`, `due_today`, `overdue`) and the month check, with `expected_income`, `overdue_income` (not counted) and `confirmed_income` (last 30 days). `payday`: `status` (`enough`, `tight`, `short`, `bills_covered`, `unknown`), `days`, `bills`, `left` |
| GET | `/rewards` | Points, catalogue, history |
| POST | `/rewards/redeem/{reward_id}` | Buy a badge with points |
| GET | `/lessons` | Lessons and progress |
| POST | `/lessons/complete` | Record a finished lesson |
| POST | `/tax/estimate` | Old and new regime tax, with the `assumptions` behind it |
| POST | `/coach/chat` | Ask the Coach: `session_id`, `text`, `request_id`. `error: "consent"` means the user hasn't agreed yet, and nothing was sent |
| GET | `/coach/history` | Messages in one chat |
| GET | `/goals-autopilot` | Goals with pace and required saving, and whether all of them fit (`plan`) |
| PATCH | `/goals/{gid}/autopilot` | Set monthly amount or linked SIP |
| GET | `/emergency-fund` | Target, coverage and plan: `months` |
| GET | `/assets` | List |
| POST | `/assets` | Add (409 if the same name and kind exists) |
| PATCH | `/assets/{aid}` | Change value |
| DELETE | `/assets/{aid}` | Delete |
| GET | `/networth` | Assets minus debts |
| GET | `/alerts` | The bell: risks, bills due soon, budgets, wins |
| GET | `/action-center` | What to do next, most urgent first |
| GET | `/recap/weekly` | Last 7 days |
| POST | `/checkin` | Daily check-in |
| GET | `/checkin/status` | Streak |
| GET | `/allocate` | Example split of spare money |
| GET | `/` | Is the server running? |
| GET | `/health` | Is the database answering too? 503 if not |
