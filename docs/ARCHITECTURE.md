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
| `backend/security.py` | Login, speed and size limits, password rules, visitor address, response headers |
| `backend/email_codes.py`, `emailer.py` | Email codes, and the companies that send them (off) |
| `backend/tests/` | Backend tests |
| `frontend/src/pages/` | One file per screen |
| `frontend/src/components/` | Pieces shared by screens (`AppShell` is the menu and header) |
| `frontend/src/lib/` | Helpers: `api.js` (server calls), `auth.jsx` (who is signed in), `useLoad.js` (loading and saving), `currency.js`, `dates.js`, `categories.js` |
| `frontend/src/__tests__/` | Frontend tests |
| `frontend/e2e/smoke.js` | Real-browser walk through every page |
| `frontend/vercel.json` | Security headers sent with the website |

## One request, step by step: adding "Chai 20"

1. `Expenses.jsx` splits the text into "Chai" and 20, then calls `postOnce("/expenses", …)`.
2. `lib/postOnce.js` adds a retry key. `lib/api.js` adds the address of the backend and your login token.
3. FastAPI finds `@api.post("/expenses")` in `server.py`. `get_current_user` checks the token first.
4. `ExpenseIn` checks the data: amount above 0, description not blank, date real. Bad data gets a 422 error.
5. The route picks the category (`categorize` in `finance.py`), then stores the record in MongoDB **with your `user_id`** and the retry key. If the same key comes again, it returns the saved record.
6. The page reloads the list.

Every database query includes `user_id`. That is what stops one person seeing another's money. Keep it in every query you add.

## Data in MongoDB

MongoDB stores JSON-like records in *collections*. There are no fixed columns, so **old records may lack newer fields**.
Read new fields with a default: `r.get("type")`, not `r["type"]`.

| Collection | One record is |
|---|---|
| `users` | a person: email, password hash, NugPoints, badges, streak, `session_version`, `coach_ok_at` (when they let the Coach use Gemini) |
| `user_sessions` | one Google sign-in |
| `expenses` | one transaction, income included (`type`) |
| `recurring` | a repeating bill or income: `next_due`, `due_day`, `type` |
| `budgets`, `goals`, `contributions`, `debts`, `debt_payments`, `assets`, `holdings`, `sips` | as named |
| `coach_messages` | one Coach question or answer |
| `email_codes`, `email_limits` | codes waiting to be used, and how many were asked for. They empty themselves |
| `deleted_accounts` | ids of deleted accounts, no names |
| `lesson_progress`, `nug_events`, `health_snapshots` | lessons done, points history, daily scores |

Indexes are made at start-up (`startup` in `server.py`). The unique ones stop duplicates: one account per email, one budget per category, one transaction per
imported message (`import_once`), per due date (`recurring_once`) and per retry key (`request_once`), and one Coach answer per question (`coach_request_once`).

If you add a collection with personal data, add it to `USER_COLLECTIONS` in `server.py`. Export and deletion use that list, and a test fails if you forget.

### Dates and money
- A "day" or "month" always means India time. Use `today_ist()` in the backend and `lib/dates.js` in the frontend.
- Money is shown with `inr()` (frontend) or `rupees()` (backend). Don't format it by hand.

### Two taps at once
Reading a value, changing it and writing it back loses updates when two requests overlap. Changes to points and balances are
therefore one database step: `{"$inc": {"saved_amount": 50}}`, or an update that only matches if the value is still what we read.
See `contribute`, `redeem`, `pay_debt` and `_claim_cycle`. `test_features.py` fires 8 requests at once to prove it.

### When the server stops halfway
Some actions need several saves. Two patterns keep them correct:
- **Lost answers.** The browser sends the same retry key again. New records store it under a unique index (`_create_once`); goals, debts and points keep the newest keys inside the record itself, added in the same step as the change.
- **Same key, same result.** Posting a recurring item saves the transaction first, with a key made of the item and its due date. That key can exist once. Only then does the due date move. A retry finds the transaction and just moves the date (`_post_cycle`).
- **A note inside the first save.** Adding to a goal changes the goal and stores a note (`ops`) in the same step. Points, history and the contribution list follow from the note, which is then removed. Leftover notes are finished when the page opens or the server starts (`_finish_op`, `_recover_ops`).

`test_money_consistency.py` and `test_retry_safety.py` break the database at each step to prove this.

## Sign-in

