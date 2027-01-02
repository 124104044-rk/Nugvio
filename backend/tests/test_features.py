"""API tests for transactions, recurring items, forecast, import, rewards and account tools.
Offline by default. The races are also run against a real MongoDB when NUGVIO_TEST_MONGO_URL is set
(a throwaway local server only)."""
import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest

pytest.importorskip("mongomock_motor")
from fastapi.testclient import TestClient  # noqa: E402

from test_auth_startup import ORIGIN, _load_server  # noqa: E402

PW = "Passw0rd!x"


class App:
    def __init__(self, server, c):
        self.server, self.c = server, c
        self.h, self.uid = self.register("t@x.in")

    def register(self, email):
        r = self.c.post("/api/auth/register", json={"name": "T", "email": email, "password": PW}).json()
        self.c.cookies.clear()
        return {"Authorization": f"Bearer {r['token']}"}, r["id"]

    def call(self, method, path, code=200, **kw):
        r = self.c.request(method, "/api" + path, headers=kw.pop("h", self.h), **kw)
        self.c.cookies.clear()
        assert r.status_code == code, (method, path, r.status_code, r.text)
        return r.json()

    def get(self, path, code=200, **kw): return self.call("GET", path, code, **kw)
    def post(self, path, code=200, /, **json): return self.call("POST", path, code, json=json)
    def patch(self, path, code=200, **json): return self.call("PATCH", path, code, json=json)

    def db(self, coro):
        return asyncio.run(coro)

    def day(self, n=0):
        return (self.server.today_ist() + timedelta(days=n)).isoformat()


@pytest.fixture()
def app():
    server = _load_server(ORIGIN)
    with TestClient(server.app) as c:
        yield App(server, c)


# ---------- dates ----------

def test_just_after_midnight_in_india_counts_as_the_new_month(app, monkeypatch):
    now = datetime(2026, 12, 31, 20, 0, tzinfo=timezone.utc)          # 1:30 am on 1 Jan in India
    monkeypatch.setattr(app.server, "now_utc", lambda: now)
    monkeypatch.setattr(app.server, "get_current_user", app.server.get_current_user)
    token = app.server.pyjwt.encode({"sub": app.uid, "exp": datetime(2100, 1, 1)}, app.server.JWT_SECRET, algorithm="HS256")
    h = {"Authorization": f"Bearer {token}"}
    e = app.call("POST", "/expenses", h=h, json={"description": "Chai", "amount": 20})
    assert e["date"].startswith("2027-01-01")
    app.db(app.server.db.expenses.insert_many([
        {"id": "a", "user_id": app.uid, "amount": 5, "category": "Food", "description": "x", "date": "2026-12-31T19:00:00+00:00"},
        {"id": "b", "user_id": app.uid, "amount": 999, "category": "Food", "description": "x", "date": "2026-12-31T10:00:00+00:00"}]))
    app.call("POST", "/budgets", h=h, json={"category": "Food", "monthly_limit": 100})
    assert app.get("/budgets", h=h)[0]["spent"] == 25


@pytest.mark.parametrize("path,body", [
    ("/expenses", {"description": "x", "amount": 1, "date": "31/12/2026"}), ("/expenses", {"description": "  ", "amount": 1}),
    ("/expenses", {"description": "x" * 201, "amount": 1}),
    ("/goals", {"title": "G", "target_amount": 10, "target_date": "soon"}),
    ("/recurring", {"name": "R", "amount": 1, "category": "Bills", "frequency": "daily", "next_due": "2001-01-01"}),
    ("/investments/sips", {"name": "S", "monthly_amount": 1, "start_date": "", "expected_return": 1})])
def test_bad_dates_and_text_are_rejected(app, path, body):
    app.post(path, 422, **body)


def test_long_history_does_not_hide_this_month(app):
    app.db(app.server.db.expenses.insert_many([
        {"id": f"o{i}", "user_id": app.uid, "amount": 1, "category": "Food", "description": "old", "date": "2025-01-01"}
        for i in range(2100)]))
    app.post("/expenses", description="New", amount=500, category="Food")
    assert app.get("/health-score")["totals"]["month_spend"] == 500


