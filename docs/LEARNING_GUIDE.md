# Learning guide

Written for someone new to coding, using real pieces of NugVio.

## Ten ideas that explain most of the code

1. **Frontend and backend.** The frontend is what you see. The backend keeps data and rules. Anyone can change what their own browser sends, so the backend checks everything again.
2. **API.** The list of requests the backend answers. `GET` reads, `POST` adds, `PATCH` changes, `DELETE` removes.
3. **Component.** A function that returns a piece of screen. `SetupCard.jsx` is a good small one.
4. **State.** What a component remembers: `const [amt, setAmt] = useState("")`. Changing it redraws the screen.
5. **Effect.** Code that runs after drawing, such as loading data. `useLoad("/networth")` wraps this for you.
6. **Validation.** `amount: float = Field(gt=0, le=MAX_RUPEES)` refuses zero and absurd amounts before your code runs.
7. **Async / await.** "Start this, and let others work while I wait." Forgetting `await` is a very common bug.
8. **Hashing.** Passwords are stored as one-way fingerprints, so even we can't read them.
9. **Pure function.** Same input, same output, touches nothing else. `finance.py` is full of them, which is why it is easy to test.
10. **Race condition.** Two things happening at once and spoiling each other. See "Two taps at once" in ARCHITECTURE.md.

## Git in five minutes

- **Commit:** a saved checkpoint with a message.
- **Branch:** a separate line of work. `main` and `competition-deployment` are protected by agreement: don't work on them directly.
- **Push:** send your commits to GitHub.
- **Pull request (PR):** "please look at these changes before they join another branch."

Start new work:
```bash
git switch dev/autonomous-sprint
```
```bash
git pull
```
```bash
git switch -c feature/my-small-change
```
Save it:
```bash
git status
```
```bash
git add frontend/src/pages/Goals.jsx
```
```bash
git commit -m "Show months left on each goal"
```
```bash
git push -u origin feature/my-small-change
```
Always read `git status` before committing. If you see `.env`, stop.

## Add a small feature safely: "months left" on a goal

1. **Find it.** The Goals page is `pages/Goals.jsx`, which loads `/goals-autopilot`. Search for that in `server.py`.
2. **Is the data already there?** Yes: `_goal_pace` returns `days_left`. No backend change is needed.
3. **Make the smallest change.** Near the target date in `Goals.jsx`:
   ```jsx
   <div className="text-xs">{Math.ceil(g.days_left / 30)} months left</div>
   ```
4. **Think about odd cases.** What if the date has passed, and `days_left` is 0? What does an old record look like?
5. **Look at it** on a phone-sized window and in dark mode.
6. **Test:** `yarn test:ci`, then the production build.
7. **Commit, push, open a PR** and read your own changes once more.

If you need new backend data, do the backend and its test first, then the page.

### Before you call it done
- [ ] Is every database query limited to `user["id"]`?
- [ ] What does a brand-new user with no data see? It must not be an invented number
- [ ] What happens if the request fails? Use `useLoad` and `attempt`
- [ ] Does every icon-only button have an `aria-label`?
- [ ] Money through `inr()` / `rupees()`, dates through the date helpers?

## What was built in this sprint, and what each part teaches

| Phase | What and why | Main files | Check it yourself | Learn |
|---|---|---|---|---|
| 0 Tests | The frontend tests couldn't start at all. Now both suites run anywhere, offline | `craco.config.js`, `conftest.py` | `yarn test:ci` | Mocks, reproducible setups |
| 1 Security | Login limits, password rules, security headers, Coach limits | `security.py`, `vercel.json` | 6 wrong passwords in a row | Hashing, headers, rate limits |
| 2 Reliability | Errors were silent, and double taps could count twice | `useLoad.js`, `server.py` | Stop the backend and open Budgets | Error handling, atomic updates |
| 3 Account | Change password, sign out devices, export, delete | `AccountSettings.jsx`, `/account/*` | Two browsers, one account | Tokens, cross-site requests |
| 4 Transactions | Dates, income sources, pasted messages, duplicates | `txn_import.py`, `ImportMessages.jsx` | Paste the same message twice | Regular expressions, idempotency |
| 5 Forecast | It used invented figures. Now only recorded data | `finance.py`, `Cashflow.jsx` | Compare with your own sums | Pure functions, time zones |
| 6 Investments | Illustration clearly separate from facts, risk notes | `Investments.jsx` | Change a SIP's assumed return | Compound growth |
| 8 Experience | Set-up list, hide amounts, dark mode, faster first load | `SetupCard.jsx`, `Page.jsx` | The eye button | Lazy loading, accessibility |

## Where to go next
- [MDN: JavaScript first steps](https://developer.mozilla.org/en-US/docs/Learn_web_development)
- [React: Quick start](https://react.dev/learn)
- [FastAPI tutorial](https://fastapi.tiangolo.com/tutorial/)
