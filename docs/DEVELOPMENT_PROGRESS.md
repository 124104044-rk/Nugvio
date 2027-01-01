# Progress (read this first when resuming)

**Branch:** `dev/autonomous-sprint`, started from `integration/security-coach` at `d25acdd`.
**Latest commit:** run `git log -1`. The code described here was last tested at the commit before this file was added.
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
| next | Landing page no longer advertises vouchers, a paid plan or a trial |

### Bugs fixed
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

| Check | Result |
|---|---|
| Backend, including races on a real MongoDB 9.0 | 471 passed |
| Frontend | 76 passed |
| Production build with warnings as errors | Passed. First download 118 kB, was 248 kB |
| Browser walk: 17 pages × desktop, dark mobile, new user; 8 flow checks | 0 problems |
| Older live API tests, one at a time, local server | 38 passed, **1 failed**: `/insights/summary` doesn't exist. Not caused by this work |

Not tested: Google sign-in, real Gemini answers, real phones, Render's proxy, real bank messages, staging. See the list at the end of TESTING_GUIDE.md.

## Not done

1. Email verification, password reset, short-lived tokens, device list. Designs are in SECURITY.md. They need an email provider and a decision about domains.
2. Login limits that survive a restart (design: store them in MongoDB).
3. Health score for a new user starts around 40 because "no debts" and "no budgets broken" score full marks. Changing it is a product decision.
4. Health score's debt part uses a fixed ₹5,00,000 scale, not income.
5. Quiz scores are sent by the browser, so points could be faked. Harmless until points have real value.
6. The Rewards page still lists sample vouchers, with a note that none are delivered yet.
7. Unused frontend libraries could be removed.
8. Tax slabs came from secondary websites, not the Income Tax Department. Confirm them, and update them each year.

## Decisions for the owner
- Is there an email provider you want to use, and a budget for it?
- Build `/insights/summary`, or drop its test?

## Next action
Set up staging and work through the checklist in [DEPLOYMENT_AND_ROLLBACK.md](DEPLOYMENT_AND_ROLLBACK.md).