# ---------- transactions ----------

def test_edit_changes_date_and_type(app):
    e = app.post("/expenses", description="Zomato", amount=100, type="income")
    assert e["category"] == "Income"
    out = app.patch(f"/expenses/{e['id']}", type="expense", date=app.day(-2))
    assert (out["type"], out["category"], out["date"]) == ("expense", "Food", app.day(-2))


def test_users_cannot_touch_each_others_records(app):
    e = app.post("/expenses", description="Mine", amount=100)
    g = app.post("/goals", title="G", target_amount=100, target_date=app.day(90))
    rec = app.post("/recurring", name="R", amount=1, category="Bills", frequency="monthly", next_due=app.day())
    other, _ = app.register("other@x.in")
    app.call("PATCH", f"/expenses/{e['id']}", 404, h=other, json={"amount": 1})
    assert app.call("DELETE", f"/expenses/{e['id']}", h=other)["deleted"] == 0
    app.call("POST", f"/goals/{g['id']}/contribute", 404, h=other, json={"amount": 1})
    app.call("POST", f"/recurring/{rec['id']}/post", 404, h=other)
    assert app.get("/expenses", h=other) == []


# ---------- recurring ----------

def test_recurring_income_and_month_end(app):
    app.post("/recurring", name="Salary", amount=30000, category="Salary", frequency="monthly", next_due=app.day(), type="income")
    app.post("/recurring", name="Rent", amount=9000, category="Rent", frequency="monthly", next_due=app.day(3))
    assert app.get("/recurring")["monthly_committed"] == 9000          # income isn't a commitment
    assert app.post("/recurring/run-due") == {"posted": 1}
    row = app.get("/expenses")[0]
    assert (row["type"], row["date"], row["description"]) == ("income", app.day(), "Salary (recurring)")
    assert app.post("/recurring/run-due") == {"posted": 0}


def test_missed_months_keep_the_31st(app, monkeypatch):
    monkeypatch.setattr(app.server, "today_ist", lambda: datetime(2026, 4, 30).date())
    app.post("/recurring", name="Rent", amount=10, category="Rent", frequency="monthly", next_due="2026-01-31")
    assert app.post("/recurring/run-due") == {"posted": 4}
    assert sorted(r["date"] for r in app.get("/expenses")) == ["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30"]


# ---------- forecast, emergency fund, alerts ----------

def test_new_user_gets_no_invented_figures(app):
    f = app.get("/cashflow/predict")
    assert f["forecast"] == [] and f["avg_daily_spend"] == 0 and f["month_check"]["status"] == "unknown"
    assert app.get("/alerts")["alerts"] == []
    ef = app.get("/emergency-fund")
    assert ef["has_data"] is False and ef["coverage_pct"] == 0
    assert app.get("/allocate")["amount_from_data"] is False
    assert len(app.get("/health-score/breakdown")["missing"]) == 4
    s = app.get("/setup-status")
    assert (s["done"], s["total"]) == (0, 5)


def test_forecast_uses_recorded_money(app):
    app.post("/assets", name="Bank", kind="Bank", value=5000)
    app.post("/recurring", name="Rent", amount=4000, category="Rent", frequency="monthly", next_due=app.day(5))
    app.post("/recurring", name="Salary", amount=20000, category="Salary", frequency="monthly", next_due=app.day(10), type="income")
    f = app.get("/cashflow/predict")
    assert f["starting_balance"] == 5000 and f["forecast"][-1]["balance"] == 21000
    assert f["warnings"][0]["day"] == 5 and f["month_check"]["left_over"] == 16000
    assert app.get("/alerts")["alerts"][0]["id"] == "risk-balance"


