# Running NugVio on your computer

You need [Python 3.13](https://www.python.org/downloads/) and [Node.js 22](https://nodejs.org/) (the versions this was tested with; Python must be 3.10 or newer), Git, and
[MongoDB Community Server](https://www.mongodb.com/try/download/community) running locally.

**Never use the production database address on your computer.** One wrong click would change real people's records.

## 1. Get the code

```bash
git clone https://github.com/124104044-rk/Nugvio.git
```
```bash
cd Nugvio
```
```bash
git switch dev/autonomous-sprint
```

## 2. Backend

```bash
cd backend
```
```bash
python -m venv .venv
```
Turn the environment on. Windows:
```bash
.venv\Scripts\activate
```
Mac or Linux:
```bash
source .venv/bin/activate
```
```bash
pip install -r requirements-dev.txt
```

Create `backend/.env` (Git ignores it; check with `git status` that it isn't listed):

```
MONGO_URL=mongodb://127.0.0.1:27017
DB_NAME=nugvio_local
JWT_SECRET=any-long-random-text-for-your-computer-only
CORS_ORIGINS=http://localhost:3000
GEMINI_API_KEY=
```

Without a Gemini key everything works except Coach answers.

```bash
uvicorn server:app --reload --port 8001
```

Open http://localhost:8001/api/. You should see `"status":"ok"`.

## 3. Frontend (in a second terminal)

Create `frontend/.env.local`:

```
REACT_APP_BACKEND_URL=http://localhost:8001
```
```bash
cd frontend
```
```bash
corepack enable
```
```bash
yarn install --frozen-lockfile
```
```bash
yarn start
```

Open http://localhost:3000 and sign in to the demo with `demo@nugvio.in` / `Nugvio@123`, or sign up.

## Settings (environment variables)

| Name | Where | Needed | Meaning |
|---|---|---|---|
| `MONGO_URL`, `DB_NAME` | backend | yes | Which database. **Secret** |
| `JWT_SECRET` | backend | yes | Signs logins. Changing it signs everyone out. **Secret** |
| `CORS_ORIGINS` | backend | yes in production | Websites allowed to use the API, separated by commas. `*` is ignored: without an address, only `http://localhost:3000` works |
| `GEMINI_API_KEY` | backend | for the Coach | **Secret** |
| `GEMINI_MODEL`, `GEMINI_THINKING_LEVEL` | backend | no | Override the Coach model settings |
| `COACH_DAILY_LIMIT`, `COACH_DEMO_DAILY_LIMIT` | backend | no | Answers per day (5 and 50) |
| `TRUSTED_PROXIES` | backend | no | Proxies allowed to report the visitor's address. Default `private,cloudflare`, meant for Render. Also accepts networks such as `203.0.113.0/24`, or `none` |
| `ENABLE_API_DOCS` | backend | no | `1` shows `/docs`. Only on your own computer |
| `PYTHON_VERSION` | Render | yes | `3.13.18`. Render reads it to choose Python |
| `EMAIL_PROVIDER` | backend | no | `resend` (chosen) or `brevo`. **Leave it unset** until the owner approves: then no email is ever sent |
| `EMAIL_API_KEY`, `EMAIL_FROM` | backend | with a provider | The provider's key (**secret**) and the sender address you verified there |
| `EMAIL_DAILY_LIMIT` | backend | no | Most emails a day. Default 90 (Resend) or 280 (Brevo), just inside the free plans |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | backend | no | The public demo account. It has no special powers |
| `REACT_APP_BACKEND_URL` | frontend | yes | The backend address. Public, so never put a secret in a `REACT_APP_` setting |

## Common errors

| What you see | Why | Fix |
|---|---|---|
| `KeyError: 'MONGO_URL'` | `.env` is missing or in the wrong folder | It must be `backend/.env` |
| `ServerSelectionTimeoutError` | MongoDB isn't running | Start MongoDB |
| `CORS policy` in the browser console | The backend doesn't know your website address | Add it to `CORS_ORIGINS`, exactly, with no `/` at the end. Restart |
| "Couldn't reach the NugVio server" | Backend stopped, or `REACT_APP_BACKEND_URL` is wrong | Start it; restart `yarn start` after editing `.env.local` |
| "Waking up the server…" on the live site | Render's free plan sleeps when idle | Wait up to a minute |
| Vercel build stops with a message about `vercel.json` | The backend address isn't in the security policy | Put the same address in `connect-src` in `frontend/vercel.json` |
| Vercel build fails on a warning | Vercel treats warnings as errors | Run `CI=true yarn build` locally and fix the warning |
| `422` response | The data was rejected | Read `detail` in the response; it names the field |
