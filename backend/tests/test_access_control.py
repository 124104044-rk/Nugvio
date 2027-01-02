"""Every private route: who may call it, and that nobody reaches another person's records. Offline."""
import re

import pytest

from test_features import app  # noqa: F401

PUBLIC_ROUTES = {"/api/", "/api/health", "/api/auth/register", "/api/auth/register/verify", "/api/auth/login", "/api/auth/logout",
                 "/api/auth/google/session", "/api/auth/google/link", "/api/auth/options", "/api/auth/code/resend",
                 "/api/auth/password/forgot", "/api/auth/password/reset"}
# A valid body for each route that changes one record, so a refusal can't be just a validation error.
BODIES = {
    "PATCH /api/expenses/{eid}": {"amount": 1}, "PATCH /api/goals/{gid}": {"title": "x"}, "PATCH /api/goals/{gid}/autopilot": {"monthly_commit": 1},
    "POST /api/goals/{gid}/contribute": {"amount": 100}, "PATCH /api/debts/{did}": {"balance": 1}, "POST /api/debts/{did}/pay": {"amount": 100},
    "PATCH /api/recurring/{rid}": {"active": False}, "POST /api/recurring/{rid}/post": {},
    "PATCH /api/investments/holdings/{hid}": {"units": 1}, "PATCH /api/investments/sips/{sid}": {"active": False}, "PATCH /api/assets/{aid}": {"value": 1}}
SECRET = "VICTIMDATA"


def routes(app):  # noqa: F811
    return sorted((m, r.path) for r in app.server.api.routes for m in r.methods if m in ("GET", "POST", "PATCH", "DELETE", "PUT"))