def test_alerts_warn_about_a_short_month_and_bills_due_soon(app):
    app.post("/recurring", name="Allowance", amount=5000, category="Allowance", frequency="monthly", next_due=app.day(6), type="income")
    app.post("/recurring", name="PG Rent", amount=12000, category="Rent", frequency="monthly", next_due=app.day(2))
    app.post("/recurring", name="Later", amount=1, category="Bills", frequency="monthly", next_due=app.day(9))
    alerts = {a["id"]: a for a in app.get("/alerts")["alerts"]}
    assert alerts["upcoming-bills"]["message"] == "PG Rent (₹12,000)."
    assert "₹7,001" in alerts["risk-month"]["message"]


def test_rewards_learn_and_profile(app):
    assert app.get("/auth/me")["has_password"] is True
    assert app.post("/lessons/complete", lesson_id="l1", score=100) == {"earned_points": 30}
    assert app.post("/lessons/complete", lesson_id="l1", score=100) == {"already_completed": True}
    app.post("/rewards/redeem/badge-saver", 400)


def test_emergency_target_for_a_new_user_is_not_divided_by_three(app):
    app.post("/expenses", description="Rent", amount=9000, category="Rent")
    assert app.get("/emergency-fund?months=6")["recommended"] == 54000


def test_active_sip_counts_toward_the_investment_score(app):
    assert app.get("/health-score")["sub_scores"]["investment_score"] == 0
    app.post("/investments/sips", name="Index", monthly_amount=5000, start_date=app.day(), expected_return=12)
    assert app.get("/health-score")["sub_scores"]["investment_score"] == 50
    assert app.get("/investments/sips")[0]["invested_so_far"] == 5000


def test_emergency_score_matches_the_emergency_fund_page(app):
    app.post("/expenses", description="Rent", amount=10000, category="Rent")       # target: 60,000
    app.post("/goals", title="MacBook", target_amount=90000, target_date=app.day(300))
    app.post("/goals", title="Emergency Fund", target_amount=60000, target_date=app.day(300))
    goals = {g["title"]: g["id"] for g in app.get("/goals")}
    app.post(f"/goals/{goals['MacBook']}/contribute", amount=60000)
    assert app.get("/health-score")["sub_scores"]["emergency_fund"] == 0           # laptop money isn't a safety net
    app.post(f"/goals/{goals['Emergency Fund']}/contribute", amount=15000)
    assert app.get("/health-score")["sub_scores"]["emergency_fund"] == 25 == app.get("/emergency-fund")["coverage_pct"]


def test_debts_that_never_clear(app):
    d = app.post("/debts", name="Card", balance=100000, apr=42, min_payment=1000)
    s = app.get("/debts/strategy")
    assert s["payable"] is False and s["months"] is None
    assert app.post(f"/debts/{d['id']}/pay", amount=1000)["new_balance"] == 99000
    assert "don't clear" in next(i for i in app.get("/allocate?amount=5000")["items"] if i["key"] == "debt")["impact"]


# ---------- import ----------

SMS = ("Rs.500.00 debited from a/c **1234 on {d} to VPA zomato@hdfcbank (UPI Ref No 412345678901)\n"
       "Rs 75 paid to Metro on {d}\n123456 is your OTP")


def test_import_review_save_and_duplicates(app):
    d = app.day(-1)
    app.post("/expenses", description="Metro card", amount=75, date=d, category="Travel")
    text = SMS.format(d=d)
    out = app.post("/expenses/import/parse", text=text)
    assert out["skipped"] == 1 and [i["duplicate"] for i in out["items"]] == [None, "possible"]
    assert len(app.get("/expenses")) == 1                               # parsing saves nothing
    items = [{k: i[k] for k in ("type", "amount", "description", "category", "date", "import_key")} for i in out["items"]]
    assert app.post("/expenses/import", items=items) == {"saved": 2, "skipped_duplicates": 0}
    assert app.post("/expenses/import", items=items) == {"saved": 0, "skipped_duplicates": 2}
    again = app.post("/expenses/import/parse", text=text)
    assert [i["duplicate"] for i in again["items"]] == ["exact", "possible"]
    assert "1234 " not in str(app.db(app.server.db.expenses.find({}).to_list(None)))
    app.post("/expenses/import/parse", 422, text="x" * 20001)


