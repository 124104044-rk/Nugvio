# Testing

| Kind | What it proves | Uses |
|---|---|---|
| Backend tests | Calculations, rules, permissions, errors | In-memory database, fake Gemini, internet blocked |
| Race tests | Two taps at once can't spend points twice | A real local MongoDB |
| Live API tests | Older tests against a running server | A local server |
| Frontend tests | Pages show the right thing for each answer | Fake API |
| Production build | It will build on Vercel | |
| Browser walk | Every page opens, and the main flows work | Real browser, local server |

**None of these may point at the live site.** The tests refuse addresses that aren't on your computer.

## Run them

Backend (from `backend/`, with the environment on):
```bash
python -m pytest
```
Frontend (from `frontend/`):
```bash
yarn test:ci
```
Production build, exactly as strict as Vercel. On Windows use Git Bash for this one:
```bash
CI=true REACT_APP_BACKEND_URL=https://nugvio.onrender.com yarn build
```

### With a real database
```bash
NUGVIO_TEST_MONGO_URL=mongodb://127.0.0.1:27017 python -m pytest
```
Each test creates its own temporary database and deletes it.

### Older live API tests
Start the backend on port 8001 with a throwaway `DB_NAME`, then:
```bash
NUGVIO_LIVE_TEST_URL=http://127.0.0.1:8001 python -m pytest -n 0 tests/test_investments.py tests/test_new_features.py tests/test_regression_polish.py
```
`-n 0` matters: these tests share one demo account and disturb each other when run side by side.
All should pass. One of them used to ask for `/insights/summary`, a route no version of the backend ever had and no page calls. It now checks `/action-center` and `/health-score`, which serve those insights. `test_api_contract.py` also checks that every address the website calls exists.

### Browser walk
Needs Playwright, which isn't a project dependency. Once:
```bash
npm install --no-save playwright
```
```bash
npx playwright install chromium
```
It signs up a new person, loses answers on purpose, and looks at a 320-pixel phone. Start the backend on port 8099 with a throwaway `DB_NAME`, `CORS_ORIGINS=http://127.0.0.1:4173` and no Gemini key. Make the production build above, then from `frontend/`:
```bash
node e2e/smoke.js
```
Pictures of every page go to `frontend/e2e/shots/`. Requests meant for the live server are sent to your local one.

### Email
Tests never send email. `tests/test_email_recovery.py` uses a pretend mailbox (`Outbox`) and a pretend provider website.

### Is an error a real one?
- `52 skipped` or similar without `NUGVIO_TEST_MONGO_URL`: normal. Those tests need a real database.
- Two warnings about a deprecated name come from a library, not from NugVio.

### Going up and down a version
Before launch the move itself was tested: the live version made an account and records, the new version opened the same database, then the live version again. Repeat this on staging when the database changes. Copy the old code with `git archive` into another folder, and give both versions the same throwaway `DB_NAME`.

## Writing a test

Copy a short one from `backend/tests/test_features.py`:

```python
def test_emergency_target_for_a_new_user_is_not_divided_by_three(app):
    app.post("/expenses", description="Rent", amount=9000, category="Rent")
    assert app.get("/emergency-fund?months=6")["recommended"] == 54000
```

1. Work out the right answer **by hand** before running it.
2. Name it after the behaviour, not the function.
3. When you fix a bug, write the test first and watch it fail.
4. If a test fails, find out why. Don't delete it or change the expected number just to make it pass.

## Needs you (no one can test these without your accounts)

- [ ] Real emails on staging: do they arrive, and not in spam?
- [ ] Google sign-in, start to finish, on staging
- [ ] A real Coach answer with your Gemini key
- [ ] The Android and iPhone browsers you care about
- [ ] Real bank messages: cover the account numbers, then see what the import finds. Formats differ between banks
