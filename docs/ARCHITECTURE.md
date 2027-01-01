# How NugVio is built

NugVio has three parts:

```
 Browser                      Vercel                    Render                     MongoDB Atlas (or similar)
┌──────────────┐  opens   ┌──────────────┐        ┌────────────────┐  reads/   ┌──────────────┐
│ React app     │ ◄────── │ static files  │        │ FastAPI server  │ ◄──────► │ your data     │
│ (frontend/)   │         │ (the "build") │        │ (backend/)      │  writes   │               │
└──────┬───────┘          └──────────────┘        └───────┬────────┘           └──────────────┘
       │            JSON over HTTPS: /api/…               │
       └──────────────────────────────────────────────────┤
                                                          └──► Google Gemini (AI Coach only)
```

The browser never talks to the database or to Gemini. Only the backend does, so only the backend holds secrets.

## Folders

| Path | What is in it |
|---|---|
| `backend/server.py` | All API routes, the Coach, and demo data |
| `backend/finance.py` | Money maths with no database: tax, debts, SIPs, forecast, categories |
| `backend/txn_import.py` | Reads pasted bank/UPI messages |
| `backend/security.py` | Login limits, password rules, visitor address, response headers |
| `backend/tests/` | Backend tests |
| `frontend/src/pages/` | One file per screen |
| `frontend/src/components/` | Pieces shared by screens (`AppShell` is the menu and header) |
| `frontend/src/lib/` | Helpers: `api.js` (server calls), `auth.jsx` (who is signed in), `useLoad.js` (loading and saving), `currency.js`, `dates.js`, `categories.js` |
| `frontend/src/__tests__/` | Frontend tests |
| `frontend/e2e/smoke.js` | Real-browser walk through every page |
| `frontend/vercel.json` | Security headers sent with the website |

## One request, step by step: adding "Chai 20"

1. `Expenses.jsx` splits the text into "Chai" and 20, then calls `api.post("/expenses", …)`.
2. `lib/api.js` adds the address of the backend and your login token.
3. FastAPI finds `@api.post("/expenses")` in `server.py`. `get_current_user` checks the token first.
4. `ExpenseIn` checks the data: amount above 0, description not blank, date real. Bad data gets a 422 error.
5. The route picks the category (`categorize` in `finance.py`), then stores the record in MongoDB **with your `user_id`**.
6. The page reloads the list.

Every database query includes `user_id`. That is what stops one person seeing another's money. Keep it in every query you add.

## Data in MongoDB

MongoDB stores JSON-like records in *collections*. There are no fixed columns, so **old records may lack newer fields**.
Read new fields with a default: `r.get("type")`, not `r["type"]`.

| Collection | One record is |
|---|---|
| `users` | a person: email, password hash, NugPoints, streak, `session_version` |
| `user_sessions` | one Google sign-in |
| `expenses` | one transaction, income included (`type`) |
| `recurring` | a repeating bill or income: `next_due`, `due_day`, `type` |
| `budgets`, `goals`, `contributions`, `debts`, `debt_payments`, `assets`, `holdings`, `sips` | as named |
| `coach_messages` | one Coach question or answer |
| `lesson_progress`, `nug_events`, `health_snapshots` | lessons done, points history, daily scores |

If you add a collection with personal data, add it to `USER_COLLECTIONS` in `server.py`. Export and deletion use that list, and a test fails if you forget.

### Dates and money
- A "day" or "month" always means India time. Use `today_ist()` in the backend and `lib/dates.js` in the frontend.
- Money is shown with `inr()` (frontend) or `rupees()` (backend). Don't format it by hand.

### Two taps at once
Reading a value, changing it and writing it back loses updates when two requests overlap. Changes to points and balances are
therefore one database step: `{"$inc": {"saved_amount": 50}}`, or an update that only matches if the value is still what we read.
See `contribute`, `redeem`, `pay_debt` and `_claim_cycle`. `test_features.py` fires 8 requests at once to prove it.

## Sign-in

- **Email and password:** `/auth/login` checks the bcrypt hash and returns a token (JWT) that lasts 7 days. The browser keeps it in `localStorage` and sends it as `Authorization: Bearer …`.
- **Google:** handled by Emergent's service. The backend exchanges a one-time id for a `session_token` cookie.
- **Signing out other devices:** each token carries the user's `session_version`. "Sign out other devices" and a password change raise that number, so older tokens stop working.

More in [SECURITY.md](SECURITY.md).

## AI Coach

1. The page sends the question with a `request_id`. "Try again" sends the same id, so the same question isn't answered or counted twice.
2. The backend checks the daily allowance (5 answers, resets at midnight India time).
3. `_coach_snapshot` builds a text summary of the user's recorded numbers. Anything missing is written as NOT RECORDED, and the instructions forbid guessing it.
4. Gemini answers. Temporary failures are retried within a time limit.
5. The answer is saved and returned. Buttons under an answer may only open pages on a fixed list.

Failed answers don't use up the allowance.

### If you ever want a second AI provider
Nothing else is connected, and none should be added without agreeing the cost first. Only the function that sends the request to
Gemini knows about Gemini. To add another provider: write a function with the same inputs and the same `CoachAIError` kinds,
choose it with an environment variable such as `COACH_PROVIDER` (default `gemini`), and update the privacy note on the Coach page,
because users must know who receives their data. Allowance, snapshot, saving and retry logic stay as they are.

## How the numbers are worked out

| Feature | Rule |
|---|---|
| 30-day forecast | Balance from Net Worth (Bank, Cash, Savings) + recurring income − recurring bills − minimum debt payments − average everyday spending. Unknown income or balance is shown as unknown |
| Month check | Expected income compared with everything going out in the next 30 days |
| Emergency target | Average essential spending (up to 3 months) × months chosen |
| Health score | Savings 25, Spending 20, Debt 20, Emergency fund 15, Investments 10, Discipline 10. It is NugVio's own score, not a credit score |
| Tax | FY 2025-26 and 2026-27 slabs, standard deduction, 87A rebate, marginal relief, surcharge, 4% cess. Salaried residents under 60 only |
| SIP illustration | The user's own assumed return, compounded monthly. Not a forecast |