# ---------- account ----------

def test_sign_out_everywhere_else(app):
    old = app.h
    new = {"Authorization": "Bearer " + app.post("/account/logout-others")["token"]}
    app.get("/auth/me", 401, h=old)
    app.get("/auth/me", h=new)
    fresh = app.c.post("/api/auth/login", json={"email": "t@x.in", "password": PW}).json()["token"]
    app.c.cookies.clear()
    app.get("/auth/me", h={"Authorization": f"Bearer {fresh}"})


def test_tokens_from_before_this_release_still_work(app):
    old = app.server.pyjwt.encode({"sub": app.uid, "exp": datetime(2100, 1, 1)}, app.server.JWT_SECRET, algorithm="HS256")
    app.get("/auth/me", h={"Authorization": f"Bearer {old}"})


def test_change_password(app):
    app.post("/account/password", 400, current_password="nope", new_password="NewPassw0rd")
    app.post("/account/password", 422, current_password=PW, new_password="short")
    tok = app.post("/account/password", current_password=PW, new_password="NewPassw0rd")["token"]
    app.get("/auth/me", 401)
    app.get("/auth/me", h={"Authorization": f"Bearer {tok}"})
    assert app.c.post("/api/auth/login", json={"email": "t@x.in", "password": PW}).status_code == 401
    assert app.c.post("/api/auth/login", json={"email": "t@x.in", "password": "NewPassw0rd"}).status_code == 200


def test_password_guessing_through_account_tools_is_limited(app):
    for _ in range(5):
        app.post("/account/delete", 400, confirm="DELETE", password="guess")
    app.post("/account/delete", 429, confirm="DELETE", password=PW)


def test_export_has_everything_but_secrets(app):
    app.post("/expenses", description="Chai", amount=20)
    out = app.get("/account/export")
    assert out["data"]["expenses"][0]["description"] == "Chai" and out["profile"]["email"] == "t@x.in"
    assert "password" not in str(out) and "session_token" not in str(out)


def test_every_collection_with_user_data_is_exported_and_deleted(app):
    import inspect
    import re
    used = set(re.findall(r"\bdb\.([a-z_]+)\.(?:insert|update|find)", inspect.getsource(app.server)))
    assert used - {"users", "user_sessions", "deleted_accounts"} <= set(app.server.USER_COLLECTIONS)


def test_delete_account_removes_only_that_user(app):
    other, other_id = app.register("other@x.in")
    for h in (app.h, other):
        app.call("POST", "/expenses", h=h, json={"description": "x", "amount": 1})
    app.post("/account/delete", 422, confirm="yes", password=PW)
    app.post("/account/delete", confirm="DELETE", password=PW)
    app.get("/auth/me", 401)
    db = app.server.db
    for name in app.server.USER_COLLECTIONS + ["user_sessions"]:
        assert app.db(db[name].count_documents({"user_id": app.uid})) == 0
    assert len(app.get("/expenses", h=other)) == 1


def test_shared_demo_account_is_protected(app, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "t@x.in")
    app.post("/account/delete", 403, confirm="DELETE", password=PW)
    app.post("/account/password", 403, current_password=PW, new_password="NewPassw0rd")
    app.post("/account/logout-others", 403)


