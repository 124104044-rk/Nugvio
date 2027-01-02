# Progress (read this first when resuming)

**Branch:** `dev/autonomous-sprint`, started from `integration/security-coach` at `d25acdd`.
**Latest code commit:** `103de00`. The results below were measured on it, except where a row says otherwise. Anything after it is documentation only (check with `git log -1 -- backend frontend`).
**Live site:** unchanged. Nothing was merged or deployed.

## Done

| Commit | What |
|---|---|
| `75f55bc` | Tests run offline; dependencies locked |
| `121b1c2` | Security work from `security/phase1-hardening`, brought in by hand |
| `b9a0c42` | Money maths, forecast, message import, account tools (backend) |
| `5684f14` | The same features on screen; errors and Retry everywhere |
| `2b457c4` | Health score fix, dark mode, phone layout, browser walk |
| `c50a29f` | Documentation |
| `6bf6b00` | Landing page no longer advertises vouchers, a paid plan or a trial |
| `210dd42` | Independent review repairs, backend |
| `b9c6446`, `b397be4` | Independent review repairs, website |
| `cb2f4ea`, `454e101` | Email verification and password recovery (email itself is off) |
| `103de00` | Resend made ready; email-off state tested end to end |

## Email verification and password recovery

Built and tested with pretend email only. **No provider account exists, nothing was sent, nothing was bought.** Tests are in `test_email_recovery.py` and `emailCodes.test.jsx`.

| # | Asked for | How |
|---|---|---|
| 1 | Verify new sign-ups | The account is created only when the code comes back |
| 2 | Forgot and reset password | `/forgot` page, `/auth/password/forgot` and `/reset` |
| 3 | Secure single-use codes | 8 random digits plus a secret ticket in the browser; deleted in one step on use |
| 4, 5 | 10 minutes, 5 tries | Tries are counted before comparing |
| 6 | Cooldown and limits | By email: 1 a minute, 5 an hour, 20 a day. By IP: 30 requests and 60 tries an hour. Stored in MongoDB, so a restart doesn't clear them |
| 7 | No plain codes stored or logged | Keyed hashes (HMAC); a test searches the database and logs |
| 8 | Generic answers | Same answer and work for every address, login included. While email is off, sign-up still says "Email already registered" |
| 9 | End sessions and other codes | In the same database step as the new password |
| 10 | Security notice | Sent after a reset, and again at the next start if it failed |
| 11 | Google after recovery | Connected only with proof of both the mailbox and that Google account |
| 12 | Races, replay, pre-hijacking | Run on a real MongoDB with up to 30 requests at once |
| 13 | Older accounts | Nothing changes for them. Optional "Confirm your email"; a warning after resetting an account that was never confirmed |

Providers (`emailer.py`): Resend and Brevo. Comparison and steps: DEPLOYMENT_AND_ROLLBACK.md.

Also fixed: a password change started with the old password can no longer overwrite a reset that finished meanwhile.
To check that the tests work, five protections were removed one at a time. Four were caught. The fifth (single use) was hidden by other safeguards, so it now has its own test.

### Resend: ready, switched off

**Owner's decision (January 2027):** Resend is the provider. The domain comes after essential development and security testing. Email stays off in every deployed environment until the owner approves it.

- `103de00`: a retry after "still being handled" (409) uses the same key, so it can't send twice. Waiting times asked for by the provider are respected, up to 10 seconds. The startup log says whether email is on.
- Tested with a fake Resend: configuration, sign-up, reset and the notice, through the real Resend code.
- Tested with email off: password and Google sign-in, connecting Google, password change and sign-up all work. Every code route answers 503 and nothing is sent.
- Tested switching it off again: nobody is locked out.

## Independent review (Codex, of `6bf6b00`)

| # | Finding | Status | Where | Proof |
|---|---|---|---|---|
| 1 | Google linked accounts by email | Fixed. An unconnected password account needs its password once. Nothing merged or migrated. Recovery by email was built later, see above | `google_session`, `google_link`, `AuthCallback.jsx` | `test_account_safety.py`, `googleLink.test.jsx` |
| 2 | `client_ip` trusted any sender | Fixed in code. **Render itself not verified** | `security.py`, `TRUSTED_PROXIES` | `test_security_limits.py` |
| 3 | Cookies and mixed credentials | Fixed. Real Google and real browsers on the live domains not tested | `_set_login_cookie`, `_authenticate` | `test_account_safety.py` |
| 4 | Deletion and export | Fixed, including unknown old collections, running requests and interruptions. Production was not looked at | "ACCOUNT DELETION" in `server.py` | `test_account_safety.py` |
| 5 | One EMI hid every debt | Fixed: Loan A + Loan B + Loan A's EMI = ₹5,000 | `match_emis` | `test_finance.py`, `test_money_consistency.py` |
| 6 | Overdue income counted | Fixed: overdue since November, balance ₹0 → day 1 is ₹0 | `forecast_cashflow` | same |
| 7 | Recurring posting could lose a transaction | Fixed. Goal, debt, reward, lesson and check-in writes had the same weakness and are fixed too | `_post_cycle`, `_finish_op` | `test_money_consistency.py` |
| 8 | Tax against official sources | Rules match, no figure changed. Assumptions are now shown. Sources and one gap: "Tax rules" in ARCHITECTURE.md | `finance.py`, `Tax.jsx` | `test_finance.py` |
| 9 | `/insights/summary` | The route never existed in any version, no page calls it, and `test_reports/iteration_2.json` already called it a wrong assumption. The test now checks the real routes and their contents | `test_investments.py` | `test_api_contract.py` |
| 10 | Keep existing features | All earlier tests still pass | | |

