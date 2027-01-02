"""The same action sent twice must change the money once: lost answers, double taps, races, database
failures and restarts. Offline; `store` tests also run on a real local MongoDB."""
import asyncio
import uuid

import pytest
from pymongo.errors import AutoReconnect

from test_account_safety import Flaky, browser, store  # noqa: F401
from test_features import app  # noqa: F401

DAY = "2099-01-01"
CREATES = {
    "/expenses": {"description": "Chai", "amount": 20}, "/goals": {"title": "G", "target_amount": 900, "target_date": DAY},
    "/debts": {"name": "Card", "balance": 5000, "apr": 30, "min_payment": 200},
    "/recurring": {"name": "Rent", "amount": 9000, "category": "Rent", "frequency": "monthly", "next_due": DAY},
    "/investments/holdings": {"name": "Fund", "kind": "MF", "units": 2, "avg_price": 10, "current_price": 11},
    "/investments/sips": {"name": "SIP", "monthly_amount": 500, "start_date": "2026-01-01", "expected_return": 10},
    "/assets": {"name": "Bank", "kind": "Bank", "value": 100}}
COLLECTION = {"/investments/holdings": "holdings", "/investments/sips": "sips"}
MONEY = {"/goals/g/contribute": {"amount": 500}, "/debts/d/pay": {"amount": 500}, "/rewards/redeem/badge-starter": {}}


def new_key(): return uuid.uuid4().hex


def send(app, path, body, key, code=200, h=None):  # noqa: F811
    return app.call("POST", path, code, json=body, h={**(h or app.h), **({"Idempotency-Key": key} if key else {})})


async def prepare(db, uid, points=1000):
    await db.users.update_one({"id": uid}, {"$set": {"nug_points": points}})
    await db.goals.insert_one({"id": "g", "user_id": uid, "title": "G", "target_amount": 9999, "saved_amount": 0})
    await db.debts.insert_one({"id": "d", "user_id": uid, "name": "D", "balance": 5000, "apr": 10, "min_payment": 100})


async def state(db, uid):
    """Everything the three money actions can change."""
    u = await db.users.find_one({"id": uid})
    return {"points": u["nug_points"], "saved": (await db.goals.find_one({"id": "g"}))["saved_amount"],
            "balance": (await db.debts.find_one({"id": "d"}))["balance"],
            "contributions": await db.contributions.count_documents({"user_id": uid}),
            "payments": await db.debt_payments.count_documents({"user_id": uid}),
            "history": sum([e["points"] async for e in db.nug_events.find({"user_id": uid})])}


NONE = {"points": 1000, "saved": 0, "balance": 5000, "contributions": 0, "payments": 0, "history": 0}
ONCE = {"/goals/g/contribute": {**NONE, "points": 1005, "saved": 500, "contributions": 1, "history": 5},
        "/debts/d/pay": {**NONE, "points": 1005, "balance": 4500, "payments": 1, "history": 5},
        "/rewards/redeem/badge-starter": {**NONE, "points": 700, "history": -300}}


@pytest.mark.parametrize("path", CREATES)
def test_second_try_returns_the_first_record(app, path):  # noqa: F811
    key, body = new_key(), CREATES[path]
    first, second = send(app, path, body, key), send(app, path, body, key)
    assert first == second and first["id"] and not {"request_id", "request_hash", "_id"} & set(first)
    other = {**body, "name": "Other"} if path == "/assets" else body      # the same account twice is refused
    send(app, path, other, new_key())                                    # a new action is a new record
    send(app, path, {**other, "name": "Third"} if path == "/assets" else body, None)                                         # an older website sends no key
    assert app.db(app.server.db[COLLECTION.get(path, path[1:])].count_documents({"user_id": app.uid})) == 3


@pytest.mark.parametrize("path", MONEY)
def test_money_action_repeated_after_a_lost_answer(app, path):  # noqa: F811
    app.db(prepare(app.server.db, app.uid))
    key = new_key()
    a, b = send(app, path, MONEY[path], key), send(app, path, MONEY[path], key)
    assert app.db(state(app.server.db, app.uid)) == ONCE[path]
    same = {k for k in a if a[k] == b.get(k)}
    assert {"earned_points", "reward"} & same and (b.get("replayed") or b.get("already"))


