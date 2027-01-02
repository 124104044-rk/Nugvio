"""Recurring posting and other multi-step money writes when the database fails halfway, plus the
forecast scenarios through the API. Offline; `store` tests also run on a real local MongoDB."""
import asyncio

import pytest
from pymongo.errors import AutoReconnect

from test_account_safety import Flaky, browser, store  # noqa: F401
from test_features import app  # noqa: F401


def item(app, **k):  # noqa: F811
    return app.post("/recurring", **{"name": "Rent", "amount": 9000, "category": "Rent", "frequency": "monthly", "next_due": app.day(), **k})


@pytest.mark.parametrize("broken,saved", [("expenses.update_one", 0), ("recurring.update_one", 1)])
@pytest.mark.parametrize("path", ["/recurring/{id}/post", "/recurring/run-due"])
def test_failure_halfway_then_retry_posts_exactly_once(app, store, broken, saved, path):  # noqa: F811
    r = item(app)

    async def go():
        async with store() as db:
            if not await db.recurring.find_one({"id": r["id"]}):
                await db.recurring.insert_one({**r, "user_id": app.uid})
            path_ = "/api" + path.format(id=r["id"])
            app.server.db = Flaky(db, [broken])
            async with browser(app) as c:
                with pytest.raises(AutoReconnect):
                    await c.post(path_, headers=app.h)
                assert await db.expenses.count_documents({"user_id": app.uid}) == saved
                assert (await db.recurring.find_one({"id": r["id"]}))["next_due"] == r["next_due"]   # never moved early
                app.server.db = db
                assert (await c.post(path_, headers=app.h)).status_code == 200
            assert await db.expenses.count_documents({"user_id": app.uid}) == 1
            assert (await db.recurring.find_one({"id": r["id"]}))["next_due"] > r["next_due"]
    asyncio.run(go())


def test_run_due_continues_after_stopping_between_missed_cycles(app):  # noqa: F811
    r = item(app, frequency="weekly", next_due=app.day(-21))
    real, calls = app.server._post_cycle, []

    async def stops_third_time(*a):
        calls.append(1)
        if len(calls) == 3: raise AutoReconnect("simulated")
        return await real(*a)
    app.server._post_cycle = stops_third_time
    with pytest.raises(AutoReconnect):
        app.post("/recurring/run-due")
    app.server._post_cycle = real
    assert app.post("/recurring/run-due") == {"posted": 2}
    rows = app.get("/expenses")
    assert sorted(e["date"] for e in rows) == [app.day(-21), app.day(-14), app.day(-7), app.day()]
    assert app.get("/recurring")["items"][0]["next_due"] == app.day(7) and r["id"]


def test_second_tap_or_lost_reply_does_not_post_the_next_month(app):  # noqa: F811
    r = item(app)
    a = app.post(f"/recurring/{r['id']}/post", due=r["next_due"])
    b = app.post(f"/recurring/{r['id']}/post", due=r["next_due"])
    assert (a["already_posted"], b["already_posted"]) == (False, True)
    assert a["expense"]["id"] == b["expense"]["id"] and a["next_due"] == b["next_due"] and len(app.get("/expenses")) == 1
    app.post(f"/recurring/{r['id']}/post", 409, due=app.day(-400))
    assert app.post(f"/recurring/{r['id']}/post", due=a["next_due"])["already_posted"] is False    # next month, on purpose


def test_eight_taps_at_once_post_one_cycle(app, store):  # noqa: F811
    r = item(app)

    async def go():
        async with store() as db:
            if not await db.recurring.find_one({"id": r["id"]}):
                await db.recurring.insert_one({**r, "user_id": app.uid})
            async with browser(app) as c:
                rs = await asyncio.gather(*[c.post(f"/api/recurring/{r['id']}/post", json={"due": r["next_due"]}, headers=app.h) for _ in range(8)])
            assert [x.status_code for x in rs] == [200] * 8 and len({x.json()["expense"]["id"] for x in rs}) == 1
            assert await db.expenses.count_documents({"user_id": app.uid}) == 1
    asyncio.run(go())


# ---------- goals, debts, rewards, lessons, check-in ----------

def totals(app):  # noqa: F811
    db = app.server.db
    async def go():
        u = await db.users.find_one({"id": app.uid})
        return (u["nug_points"], sum([e["points"] async for e in db.nug_events.find({"user_id": app.uid})]),
                await db.contributions.count_documents({}), await db.debt_payments.count_documents({}))
    return app.db(go())


ACTIONS = {
    "goal": ("/goals/g/contribute", {"amount": 500}, (1005, 5, 1, 0)),
    "debt": ("/debts/d/pay", {"amount": 500}, (1005, 5, 0, 1)),
    "redeem": ("/rewards/redeem/badge-starter", {}, (700, -300, 0, 0)),
    "lesson": ("/lessons/complete", {"lesson_id": "l1", "score": 100}, (1030, 30, 0, 0)),
    "checkin": ("/checkin", {}, (1010, 10, 0, 0)),
}


