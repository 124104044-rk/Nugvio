# What NugVio does, and how sure we are

This is also the feature list. Requirements come from the owner's final development prompt (January 2027); the codes (A, B1…) are its section numbers.

**COMPLETE** means built, and tested here on a real local database and in a real browser. It does **not** mean tested on the live services: nothing is. Anything that depends on those has another status.

| Status | Meaning |
|---|---|
| COMPLETE | Built and tested locally |
| PARTIAL | Works, with a gap named in the row |
| BROKEN | Known to fail. None today |
| IMPLEMENTATION NOT VERIFIED | Built, but the real service was never used |
| DEFERRED | Left for later on purpose |
| BLOCKED BY EXTERNAL SERVICE | Needs an account, domain or approval |

"Tests" are in `backend/tests/` (`.py`) or `frontend/src/__tests__/` (`.jsx`). "Walk" is the browser walk, `frontend/e2e/smoke.js`.

## Money is correct (Phase A)

| Requirement | Now | Evidence | Left to do | Priority | Tests | Status |
|---|---|---|---|---|---|---|
| A. A lost answer plus a retry counts once | Transactions, goals, debts, recurring, points, imports and every other "add" use a saved retry key | `_create_once`, `_finish_op`, `lib/postOnce.js` | If you delete a record and the browser then repeats its original "add", it comes back. Rare | P0 | `test_retry_safety`, `test_money_consistency`, walk | COMPLETE |
| A. Races, crashes, restarts | Changes are one database step; leftovers are finished at the next start | same | | P0 | same, on a real MongoDB | COMPLETE |
| A. Calculations | No invented figures; missing is not zero; India time | `finance.py` | | P0 | `test_finance`, `test_payday`, `test_features` | COMPLETE |
| A, B15. Tax | FY 2025-26 and 2026-27, both regimes | "Tax rules" in ARCHITECTURE | **Compare a few salaries with the official calculator.** No HRA limits, no rounding to ₹10 | P1 | `test_finance` | PARTIAL |

## Features (Phase B)

| Requirement | Now | Evidence | Left to do | Priority | Tests | Status |
|---|---|---|---|---|---|---|
| B1. Dashboard | Payday answer first, then totals, score, tips, set-up list | `Dashboard.jsx` | | P1 | walk, `payday.test` | COMPLETE |
| B2. Transactions | Add, edit, delete, search, filter, dates, income sources | `Expenses.jsx` | No "paid by cash / UPI / card" field | P1 | `test_features`, walk | COMPLETE |
| B3. Message import | Paste, review, edit, save. Nothing is read automatically | `txn_import.py` | **Try real bank messages** | P1 | `test_import`, walk | IMPLEMENTATION NOT VERIFIED |
| B4. Budgets | Use, alerts, and limits suggested from past spending | `/budgets/suggestions` | | P1 | `test_payday` | COMPLETE |
| B5. Goals | Create, edit, priority, pace, and whether all goals fit your income | `/goals-autopilot` | The "fits" answer is an estimate | P1 | `test_payday` | COMPLETE |
| B6. Debts | Edit, pay, payoff plan. One EMI covers one debt | `match_emis` | Posting a linked EMI doesn't lower the debt; record the payment too | P1 | `test_finance`, `test_money_consistency` | PARTIAL |
| B7. Recurring | Weekly to yearly, income and bills, overdue, retry | `_post_cycle` | | P1 | same | COMPLETE |
| B8. Emergency fund | Target of 3 to 12 months. Only money marked as emergency counts | `Emergency.jsx` | | P1 | `test_payday` | COMPLETE |
| B9. Investments, SIPs | Holdings, schedules, labelled illustration | `Investments.jsx` | No live prices | P1 | `test_investments`, walk | COMPLETE |
| B10. Net worth | Assets minus debts; the same account can't be added twice | `NetWorth.jsx` | | P1 | `test_payday` | COMPLETE |
| B11. Forecast, payday | 30 days, and "will it last until payday?" with what to do | `payday_outlook` | | P0 | `test_payday`, `payday.test`, walk | COMPLETE |
| B12. Health score | Only recorded parts count. Too little data: no score. Says how, and what changed | `_health_score` | The debt part uses a fixed ₹5,00,000 scale, not income | P1 | `test_payday`, `test_features` | PARTIAL |
| B13. Action Center, tips | Most urgent first, each with a link | `ActionCenter.jsx` | | P1 | `test_features`, walk | COMPLETE |
| B14. Lessons | Lessons, quiz, progress | `Learn.jsx` | The browser reports the quiz score, so points can be faked. Harmless while points have no value | P2 | `test_money_consistency` | COMPLETE |
| B16. Points, rewards | Points buy badges inside NugVio, nothing else | `REWARDS_CATALOG` | | P2 | `test_features`, `test_retry_safety` | COMPLETE |
| B17. Weekly recap | India days; says so when nothing was recorded | `/recap/weekly` | | P2 | `test_payday` | COMPLETE |
| B18. Settings | Profile, currency, dark mode, hide amounts, password, devices, export, delete | `Settings.jsx` | Currency changes the symbol only; nothing is converted | P1 | `test_account_safety`, walk | COMPLETE |