def test_replay_shows_the_balance_as_it_is_now(app):  # noqa: F811
    app.db(prepare(app.server.db, app.uid))
    key = new_key()
    send(app, "/debts/d/pay", {"amount": 500}, key)
    send(app, "/debts/d/pay", {"amount": 1000}, new_key())
    r = send(app, "/debts/d/pay", {"amount": 500}, key)
    assert r["paid"] == 500 and r["new_balance"] == 3500 and r["replayed"]


def test_last_payment_can_be_retried_when_the_debt_is_already_cleared(app):  # noqa: F811
    app.db(prepare(app.server.db, app.uid))
    key = new_key()
    first = send(app, "/debts/d/pay", {"amount": 9000}, key)             # more than is owed
    again = send(app, "/debts/d/pay", {"amount": 9000}, key)
    assert (first["paid"], again["paid"], again["paid_off"]) == (5000, 5000, True)
    send(app, "/debts/d/pay", {"amount": 1}, new_key(), 400)


@pytest.mark.parametrize("path,other", [("/expenses", {"description": "Chai", "amount": 21}), ("/goals/g/contribute", {"amount": 501}),
                                        ("/debts/d/pay", {"amount": 501})])
def test_a_key_cannot_be_reused_for_something_else(app, path, other):  # noqa: F811
    app.db(prepare(app.server.db, app.uid))
    key = new_key()
    send(app, path, {**CREATES, **MONEY}[path], key)
    send(app, path, other, key, 409)


def test_keys_belong_to_one_user_and_one_action(app):  # noqa: F811
    app.db(prepare(app.server.db, app.uid))
    h2, uid2 = app.register("o@x.in")
    key = new_key()
    mine = send(app, "/expenses", CREATES["/expenses"], key)
    theirs = send(app, "/expenses", CREATES["/expenses"], key, h=h2)
    assert mine["id"] != theirs["id"] and theirs["user_id"] == uid2
    send(app, "/goals/g/contribute", {"amount": 500}, key)               # same key, other actions: all happen
    send(app, "/debts/d/pay", {"amount": 500}, key)
    got = app.db(state(app.server.db, app.uid))
    assert (got["saved"], got["balance"], got["points"]) == (500, 4500, 1010)
    send(app, "/goals/g/contribute", {"amount": 500}, key, 404, h=h2)    # and never someone else's goal


@pytest.mark.parametrize("bad", ["short", "x" * 65, "has space in it", "a$b{}ccccc"])
def test_strange_keys_are_refused(app, bad):  # noqa: F811
    send(app, "/expenses", CREATES["/expenses"], bad, 422)


@pytest.mark.parametrize("path", [*CREATES, *MONEY])
def test_ten_at_the_same_moment_count_once(app, store, path):  # noqa: F811
    async def go():
        async with store() as db:
            await prepare(db, app.uid)
            h = {**app.h, "Idempotency-Key": new_key()}
            async with browser(app) as c:
                rs = await asyncio.gather(*[c.post("/api" + path, json={**CREATES, **MONEY}[path], headers=h) for _ in range(10)])
            assert [r.status_code for r in rs] == [200] * 10
            if path in MONEY:
                assert await state(db, app.uid) == ONCE[path]
            else:
                assert len({r.json()["id"] for r in rs}) == 1
                assert await db[COLLECTION.get(path, path[1:])].count_documents({"user_id": app.uid, "request_id": {"$exists": True}}) == 1
    asyncio.run(go())


@pytest.mark.parametrize("path,broken", [
    ("/goals/g/contribute", "goals.find_one_and_update"), ("/goals/g/contribute", "contributions.update_one"),
    ("/goals/g/contribute", "nug_events.update_one"), ("/goals/g/contribute", "users.update_one"),
    ("/debts/d/pay", "debts.update_one"), ("/debts/d/pay", "debt_payments.update_one"), ("/debts/d/pay", "nug_events.update_one"),
    ("/rewards/redeem/badge-starter", "users.update_one"), ("/rewards/redeem/badge-starter", "nug_events.update_one")])