- **Email and password:** `/auth/login` checks the bcrypt hash and returns a token (JWT) that lasts 7 days. The browser keeps it in `localStorage` and sends it as `Authorization: Bearer …`.
- **Google:** handled by Emergent's service. The backend exchanges a one-time id for a `session_token` cookie.
- **Email codes:** when a provider is configured, sign-up and forgotten passwords use a code sent by email. Explained in SECURITY.md.
- **Signing out other devices:** each token carries the user's `session_version`. "Sign out other devices" and a password change raise that number, so older tokens stop working.

More in [SECURITY.md](SECURITY.md).

## AI Coach

0. Nothing happens until the user has agreed once to share with Google (`_coach_allowed`).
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
| 30-day forecast | Balance from Net Worth (Bank, Cash, Savings) + expected income − recurring bills − minimum debt payments − average everyday spending. Unknown income or balance is shown as unknown |
| Until payday | Balance − bills and debt payments due before the next income − everyday spending for those days. "Tight" is under ₹1,000 left. Without a balance or a payday it says what is missing instead of guessing |
| Overdue income | Due before today and not posted. Shown, never added. Later dates of the same income still count as expected. Overdue *bills* are still counted, because they are probably still owed |
| EMIs and debts | Each recurring EMI covers only the debt it pays: the one you chose, else the same name, else a fitting name with the same amount (within 5%). If unsure, both are counted and a note says so |
| Month check | Expected income compared with everything going out in the next 30 days |
| Emergency target | Average essential spending (up to 3 months) × months chosen (3 to 12) |
| Goals that fit | Income − bills − debts − everyday spending, compared with what all goals need each month. An estimate |
| Health score | Savings 25, Spending 20, Debt 20, Emergency fund 15, Investments 10, Discipline 10. Only parts with something recorded count, scaled to 100. Fewer than 3 parts: no score. It is NugVio's own score, not a credit score |
| Tax | See "Tax rules" below |
| SIP illustration | The user's own assumed return, compounded monthly. Not a forecast |

## Tax rules

For a resident under 60 with only salary income. The page shows these assumptions under every estimate.

| Rule | FY 2025-26 (1961 Act) | FY 2026-27 (2025 Act) | Official source |
|---|---|---|---|
| New regime slabs: nil to ₹4 lakh, then 5, 10, 15, 20, 25% per ₹4 lakh, 30% above ₹24 lakh | 115BAC(1A) | 202, "same as already enacted" | [Finance Act 2025 highlights](https://www.incometaxindia.gov.in/documents/20117/14614782/%E2%80%8BKey-Highlights-of-Finance-Act-2025.pdf/139e2679-ed0a-9470-7277-23d5d6244b9f), [Finance Bill 2026 memorandum](https://www.indiabudget.gov.in/doc/memo.pdf) |
| Old regime: nil to ₹2.5 lakh, 5% to ₹5 lakh, 20% to ₹10 lakh, 30% above | First Schedule, unchanged | unchanged | [Salaried individuals, AY 2026-27](https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-1) |
| Rebate: up to ₹60,000 to ₹12 lakh (new), ₹12,500 to ₹5 lakh (old). Residents only | 87A | 156 | [Section 156](https://www.incometaxindia.gov.in/w/section-156-84) |
| Relief just above ₹12 lakh, new regime only. It ends at ₹12,70,588 | 87A | 156(2)(b) | [Budget 2026 FAQs](https://www.incometaxindia.gov.in/documents/20117/15766092/FAQs-Budget-2026.pdf/ff3d0e10-88a0-b11f-3c27-b58375974227) |
| Standard deduction ₹75,000 (new), ₹50,000 (old) | 16(ia) | 19 | [Section 19](https://wm.incometaxindia.gov.in/w/section-19-206) |
| Surcharge 10/15/25% above ₹50 lakh/₹1 crore/₹2 crore; 37% above ₹5 crore in the old regime only; marginal relief; 4% cess | yes | yes | [Salaried individuals](https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-1), [memorandum](https://www.indiabudget.gov.in/doc/memo.pdf) |
| 80C limit ₹1,50,000, old regime only | 80C | 123 | [Transition FAQs](https://www.incometaxindia.gov.in/documents/81799/11848482/FAQs-on-Interplay-and-Transition.pdf/05f80c1a-073c-a5d7-fb6f-55509242be53) |

How this was checked (January 2027): the development machine couldn't open these sites, so their text was read through a search limited to
government domains. The old regime's 5/20/30% steps were confirmed only as "no change", not line by line. Before launch, compare a few
salaries with the [official calculator](https://www.incometaxindia.gov.in/tax-calculator-old-regime-vs-new-regime).
Not done: rounding to the nearest ₹10, and the limits on HRA and other deductions.