def test_every_private_route_needs_a_login(app):  # noqa: F811
    private = [(m, p) for m, p in routes(app) if p not in PUBLIC_ROUTES]
    assert len(private) > 55
    for m, p in private:
        r = app.c.request(m, re.sub(r"\{\w+\}", "x", p), json={})
        assert r.status_code == 401, (m, p, r.status_code)
    for token in ("junk", "null", ""):
        assert app.c.get("/api/expenses", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def fill(app):  # noqa: F811
    """One record of every kind, all carrying SECRET. Returns {url parameter: record id}."""
    n, day = SECRET, app.day(1)
    return {
        "eid": app.post("/expenses", description=n, amount=777)["id"], "gid": app.post("/goals", title=n, target_amount=900, target_date=day)["id"],
        "did": app.post("/debts", name=n, balance=5000, apr=40, min_payment=100)["id"],
        "rid": app.post("/recurring", name=n, amount=5, category="Bills", frequency="monthly", next_due=app.day())["id"],
        "hid": app.post("/investments/holdings", name=n, kind="MF", units=1, avg_price=1, current_price=2)["id"],
        "sid": app.post("/investments/sips", name=n, monthly_amount=5, start_date="2026-01-01", expected_return=5)["id"],
        "aid": app.post("/assets", name=n, kind="Bank", value=5)["id"], "category": "Food", "reward_id": "badge-starter"}


def everything(app, uid):  # noqa: F811
    async def go():
        out = {}
        for name in sorted(await app.server.db.list_collection_names()):
            rows = [r async for r in app.server.db[name].find({"$or": [{"user_id": uid}, {"id": uid}]})]
            out[name] = sorted(repr(sorted(r.items(), key=str)) for r in rows)
        return {k: v for k, v in out.items() if v}
    return app.db(go())


def test_another_user_can_neither_read_nor_change_anything(app):  # noqa: F811
    """A second person sends every request of the API with the first person's record ids."""
    ids = fill(app)
    app.post("/budgets", category="Food", monthly_limit=100)
    app.post("/coach/chat", session_id="s1", text=SECRET)
    before = everything(app, app.uid)
    assert len(before) >= 9
    h2, uid2 = app.register("o@x.in")
    skip = {"/api/account/delete", "/api/account/logout-others", "/api/account/password"}        # act on the caller only
    for m, p in routes(app):
        if p in PUBLIC_ROUTES | skip:
            continue
        path = re.sub(r"\{(\w+)\}", lambda x: ids[x.group(1)], p)
        if p.startswith("/api/coach/history"): path += "?session_id=s1"
        r = app.c.request(m, path, headers=h2, json=BODIES.get(f"{m} {p}", {"user_id": app.uid}) if m != "GET" else None)
        assert SECRET not in r.text and app.uid not in r.text, (m, p, r.text[:200])
        if f"{m} {p}" in BODIES and "autopilot" not in p:
            assert r.status_code == 404 or r.json() == {"ok": True}, (m, p, r.status_code, r.text)
    assert everything(app, app.uid) == before


def test_user_id_in_the_request_is_ignored(app):  # noqa: F811
    _, uid2 = app.register("o@x.in")
    for path, body in (("/expenses", {"description": "x", "amount": 1}), ("/assets", {"name": "A", "kind": "Cash", "value": 1})):
        assert app.post(path, **body, user_id=uid2, id="chosen")["user_id"] == app.uid
    app.patch("/me", name="N", id=uid2, nug_points=99999, email="o@x.in", email_verified_at="now", session_version=-1)
    me = app.get("/auth/me")
    assert (me["id"], me["nug_points"], me["email"]) == (app.uid, 100, "t@x.in") and "email_verified_at" not in me


def test_sip_of_another_user_cannot_be_linked_to_a_goal(app):  # noqa: F811
    sip = fill(app)["sid"]
    h2, _ = app.register("o@x.in")
    g = app.call("POST", "/goals", h=h2, json={"title": "G", "target_amount": 9, "target_date": app.day(9)})
    app.call("PATCH", f"/goals/{g['id']}/autopilot", 404, h=h2, json={"linked_sip_id": sip})


@pytest.mark.parametrize("value", [{"$ne": None}, {"$gt": ""}, ["a"], 5])
def test_database_operators_are_not_accepted_as_text(app, value):  # noqa: F811
    app.post("/auth/login", 422, email=value, password="x")
    app.post("/auth/login", 422, email="t@x.in", password=value)
    app.post("/expenses", 422, description=value, amount=1)
    app.post("/coach/chat", 422, session_id="s", text="hi", request_id=value)


def test_search_text_is_not_a_pattern(app):  # noqa: F811
    app.post("/expenses", description="Chai (2)", amount=1)
    assert len(app.get("/expenses?q=(2)")) == 1 and app.get("/expenses?q=.*") == [] and app.get("/expenses?q=((((") == []


# ---------- limits ----------

def test_oversized_requests_are_refused_before_parsing(app):  # noqa: F811
    big = b'{"text": "' + b"x" * (300 * 1024) + b'"}'
    r = app.c.post("/api/expenses/import/parse", content=big, headers={**app.h, "Origin": "http://localhost:3000"})
    assert r.status_code == 413 and "too much" in r.json()["detail"] and r.headers["x-content-type-options"] == "nosniff"

    def pieces():                                                        # no Content-Length
        for _ in range(300): yield b"x" * 1024
    assert app.c.post("/api/auth/login", content=pieces()).status_code == 413
    items = [{"description": "x" * 200, "amount": 1, "date": app.day(), "import_key": f"key-{i:08d}", "category": "Food"} for i in range(100)]
    assert app.post("/expenses/import", items=items)["saved"] == 100     # the largest real request fits


def test_record_limits(app):  # noqa: F811
    app.db(app.server.db.goals.insert_many([{"id": f"g{i}", "user_id": app.uid, "title": "G", "target_amount": 9, "saved_amount": 0, "target_date": "2099-01-01"} for i in range(50)]))
    assert "limit of 50" in app.post("/goals", 400, title="G", target_amount=9, target_date="2099-01-01")["detail"]


def test_runaway_script_is_slowed_down_without_touching_others(app):  # noqa: F811
    h2, _ = app.register("o@x.in")
    codes = [app.c.get("/api/checkin/status", headers=app.h).status_code for _ in range(305)]
    assert codes[:300] == [200] * 300 and set(codes[300:]) == {429}
    app.get("/checkin/status", h=h2)


def test_demo_visitors_do_not_slow_each_other_down(app, monkeypatch):  # noqa: F811
    monkeypatch.setenv("ADMIN_EMAIL", "t@x.in")
    other = {"Authorization": "Bearer " + app.server.pyjwt.encode({"sub": app.uid, "exp": 4102444800, "n": 2}, app.server.JWT_SECRET, algorithm="HS256")}
    assert [app.c.get("/api/checkin/status", headers=app.h).status_code for _ in range(301)][-1] == 429
    app.get("/checkin/status", h=other)


def test_api_description_is_not_public(app):  # noqa: F811
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert app.c.get(path).status_code == 404


def test_health_reports_the_database(app):  # noqa: F811
    from test_account_safety import Flaky
    assert app.get("/health") == {"status": "ok"}
    app.server.db = Flaky(app.server.db, ["users.find_one"])
    app.get("/health", 503)


def test_pages_of_transactions_do_not_overlap(app):  # noqa: F811
    app.db(app.server.db.expenses.insert_many([{"id": f"{i:03d}", "user_id": app.uid, "amount": 1, "category": "Food", "description": "x",
                                                "date": "2026-12-01"} for i in range(25)]))
    got = [e["id"] for s in (0, 10, 20) for e in app.get(f"/expenses?limit=10&skip={s}")]
    assert len(got) == 25 == len(set(got))