def test_database_failure_then_retry_counts_once(app, store, path, broken):  # noqa: F811
    """Whatever step fails, trying again ends in exactly the state of one successful try."""
    async def go():
        async with store() as db:
            await prepare(db, app.uid)
            h = {**app.h, "Idempotency-Key": new_key()}
            app.server.db = Flaky(db, [broken])
            async with browser(app) as c:
                try:
                    await c.post("/api" + path, json=MONEY[path], headers=h)
                except AutoReconnect:
                    pass
                app.server.db = db
                assert (await c.post("/api" + path, json=MONEY[path], headers=h)).status_code == 200
                await app.server._recover_ops()                          # what a restart does
            assert await state(db, app.uid) == ONCE[path]
    asyncio.run(go())


@pytest.mark.parametrize("path", CREATES)
def test_create_fails_then_works(app, store, path):  # noqa: F811
    name = COLLECTION.get(path, path[1:])

    async def go():
        async with store() as db:
            h = {**app.h, "Idempotency-Key": new_key()}
            app.server.db = Flaky(db, [f"{name}.update_one"])
            async with browser(app) as c:
                with pytest.raises(AutoReconnect):
                    await c.post("/api" + path, json=CREATES[path], headers=h)
                app.server.db = db
                for _ in range(2):
                    assert (await c.post("/api" + path, json=CREATES[path], headers=h)).status_code == 200
            assert await db[name].count_documents({"user_id": app.uid}) == 1
    asyncio.run(go())


def test_server_stops_after_the_money_is_saved_then_the_app_retries(app, monkeypatch):  # noqa: F811
    """The retry itself finishes what the stopped server left undone."""
    app.db(prepare(app.server.db, app.uid))
    key = new_key()

    async def stop(*a): return None
    with monkeypatch.context() as m:
        m.setattr(app.server, "_finish_op", stop)
        send(app, "/goals/g/contribute", {"amount": 500}, key)
    assert app.db(state(app.server.db, app.uid))["points"] == 1000
    assert send(app, "/goals/g/contribute", {"amount": 500}, key)["replayed"]
    assert app.db(state(app.server.db, app.uid)) == ONCE["/goals/g/contribute"]


def test_a_very_old_key_still_counts(app):  # noqa: F811
    """The goal remembers its newest 100 ids; older ones are found in the contribution list."""
    app.db(prepare(app.server.db, app.uid))
    key = new_key()
    send(app, "/goals/g/contribute", {"amount": 500}, key)
    app.db(app.server.db.goals.update_one({"id": "g"}, {"$set": {"applied": []}}))
    send(app, "/goals/g/contribute", {"amount": 500}, key)
    assert app.db(state(app.server.db, app.uid)) == ONCE["/goals/g/contribute"]


def test_different_badges_at_once_cannot_overspend(app, store):  # noqa: F811
    async def go():
        async with store() as db:
            await prepare(db, app.uid, points=800)                       # enough for 300 + 500, or for 800
            async with browser(app) as c:
                rs = await asyncio.gather(*[c.post(f"/api/rewards/redeem/{b}", headers=app.h)
                                            for b in ("badge-starter", "badge-saver", "badge-planner") * 3])
            u = await db.users.find_one({"id": app.uid})
            cost = {"badge-starter": 300, "badge-saver": 500, "badge-planner": 800}
            assert u["nug_points"] == 800 - sum(cost[b] for b in u["badges"]) >= 0
            assert {r.status_code for r in rs} <= {200, 400} and len(set(u["badges"])) == len(u["badges"])
    asyncio.run(go())


def test_lesson_finished_twice_at_once_is_rewarded_once(app, store):  # noqa: F811
    async def go():
        async with store() as db:
            await prepare(db, app.uid)
            async with browser(app) as c:
                await asyncio.gather(*[c.post("/api/lessons/complete", json={"lesson_id": "l1", "score": 100}, headers=app.h) for _ in range(10)])
            assert await db.lesson_progress.count_documents({"user_id": app.uid}) == 1
            assert (await state(db, app.uid))["points"] == 1030
    asyncio.run(go())
