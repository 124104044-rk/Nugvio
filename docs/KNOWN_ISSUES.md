# Known issues

Security designs that were postponed are in [SECURITY.md](SECURITY.md). Product ideas are in [FUTURE_IDEAS.md](FUTURE_IDEAS.md).

## Must be settled before launch

| # | Issue | Severity | Who | What to do |
|---|---|---|---|---|
| 1 | How Render reports visitors' addresses was never seen. If it's wrong, all visitors share one login limit | High | Owner, staging | The "visitor address" checks in DEPLOYMENT |
| 2 | Real Google sign-in and connecting an account were never tried | High | Owner, staging | Staging checklist |
| 3 | The free Gemini service may use and read what is sent | High | Owner, costs money | A billed project, or no key until then |
| 4 | No privacy policy or terms | High | Owner, professional | [PRIVACY_AND_REGULATION.md](PRIVACY_AND_REGULATION.md) |
| 5 | Nobody outside the project has reviewed the newest work | Medium | Codex or a person | [AGENT_HANDOVER.md](AGENT_HANDOVER.md) has the request |
| 6 | Tax figures weren't compared with the official calculator | Medium | Owner, 15 minutes | Try ₹8, ₹12.75, ₹13, ₹25 and ₹60 lakh |

## Known and accepted for a small beta

| # | Issue | Severity | Why it's acceptable, or the fix |
|---|---|---|---|
| 7 | Forgotten passwords can't be reset while email is off | Medium | Needs the domain. Say so to testers |
| 8 | Someone can register another person's email first while email is off | Medium | They can't get into the real owner's account or data. Solved by switching email on |
| 9 | An account whose email was never confirmed can't be recovered by email | Medium | Safe on purpose. See "Older accounts" in SECURITY |
| 10 | Limits are counted in memory | Medium | Run one server process. A restart resets them. Fix: store them in MongoDB, as the email limits already are |
| 11 | The login pass is in `localStorage` | Medium | The website's security policy blocks outside scripts. Design for the fix: SECURITY, B and C |
| 12 | Google sign-in depends on Emergent's demo service | Medium | Replace it with Google's own sign-in before growing |
| 13 | Posting an EMI that is linked to a debt doesn't lower the debt | Medium | Record the payment on the Debts page too. Product decision: should it happen by itself? |
| 14 | The debt part of the health score uses a fixed ₹5,00,000 | Low | Should depend on income. It would change people's scores |
| 15 | The browser reports quiz scores | Low | Points have no value. Must be fixed before they ever do |
| 16 | Deleting a record, then a late retry of its first "add", brings it back | Low | Needs a lost answer and a deletion within moments |
| 17 | Currency changes only the symbol | Low | The app is meant for rupees |
| 18 | Old reward history may still show voucher names from before | Low | Old text only |
| 19 | Some unused frontend libraries | Low | They don't reach the browser. Remove in a quiet moment |
| 20 | Build tools have reported weaknesses without a fix (`svgo`, `css-what`, `html-minifier-terser`) | Low | Used only while building, on our own files. Solved by moving from Create React App to Vite some day |
| 21 | `/allocate` isn't used by any page | Low | Keep or remove |
| 22 | The logo comes from Emergent's server | Low | Save it in `frontend/public/` |

## Changed since the last progress report

Solved: retries counting twice, the 31-day payday gap, new users starting at a score of 40, and voucher samples.