Two existing tests were changed, on purpose: the address tests assumed a header could be trusted without knowing who sent it, which was
finding 2; and the insights path above.

One choice to review in 6: income due *today* still counts as expected, and is labelled "Due today".

### Bugs fixed earlier
- The forecast assumed a ₹30,000 bank balance and other made-up figures for people with no data.
- Months changed at 5:30 am India time instead of midnight.
- Only the newest 2,000 transactions were counted.
- Double taps could redeem, pay or post twice.
- Debts that can never be cleared showed a normal payoff time.
- Tax used old slabs, and had no marginal relief just above ₹12 lakh.
- The emergency part of the health score counted savings for any goal.
- Rewards promised an emailed voucher that is never sent.
- Most pages showed nothing at all when loading or saving failed.

## Test results

| Check | Command | Result |
|---|---|---|
| Backend, with failures and races on a real local MongoDB 9.0 | `NUGVIO_TEST_MONGO_URL=mongodb://127.0.0.1:27017 python -m pytest` | 626 passed |
| Backend, memory only | `python -m pytest` | 602 passed, 24 skipped (the skipped ones need MongoDB) |
| Frontend | `yarn test:ci` | 89 passed |
| Production build, warnings as errors | `CI=true REACT_APP_BACKEND_URL=https://nugvio.onrender.com yarn build` | Passed at `a1c122e`; the website hasn't changed since |
| Older live API tests, local server | see TESTING_GUIDE.md | 41 passed |
| Browser walk, local server | `node e2e/smoke.js` | 0 problems |
| Browser walk with a pretend mailbox: sign-up, reset, other device signed out, notice | by hand, local server | 8 of 8 passed at `a1c122e` |
| Restart during a deletion, local server | by hand | Finished at startup |

The new tests were also run against the old code: the ones for each finding failed there.

Not tested: real email delivery, real Google sign-in, real Gemini answers, real phones, Render's proxy, real bank messages, staging. See the end of TESTING_GUIDE.md.

## Blockers before going live

1. **Staging check of the visitor address on Render** (finding 2).
2. **Staging check of real Google sign-in**, including connecting a password account (findings 1 and 3).
3. Comparing a few salaries with the official tax calculator.

## Deferred launch milestones (email)

Postponed by the owner. Going live without them is possible, with email off and the limits below.

- [ ] **Register a domain** (costs money, needs the owner)
- [ ] Create a free Resend account and a sending-only key (the owner)
- [ ] Add and verify the DNS records
- [ ] **Test real email delivery** on staging, including Gmail, Outlook and spam folders
- [ ] Owner approves switching email on in production

Until then: new emails aren't verified, a forgotten password can't be reset, someone who registers your address first blocks it for you (they can't get into your account), and sign-up says when an email is already registered.

## Not done

1. Short-lived tokens and a device list. Designs are in SECURITY.md. They need a decision about domains.
2. Login limits that survive a restart (design: store them in MongoDB).
3. Health score for a new user starts around 40 because "no debts" and "no budgets broken" score full marks. Changing it is a product decision.
4. Health score's debt part uses a fixed ₹5,00,000 scale, not income.
5. Quiz scores are sent by the browser, so points could be faked. Harmless until points have real value.
6. The Rewards page still lists sample vouchers, with a note that none are delivered yet.
7. Unused frontend libraries could be removed.
8. Adding a transaction, a goal contribution or a debt payment has no retry key. If the reply is lost and the user tries again, it counts twice. Recurring posting, imports and the Coach are protected.
9. Just after payday, the 30-day window can miss the next monthly salary by a day (1 January to 31 January) and show "may not cover". The balance forecast is right.
10. Tax rules need a review after every Budget.

## Decisions for the owner
- Should older accounts have to confirm their email some day? Today it is optional.

## Next action
The final development master prompt from the owner. Before launch: set up staging and work through the checklist in [DEPLOYMENT_AND_ROLLBACK.md](DEPLOYMENT_AND_ROLLBACK.md).