## Security (Phase C)

| Requirement | Now | Evidence | Left to do | Priority | Tests | Status |
|---|---|---|---|---|---|---|
| C1. Sign-in | bcrypt, 7-day login, sign out other devices, limits | SECURITY.md | Login pass is in `localStorage` | P0 | `test_auth_startup`, `test_account_safety` | COMPLETE |
| C1. Google | Never joins an account by email alone | `google_session` | **Real Google on staging** | P0 | `test_account_safety`, `googleLink.test` | IMPLEMENTATION NOT VERIFIED |
| C2. Email codes | Built, switched off | `email_codes.py` | Domain and Resend | P0 | `test_email_recovery`, `emailCodes.test` | BLOCKED BY EXTERNAL SERVICE |
| C2. Older unconfirmed accounts | An email code can't open them | "Older accounts" in SECURITY | A decision for people who forgot their password | P0 | `test_email_recovery` | COMPLETE |
| C3. Access control | Every private route was tried by a stranger and by a second user | `test_access_control.py` | New record types must be added to that test | P0 | `test_access_control` | COMPLETE |
| C4. Abuse, input | Size, speed and number limits; text is never run as a query | `security.py`, `LIMITS` | Counters are per server process | P0 | `test_access_control`, `test_security_limits` | COMPLETE |
| C5. Deployment | Exact websites only, security headers, API docs off | `vercel.json` | **Visitor address on Render** | P0 | `test_auth_startup`, `test_security_limits` | IMPLEMENTATION NOT VERIFIED |
| C6. Secrets | None in Git, answers or logs | | | P0 | `test_email_recovery`, `test_account_safety` | COMPLETE |
| C7. Export, deletion | All records, old collections, interrupted deletions | "How deletion works" in SECURITY | | P0 | `test_account_safety` | COMPLETE |

## Coach, experience, the rest (Phases D to K)

| Requirement | Now | Evidence | Left to do | Priority | Tests | Status |
|---|---|---|---|---|---|---|
| D. Coach | Uses your numbers, time limits, retries, daily allowance, honest errors | `_coach_snapshot`, `_gemini_reply` | **Real Gemini on staging** | P1 | `test_coach*`, `coach.test` | IMPLEMENTATION NOT VERIFIED |
| D. Permission | Nothing goes to Google before a clear yes, 18 or older | `_coach_allowed` | **A billed Gemini project before real users** (see PRIVACY_AND_REGULATION) | P0 | `test_coach_consent` | BLOCKED BY EXTERNAL SERVICE |
| E1. Onboarding | Money now, payday, one bill, then the answer. Everything can be skipped | `QuickStart.jsx` | Try it with real people | P2 | `payday.test`, walk | COMPLETE |
| E2. Phone, dark mode, accessibility | 320 px up, readable colours, labels, errors with Retry | | Real phones and a screen reader | P2 | walk | COMPLETE |
| E3. Speed | Pages load when opened; indexes; lists have limits | `App.js` | Render's free plan sleeps | P2 | build | COMPLETE |
| E4. Honest claims | No plans, vouchers, partners, testimonials or promises | `Landing.jsx` | | P1 | `landing.test` | COMPLETE |
| F. Domain | Steps written | DEPLOYMENT | After security review and staging | P3 | | DEFERRED |
| F. Resend | Built, off | DEPLOYMENT | After the domain | P3 | `test_email_recovery` | DEFERRED |
| G. Privacy and law | Written from official sources | PRIVACY_AND_REGULATION | **Privacy policy, terms, a professional's review** | P1 | | PARTIAL |
| H. Full test run | Results in DEVELOPMENT_PROGRESS | | | P3 | all | COMPLETE |
| I. Staging guide | Written. Staging doesn't exist yet | DEPLOYMENT | The owner creates it | P3 | | BLOCKED BY EXTERNAL SERVICE |
| J, K. Learning, handover | Written | LEARNING_GUIDE, AGENT_HANDOVER | | P3 | `test_api_contract` | COMPLETE |
| Future features | Nothing built | FUTURE_IDEAS | | P4 | | DEFERRED |
