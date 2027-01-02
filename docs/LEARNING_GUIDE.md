# Learning guide

For a founder who built NugVio with AI and wants to understand, check and maintain it. Every example is from this project.

**How to use it:** run NugVio first ([steps](DEVELOPMENT_SETUP.md)). Do one topic a day, in order. Type the examples yourself, and do the exercise before moving on.
Do every exercise on a practice branch, so nothing can break:
```bash
git switch -c practice/learning
```

- [Part 1: the website](#part-1-the-website) (topics 1 to 6)
- [Part 2: the server and the data](#part-2-the-server-and-the-data) (7 to 12)
- [Part 3: safety](#part-3-safety) (13 to 17)
- [Part 4: working like a developer](#part-4-working-like-a-developer) (18 to 22)
- [Step-by-step recipes](#step-by-step-recipes)
- [Checking code an AI wrote](#checking-code-an-ai-wrote)

---

## Part 1: the website

### 1. How a website works
**Simply:** your browser asks a server for something, and the server answers. NugVio has two: Vercel sends the page (the *frontend*), and Render answers questions about your money (the *backend*). The backend keeps the data in MongoDB.
**Why NugVio needs it:** anyone can change what their own browser does. So the rules that matter, such as "you can only see your own money", live in the backend.
**Files:** `frontend/`, `backend/`, and the picture in [ARCHITECTURE.md](ARCHITECTURE.md).
**Example:** opening Goals makes the browser send `GET /api/goals-autopilot`. The answer is text like `{"goals": [{"title": "Trip", …}]}`. React turns it into cards.
**Exercise:** open NugVio, press F12, choose *Network*, then open Goals. Click the `goals-autopilot` line and read its *Response*.
**Common mistakes:** thinking a hidden button protects something. It doesn't: people can send the request without it.

### 2. HTML
**Simply:** the parts of a page: headings, buttons, boxes. `<button>Add</button>` is a button.
**Why:** the right element brings behaviour for free. A `<button>` works with a keyboard and a screen reader; a clickable `<div>` doesn't.
**Files:** `frontend/public/index.html` is the only HTML file. The rest is written inside React files (`.jsx`).
**Example** (`QuickStart.jsx`): a label tied to its box, so tapping the words selects the box:
```jsx
<label htmlFor="qs-balance">Money you have now</label>
<input id="qs-balance" type="number" min="0" />
```
**Exercise:** in `Goals.jsx`, find an icon-only button and its `aria-label`. What would a blind user hear without it?
**Common mistakes:** a button inside a form submits the form. If it shouldn't, write `type="button"`.

### 3. CSS
**Simply:** how things look. NugVio uses *Tailwind*: short class names such as `p-5` (space inside) and `text-sm` (small text).
**Why:** one set of colours for the whole app, in light and dark mode.
**Files:** `frontend/src/index.css` holds the colours and the shared styles `card`, `input` and `pill-btn`.
**Example:** a colour with a name. Dark mode gives the same name another value:
```css
:root { --text-good: #15803D; }
[data-theme="dark"] { --text-good: #4ADE80; }
```
**Exercise:** change `--text-good` to another colour, look at Net Worth in both modes, then undo it with `git restore src/index.css`.
**Common mistakes:** writing `color: "#16A34A"` directly. It looks fine in one mode and is hard to read in the other. Use `var(--text-good)`.

### 4. JavaScript
**Simply:** the language of the browser. Three things cover most of this code: functions, lists and waiting.
**Why:** everything that happens when you tap something.
**Files:** `frontend/src/lib/currency.js` and `dates.js` are short and have no screen parts. Start there.
**Example** (`currency.js`): missing is not zero.
```js
const v = typeof n === "number" ? n : parseFloat(n);
if (!Number.isFinite(v)) return "–";     // no number: show a dash, never ₹0
```
`await` means "wait for this, and let others work meanwhile":
```js
const { data } = await api.get("/goals");
```
**Exercise:** in the browser console (F12), type `(150000).toLocaleString("en-IN")`. Then try `"en-US"`.
**Common mistakes:** forgetting `await`. You then get a *promise* instead of the data. And `"5" + 1` is `"51"`: turn typed text into a number first with `Number(...)`.

### 5. React components
**Simply:** a component is a function that returns a piece of screen. You build pages from them like blocks.
**Why:** the payday answer appears on two pages but is written once.
**Files:** `frontend/src/pages/` (one per screen) and `frontend/src/components/` (shared). `PaydayCard.jsx` is a good one to read.
**Example:** Cashflow asks for the detailed version, the Dashboard for the short one:
```jsx
<PaydayCard data={d} details />
<PaydayCard data={cashflow} />
```
`data` and `details` are *props*: what the parent passes in.
**Exercise:** in `PaydayCard.jsx`, change the title for `tight`. Find where it shows by adding a small balance and a payday.
**Common mistakes:** a list without a `key`. React then mixes up rows. Use the record's id, as in `rows.map(g => <div key={g.id}>…)`.

### 6. React state, hooks and routing
**Simply:** *state* is what a component remembers. Changing it redraws the screen. *Hooks* are functions starting with `use`. *Routing* decides which page an address opens.
**Why:** the form keeps what you typed; the page reloads its data after saving.
**Files:** `frontend/src/lib/useLoad.js` (loading and saving, used by most pages), `frontend/src/App.js` (addresses).
**Example:**
```jsx
const [amt, setAmt] = useState("");          // remember the amount, empty at first
const page = useLoad("/networth");           // page.data, page.error, page.reload()
<Route path="/app/networth" element={<Protected><NetWorth /></Protected>} />
```
**Exercise:** open `NetWorth.jsx`. Find what happens between tapping "+" and the new row appearing. Name each step.
**Common mistakes:** changing state directly (`rows.push(x)`). React doesn't notice. Write `setRows([...rows, x])`.

---

## Part 2: the server and the data

### 7. Python fundamentals
**Simply:** the backend's language. Indentation groups lines: there are no `{ }`.
**Why:** every calculation is Python.
**Files:** `backend/finance.py`. Its functions are *pure*: same input, same answer, and they touch nothing else. That makes them easy to test.
**Example:**
```python
PER_MONTH = {"weekly": 52 / 12, "monthly": 1, "yearly": 1 / 12}
total = sum(r["amount"] * PER_MONTH[r["frequency"]] for r in rows if r["active"])
```
Read it aloud: "the sum of amount times monthly share, for each row that is active".
**Exercise:** from `backend/`, run `python`, then:
```python
import finance as f
from datetime import date
f.next_due(date(2027, 1, 31), "monthly", 31)
```
Why isn't the answer 31 February?
**Common mistakes:** `r["type"]` crashes if an old record has no `type`. Use `r.get("type")`. And `if amount:` is false for 0; write `if amount is None:` when you mean "missing".

### 8. FastAPI
**Simply:** it connects an address to a Python function.
**Why:** it checks the data before your code runs, and refuses nonsense.
**Files:** `backend/server.py`. Search for `@api.` to see every route.
**Example:**
```python
@api.get("/recurring")
async def list_recurring(user: dict = Depends(get_current_user)):
```
`Depends(get_current_user)` means: find out who is asking first. No login, no answer.
```python
amount: float = Field(gt=0, le=MAX_RUPEES)     # refuses 0, minus and absurd amounts
```
**Exercise:** start the backend with `ENABLE_API_DOCS=1` in `backend/.env` and open http://localhost:8001/docs. Try `POST /api/expenses` with amount -5.
**Common mistakes:** forgetting `Depends(get_current_user)`. The test `test_every_private_route_needs_a_login` catches that.

### 9. HTTP requests and status codes
**Simply:** each request has a *method* (what to do) and each answer a *number* (how it went).
**Why:** the app shows "log in again" for 401 but "try again" for 503.
**Files:** `frontend/src/lib/api.js`, and the table in [API_REFERENCE.md](API_REFERENCE.md).

| Number | Meaning | Whose problem |
|---|---|---|
| 200 | Fine | |
| 401 | Not signed in | The visitor's |
| 404 | Not there, or not yours | |
| 422 | The data is wrong | The sender's |
| 429 | Too many requests | Wait |
| 500, 503 | The server failed | Ours. Read Render's log |

**Exercise:** stop the backend and open Budgets. What does the page show? Find that text in the code.
**Common mistakes:** treating "no answer" as "it didn't happen". The server may have saved it and the answer got lost. `frontend/src/lib/postOnce.js` exists for that.

### 10. REST APIs
**Simply:** a tidy way to name requests. The address says *what*, the method says *what to do*.
**Why:** you can guess a route without looking it up.
**Example:** `GET /goals` lists, `POST /goals` adds, `PATCH /goals/123` changes, `DELETE /goals/123` removes.
**Files:** [API_REFERENCE.md](API_REFERENCE.md); `test_api_contract.py` checks that every address the website calls exists.
**Exercise:** list the four requests for debts. Which pages call them?
**Common mistakes:** changing data in a `GET`. Browsers may repeat or preload those.

### 11. MongoDB
**Simply:** it stores records that look like JSON, in groups called *collections*.
**Why:** it keeps everyone's money records.
**Files:** the collection list in [ARCHITECTURE.md](ARCHITECTURE.md#data-in-mongodb).
**Example:** read, and change in one step:
```python
await db.goals.find({"user_id": user["id"]}).to_list(50)
await db.goals.update_one({"id": gid, "user_id": user["id"]}, {"$inc": {"saved_amount": 500}})
```
**The most important rule in this project:** every query contains `"user_id": user["id"]`. Without it, one person sees another's money.
**Exercise:** install MongoDB Compass, connect to `mongodb://127.0.0.1:27017` (your computer, never the live one), and find a goal you added.
**Common mistakes:** read, add in Python, write back. Two taps at once then lose one. Use `$inc`.

### 12. Database schemas and indexes
**Simply:** a *schema* is the agreed shape of a record. An *index* is like the index of a book: it finds records without reading everything. A *unique* index also refuses duplicates.
**Why:** unique indexes are what stops the same payment being saved twice, even when two requests arrive together.
**Files:** the end of `backend/server.py` (`create_index`) and the `…In` classes near the top.
**Example:** one retry id per user:
```python
await db.goals.create_index([("user_id", 1), ("request_id", 1)], unique=True, …)
```
**Exercise:** open `test_ten_at_the_same_moment_count_once` in `tests/test_retry_safety.py`. What would happen without that index?
**Common mistakes:** adding a required field and forgetting that old records don't have it. Always read new fields with a default.

---

## Part 3: safety

### 13. Authentication and authorization
**Simply:** *authentication* is "who are you?". *Authorization* is "may you do this?".
**Why:** being signed in doesn't let you open someone else's goal.
**Files:** `get_current_user` in `server.py`; `tests/test_access_control.py`, where a second person tries every route with the first person's ids.
**Example:** the id comes from the login, never from the request:
```python
doc = {**body.model_dump(), "user_id": user["id"]}      # right
doc = {"user_id": body.user_id}                          # wrong: anyone could type any id
```
**Exercise:** on your practice branch, remove `"user_id": user["id"]` from `del_goal` and run `python -m pytest tests/test_access_control.py`. Watch it fail, then undo it.
**Common mistakes:** answering "not allowed" for someone else's record. That reveals it exists. NugVio answers 404.

### 14. JWTs, cookies and sessions
**Simply:** after login you get a signed pass (a *JWT*). You show it with every request. It can't be changed without breaking the signature. A *cookie* is a pass the browser sends by itself.
**Why:** the server remembers who you are without asking for the password each time.
**Files:** `make_token`, `_user_from_token` and `_block_cross_site` in `server.py`; `frontend/src/lib/auth.jsx`.
**Example:** "Sign out other devices" raises a number on the user. Older passes carry the old number and stop working:
```python
"sv": session_version,
```
**Exercise:** copy your token (F12 → Application → Local Storage → `nugvio_token`) for the *demo account on your computer* and paste it into [jwt.io](https://jwt.io). You can read it. Can you change it? Never paste a real token there.
**Common mistakes:** putting secrets in a JWT. Anyone can read it; they just can't change it.

### 15. Environment variables
**Simply:** settings kept outside the code, such as passwords and addresses.
**Why:** the code is on GitHub. Keys must not be.
**Files:** `backend/.env` on your computer (Git ignores it), Render's *Environment* page live. The full list is in [DEVELOPMENT_SETUP.md](DEVELOPMENT_SETUP.md#settings-environment-variables).
**Example:** `JWT_SECRET = os.environ["JWT_SECRET"]` stops the server if it's missing. Better than running unsafely.
**Exercise:** rename `.env` for a moment and start the backend. Read the error's last line.
**Common mistakes:** a secret in a `REACT_APP_…` setting. Those are built into the website and everybody can read them. If a key ever reaches GitHub, make a new key; deleting the commit isn't enough.

### 16. Security fundamentals
**Simply:** assume every request may be from someone unfriendly.
**Why:** this is people's money data.
**Files:** [SECURITY.md](SECURITY.md), `backend/security.py`.

| Danger | NugVio's answer |
|---|---|
| Guessing passwords | 5 tries, then a wait |
| Stolen database | Passwords are *hashes*: fingerprints that can't be turned back |
| Another website using your login | Only listed websites are accepted (`CORS_ORIGINS`) |
| Huge or endless requests | Size and speed limits |
| Text that pretends to be a command | Inputs must be plain text; search text is never treated as a pattern |

**Exercise:** type a wrong password six times. Read `LoginLimiter` and find where the 5 is.
**Common mistakes:** turning a protection off "to test something" and committing it.

### 17. Gemini integration
**Simply:** the backend sends Gemini a question plus a summary of the user's numbers, and gets text back.
**Why in the backend:** the key stays secret, and limits can't be skipped.
**Files:** "AI COACH" in `server.py`; `Coach.jsx`; `CoachConsent.jsx`.
**Example:** missing data is said out loud, so the AI doesn't invent it:
```
Investments: none recorded.
```
**Three things enforced by code, not by asking the AI nicely:** nothing is sent before the user agreed; the AI only gets that one user's data; buttons under an answer can only open pages from a fixed list.
**Exercise:** read `test_coach_consent.py`. Explain in one sentence what each test proves.
**Common mistakes:** trusting an AI's arithmetic. NugVio calculates; the AI explains.

---

## Part 4: working like a developer

### 18. Git and GitHub
**Simply:** Git saves checkpoints (*commits*) of your project. GitHub keeps a copy online.
**Why:** any mistake can be undone, and you can see who changed what, and why.
**Example:** see the last five checkpoints, then what one of them changed:
```bash
git log --oneline -5
```
```bash
git show --stat HEAD
```
**Exercise:** find the commit that added the payday answer, using `git log --oneline --grep=payday`.
**Common mistakes:** one giant commit called "changes". Commit one idea at a time.

### 19. Branches, commits and pull requests
**Simply:** a *branch* is a separate line of work. A *pull request* asks to join it into another branch, and shows every difference first.
**Why:** `competition-deployment` is the live version. Work happens on `dev/autonomous-sprint` or your own branch, never directly on the live one.
**Files:** [recipe below](#make-a-separate-branch).
**Exercise:** make a branch, change one word, commit, push, and look at the difference on GitHub. Then close it without merging.
**Common mistakes:** `git push --force`. It can erase other people's work. This project never uses it.

### 20. Testing and debugging
**Simply:** a test is a small program that checks another one.
**Why:** you can't click through 17 pages after every change. The tests do it in about a minute.
**Files:** [TESTING_GUIDE.md](TESTING_GUIDE.md), `backend/tests/`, `frontend/src/__tests__/`.
**Example** (`test_payday.py`), with the sum worked out by hand:
```python
# 20000 to start, 8000 rent, 22 days of 200 a day: 20000 - 8000 - 4400 = 7600
assert p["left"] == 7600
```
**Exercise:** change the rent from `8000` to `9000` in the real test (`bill("Rent", 8000, …)`). Predict the failure message before running it.
**Common mistakes:** changing the expected number until it passes. First find out which side is wrong.

### 21. Vercel and Render deployment
**Simply:** each watches one Git branch. A new commit there goes live by itself.
**Why it matters:** merging *is* publishing. Check which branch they watch before merging.
**Files:** [DEPLOYMENT_AND_ROLLBACK.md](DEPLOYMENT_AND_ROLLBACK.md), `frontend/vercel.json`.
**Exercise:** open both dashboards. Write down the branch, and where *Rollback* is. Change nothing.
**Common mistakes:** pointing a test copy at the live database. And forgetting that Render's free plan sleeps: the first visit can take a minute.

### 22. Production monitoring and rollback
**Simply:** monitoring is noticing problems before users tell you. Rollback is going back to the last good version.
**Why:** a fast undo beats a hurried fix.
**Files:** `GET /api/health` answers `{"status":"ok"}` only if the database works. "Undoing it" in [DEPLOYMENT_AND_ROLLBACK.md](DEPLOYMENT_AND_ROLLBACK.md).
**Exercise:** on your computer, stop MongoDB and open http://localhost:8001/api/health.
**Common mistakes:** restoring a database backup to fix a code problem. That erases everything people entered since.

---

## Step-by-step recipes

### Run NugVio on your computer
[DEVELOPMENT_SETUP.md](DEVELOPMENT_SETUP.md). Short version, once set up: start MongoDB, then in `backend/`:
```bash
uvicorn server:app --reload --port 8001
```
and in `frontend/`, in a second terminal:
```bash
yarn start
```

### Make a separate branch
```bash
git switch dev/autonomous-sprint
```
```bash
git pull
```
```bash
git switch -c feature/days-left
```

### Make a small frontend change: "days left" on a goal
1. The Goals page is `frontend/src/pages/Goals.jsx`. It loads `/goals-autopilot`, whose answer already has `days_left`. So the backend needs no change.
2. Under the line with `by {showDate(g.target_date)}`, add:
   ```jsx
   {g.days_left > 0 && <div className="text-xs">{g.days_left} days left</div>}
   ```
3. Think: what if the date has passed? `days_left` is 0, so nothing is shown.
4. Look at it on a narrow window and in dark mode, then run `yarn test:ci`.

### Make a simple backend endpoint: how many goals are finished
In `backend/server.py`, after the `/goals` routes:
```python
@api.get("/goals/summary")
async def goals_summary(user: dict = Depends(get_current_user)):
    goals = await db.goals.find({"user_id": user["id"]}, PUBLIC).to_list(50)
    done = sum(1 for g in goals if g.get("saved_amount", 0) >= g["target_amount"])
    return {"total": len(goals), "done": done}
```
Three things to check every time: it needs a login, the query has `user_id`, and a new user gets a sensible answer (`{"total": 0, "done": 0}`).

### Add a test for it
At the end of `backend/tests/test_features.py`:
```python
def test_goals_summary_counts_finished_goals(app):
    assert app.get("/goals/summary") == {"total": 0, "done": 0}
    app.post("/goals", title="A", target_amount=100, target_date=app.day(9), saved_amount=100)
    app.post("/goals", title="B", target_amount=100, target_date=app.day(9))
    assert app.get("/goals/summary") == {"total": 2, "done": 1}
```
```bash
python -m pytest tests/test_features.py -k summary
```
Break the endpoint on purpose (change `>=` to `>`). The test must fail. If it doesn't, it proves nothing.

### Read database records safely
- Only the database on your computer. Never the live address.
- Use MongoDB Compass and only *look*. To change something, use the app.
- Need to know something about live data? Write down the question first. Ask for the smallest answer, such as a count, not people's records.

### Debug a failed request
1. F12 → *Network* → do it again → click the red line.
2. Look at the **number** (topic 9), then *Response*: `detail` usually says it in words.
3. 422: compare *Payload* with the route's `…In` class in `server.py`. 401: log in again. 404: whose record is it?
4. 500: read the terminal where the backend runs. Start at the **last** line, then find the lowest line that names a file in `backend/`.
5. No number at all: the backend is stopped, or the browser blocked it (look for "CORS" in *Console*).
6. Write a test that fails the same way. Then fix it.

### Commit a change
```bash
git status
```
Stop if you see `.env` or a file you don't recognise.
```bash
git diff
```
```bash
git add frontend/src/pages/Goals.jsx
```
```bash
git commit -m "Show days left on each goal"
```
```bash
git push -u origin feature/days-left
```

---

## Checking code an AI wrote

AI code often *looks* right. Your job is not to rewrite it, but to ask good questions.

1. **Read the file list first.** You asked for a colour change and it touched `server.py`? Ask why.
2. **Read the removed lines.** A deleted check, test or `user_id` is more dangerous than any new line.
3. **Ask it to explain** one part "as if to a beginner, with the exact line". Vague answers are a warning.
4. **Check these:**
   - [ ] Every new query has `"user_id": user["id"]`
   - [ ] No key, password or real person's data in the code
   - [ ] Missing data is shown as missing, not as ₹0 or an invented figure
   - [ ] A new "add" or "pay" button uses `postOnce`, so a retry doesn't count twice
   - [ ] No test was deleted, skipped or given a new expected number without a reason you understand
   - [ ] No new package, paid service or outside address you didn't agree to
   - [ ] Claims like "bank-grade" or "guaranteed" are not in the text
5. **Run it yourself:** both test suites, then the feature on a narrow screen, with an empty account, and with the internet switched off halfway.
6. **Ask what was not tested.** An honest answer always has something in it.

Useful prompt: *"List every file you changed and why. Then name the three riskiest lines, and what you did not test."*

## Where to go next
- [MDN: learn web development](https://developer.mozilla.org/en-US/docs/Learn_web_development)
- [React: quick start](https://react.dev/learn)
- [FastAPI tutorial](https://fastapi.tiangolo.com/tutorial/)