@pytest.mark.parametrize("broken", ["nug_events.update_one", "contributions.update_one", "debt_payments.update_one", "STOP"])
@pytest.mark.parametrize("action", ACTIONS)
def test_follow_up_steps_survive_a_failure_and_count_once(app, monkeypatch, action, broken):  # noqa: F811
    db, (path, body, want) = app.server.db, ACTIONS[action]
    app.db(db.users.update_one({"id": app.uid}, {"$set": {"nug_points": 1000}}))
    app.db(db.goals.insert_one({"id": "g", "user_id": app.uid, "title": "G", "target_amount": 9999, "saved_amount": 0}))
    app.db(db.debts.insert_one({"id": "d", "user_id": app.uid, "name": "D", "balance": 5000, "apr": 10, "min_payment": 100}))
    if broken == "STOP":                                 # the server stops right after the first save
        async def stop(*a): return None
        monkeypatch.setattr(app.server, "_finish_op", stop)
    else:
        app.server.db = Flaky(db, [broken])
    app.post(path, **body)                               # the user is told it worked, because it did
    monkeypatch.undo()
    app.server.db = db
    app.db(app.server._recover_ops())                    # as at startup
    app.db(app.server._recover_ops())                    # repeating it changes nothing
    assert totals(app) == want
    for path_ in ("/goals", "/debts", "/lessons", "/auth/me", "/rewards", "/goals-autopilot", "/account/export"):
        assert "done_ops" not in str(app.get(path_)) and "'ops'" not in str(app.get(path_))
    assert app.get("/rewards")["points"] == want[0]


def test_leftover_step_is_finished_when_the_page_is_opened(app, monkeypatch):  # noqa: F811
    g = app.post("/goals", title="G", target_amount=900, target_date=app.day(9))
    async def stop(*a): return None
    monkeypatch.setattr(app.server, "_finish_op", stop)
    app.post(f"/goals/{g['id']}/contribute", amount=500)
    monkeypatch.undo()
    assert app.get("/rewards")["points"] == 105 and app.get("/rewards")["history"][0]["points"] == 5


# ---------- forecast through the API ----------

def test_two_loans_and_one_recurring_emi(app):  # noqa: F811
    a, b = (app.post("/debts", name=n, balance=50_000, apr=10, min_payment=m) for n, m in (("Loan A", 2000), ("Loan B", 3000)))
    r = item(app, name="Loan A", amount=2000, category="EMI", next_due=app.day(3))
    assert app.get("/cashflow/predict")["month_check"]["total_outgo"] == 5000
    app.patch(f"/recurring/{r['id']}", debt_id=b["id"])              # says it pays Loan B instead
    assert app.get("/cashflow/predict")["month_check"]["total_outgo"] == 2000 + 1000 + 2000
    app.patch(f"/recurring/{r['id']}", debt_id="")
    assert app.get("/cashflow/predict")["month_check"]["total_outgo"] == 5000
    other, _ = app.register("b@x.in")
    theirs = app.call("POST", "/debts", h=other, json={"name": "X", "balance": 1, "apr": 1, "min_payment": 1})
    app.patch(f"/recurring/{r['id']}", 404, debt_id=theirs["id"])    # someone else's debt
    assert a["id"]


def test_overdue_income_is_not_money_in_the_bank(app, monkeypatch):  # noqa: F811
    from datetime import date
    monkeypatch.setattr(app.server, "today_ist", lambda: date(2027, 1, 1))
    app.post("/assets", name="Bank", kind="Bank", value=0)
    item(app, name="Stipend", amount=5000, category="Salary", type="income", next_due="2026-11-10")
    d = app.get("/cashflow/predict")
    assert d["forecast"][0]["balance"] == 0 and d["forecast"][-1]["balance"] == 5000
    m = d["month_check"]
    assert (m["overdue_income"], m["expected_income"], m["confirmed_income"]) == (10_000, 5000, 0)
    app.post("/expenses", description="Gift", amount=700, type="income", date="2026-12-31")
    assert app.get("/cashflow/predict")["month_check"]["confirmed_income"] == 700


def test_coach_is_told_about_overdue_income_and_shared_emis(app):  # noqa: F811
    app.post("/debts", name="Loan A", balance=50_000, apr=10, min_payment=2000)
    item(app, name="Loan A EMI", amount=2000, category="EMI", next_due=app.day(3))
    item(app, name="Stipend", amount=5000, category="Salary", type="income", next_due=app.day(-40))
    user = app.db(app.server.db.users.find_one({"id": app.uid}))
    text = str(app.db(app.server._coach_snapshot(user)))
    assert "NOT confirmed as received" in text and "don't add them again: Loan A EMI" in text