def test_cross_site_requests_with_cookies_are_blocked(app):
    app.db(app.server.db.user_sessions.insert_one({"user_id": app.uid, "session_token": "gs-1",
           "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()}))
    def checkin(origin):
        app.c.cookies.set("session_token", "gs-1")
        return app.c.post("/api/checkin", headers={"Origin": origin} if origin else {}).status_code
    assert checkin("https://evil.example") == 403
    assert checkin(ORIGIN) == 200
    app.c.cookies.clear()


# ---------- races ----------

REAL = os.environ.get("NUGVIO_TEST_MONGO_URL", "")


@pytest.fixture(params=["memory", pytest.param("mongodb", marks=pytest.mark.skipif(not REAL, reason="set NUGVIO_TEST_MONGO_URL"))])
def race(request, app):
    """race(method, path, n, json): n identical requests at the same moment; returns (codes, docs)."""
    server = app.server

    def run(setup, request_, check):
        async def go():
            client = None
            if request.param == "mongodb":
                assert "127.0.0.1" in REAL or "localhost" in REAL
                client = server.AsyncIOMotorClient(REAL)
                server.db = client["nugvio_race_" + uuid.uuid4().hex[:8]]
                await server.db.users.insert_one({"id": app.uid, "email": "t@x.in", "name": "T", "nug_points": 600, "streak_days": 1})
                await server.startup()
            else:
                await server.db.users.update_one({"id": app.uid}, {"$set": {"nug_points": 600}})
            try:
                await setup(server.db)
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app), base_url="http://t", headers=app.h) as c:
                    rs = await asyncio.gather(*[c.request(*request_[:2], **(request_[2] if len(request_) > 2 else {})) for _ in range(8)])
                return [r.status_code for r in rs], await check(server.db)
            finally:
                if client:
                    await client.drop_database(server.db.name)
                    client.close()
        return asyncio.run(go())
    return run


async def nothing(db):
    return None


def test_race_redeem_cannot_overspend(app, race):
    async def points(db): return (await db.users.find_one({"id": app.uid}))["nug_points"]
    codes, left = race(nothing, ("POST", "/api/rewards/redeem/badge-saver"), points)
    assert codes == [200] * 8 and left == 100        # a badge is paid for once; the other seven find it unlocked


def test_race_goal_contributions_all_count(app, race):
    async def goal(db): await db.goals.insert_one({"id": "g", "user_id": app.uid, "title": "G", "target_amount": 9999, "saved_amount": 0})
    async def saved(db): return (await db.goals.find_one({"id": "g"}))["saved_amount"]
    codes, total = race(goal, ("POST", "/api/goals/g/contribute", {"json": {"amount": 50}}), saved)
    assert codes == [200] * 8 and total == 400


def test_race_run_due_posts_once(app, race):
    async def rec(db): await db.recurring.insert_one({"id": "r", "user_id": app.uid, "name": "Rent", "amount": 5, "category": "Rent",
                                                      "frequency": "monthly", "next_due": app.day(), "active": True})
    async def count(db): return await db.expenses.count_documents({"user_id": app.uid})
    codes, n = race(rec, ("POST", "/api/recurring/run-due"), count)
    assert codes == [200] * 8 and n == 1


def test_race_debt_payment_never_uses_a_stale_balance(app, race):
    async def debt(db): await db.debts.insert_one({"id": "d", "user_id": app.uid, "name": "Card", "balance": 1000.0, "apr": 10, "min_payment": 100})
    async def state(db): return (await db.debts.find_one({"id": "d"}))["balance"], await db.debt_payments.count_documents({})
    codes, (bal, n) = race(debt, ("POST", "/api/debts/d/pay", {"json": {"amount": 100}}), state)
    assert set(codes) <= {200, 409} and bal == 1000 - 100 * codes.count(200) and n == codes.count(200)


def test_race_checkin_pays_once(app, race):
    async def points(db): return (await db.users.find_one({"id": app.uid}))["nug_points"]
    codes, pts = race(nothing, ("POST", "/api/checkin"), points)
    assert codes.count(200) == 1 and pts == 610


def test_race_import_saves_once(app, race):
    async def count(db): return await db.expenses.count_documents({"user_id": app.uid})
    item = {"description": "X", "amount": 5, "date": app.day(), "import_key": "412345678901"}
    codes, n = race(nothing, ("POST", "/api/expenses/import", {"json": {"items": [item]}}), count)
    assert codes == [200] * 8 and n == 1
