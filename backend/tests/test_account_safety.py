"""Who a request belongs to, Google linking, cookies, and account deletion/export under failures.
Offline. Tests using `store` also run on a real local MongoDB when NUGVIO_TEST_MONGO_URL is set."""
import asyncio
import contextlib
import os
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from pymongo.errors import AutoReconnect

from test_auth_startup import ORIGIN
from test_features import PW, app  # noqa: F401
from test_security_limits import _google

REAL = os.environ.get("NUGVIO_TEST_MONGO_URL", "")
HttpClient = httpx.AsyncClient      # kept: the fake Google sign-in below replaces httpx.AsyncClient
LIVE_SITE, LOCAL = "https://nugvio.onrender.com", "http://localhost:8001"


class Flaky:
    """A database whose chosen operation fails, e.g. fail={"goals.delete_many"}."""
    def __init__(self, real, fail): self._real, self.fail = real, set(fail)
    def __getattr__(self, name): return getattr(self._real, name) if name.startswith("list_") else self[name]
    def __getitem__(self, name): return _FlakyCollection(self, name)


class _FlakyCollection:
    def __init__(self, db, name): self._db, self._name = db, name

    def __getattr__(self, op):
        if f"{self._name}.{op}" in self._db.fail:
            async def boom(*a, **k): raise AutoReconnect("simulated database failure")
            return boom
        return getattr(self._db._real[self._name], op)


@pytest.fixture(params=["memory", pytest.param("mongodb", marks=pytest.mark.skipif(not REAL, reason="set NUGVIO_TEST_MONGO_URL"))])
def store(request, app):  # noqa: F811
    """`async with store() as db`: an in-memory or real throwaway database with the user app.uid in it."""
    @contextlib.asynccontextmanager
    async def open_():
        server, client, before = app.server, None, app.server.db
        if request.param == "mongodb":
            assert "127.0.0.1" in REAL or "localhost" in REAL
            client = server.AsyncIOMotorClient(REAL)
            server.db = client["nugvio_acct_" + uuid.uuid4().hex[:8]]
            await server.db.users.insert_one(await before.users.find_one({"id": app.uid}))
            await server.startup()
        real = server.db
        try:
            yield real
        finally:
            for t in list(server._background): t.cancel()
            server.db = before
            if client:
                await client.drop_database(real.name)
                client.close()
    return open_


def browser(app, base=LIVE_SITE):  # noqa: F811
    return HttpClient(transport=httpx.ASGITransport(app=app.server.app), base_url=base)


def google(app, monkeypatch, email, tok="g-tok", **extra):  # noqa: F811
    _google(monkeypatch, app.server, httpx.Response(200, json={"email": email, "session_token": tok, "name": "G", **extra}))


def google_login(app):  # noqa: F811
    r = app.c.post("/api/auth/google/session", json={"session_id": "s"})
    app.c.cookies.clear()
    return r


# ---------- Google and password accounts ----------

def test_google_does_not_open_a_password_account_by_email_alone(app, monkeypatch):  # noqa: F811
    """A stranger registered the victim's email first. The victim must not land in that account."""
    google(app, monkeypatch, "T@x.in")
    r = google_login(app)
    assert r.status_code == 409 and "set-cookie" not in r.headers and app.uid not in r.text
    assert app.db(app.server.db.user_sessions.count_documents({})) == 0
    app.get("/auth/me", 401, h={"Authorization": "Bearer g-tok"})
    app.get("/auth/me", 401, h={"Authorization": f"Bearer {r.json()['link_token']}"})     # proof isn't a login
    u = app.db(app.server.db.users.find_one({"id": app.uid}))
    assert "google_linked_at" not in u and u["password_hash"]                              # nothing was changed


def test_owner_links_google_with_the_password_once(app, monkeypatch):  # noqa: F811
    google(app, monkeypatch, "t@x.in")
    token = google_login(app).json()["link_token"]
    app.post("/auth/google/link", 401, link_token=token, password="wrong-password")
    assert google_login(app).status_code == 409
    d = app.post("/auth/google/link", link_token=token, password=PW)
    assert d["id"] == app.uid
    app.get("/auth/me", h={"Authorization": f"Bearer {d['token']}"})
    assert google_login(app).json()["id"] == app.uid                                       # from now on it just works
    app.post("/auth/login", email="t@x.in", password=PW)                                   # and so does the password


def test_link_proof_expires_and_cannot_be_moved_or_guessed_with(app, monkeypatch):  # noqa: F811
    google(app, monkeypatch, "t@x.in")
    token = google_login(app).json()["link_token"]
    for bad in ("junk", app.h["Authorization"][7:]):                                       # a login token isn't a proof
        app.post("/auth/google/link", 400, link_token=bad, password=PW)
    for _ in range(5):
        app.post("/auth/google/link", 401, link_token=token, password="wrong-password")
    app.post("/auth/google/link", 429, link_token=token, password=PW)
    monkeypatch.setattr(app.server, "LINK_MINUTES", -1)
    app.post("/auth/google/link", 400, link_token=google_login(app).json()["link_token"], password=PW)


def test_existing_google_accounts_keep_working(app, monkeypatch):  # noqa: F811
    app.db(app.server.db.users.insert_one({"id": "old-g", "email": "g@x.in", "name": "G", "auth_provider": "google"}))
    google(app, monkeypatch, "g@x.in")
    r = google_login(app)
    assert r.status_code == 200 and r.json()["id"] == "old-g"
    app.post("/auth/register", 400, name="X", email="g@x.in", password=PW)                 # a password can't be added by a stranger


def test_unverified_google_email_is_refused(app, monkeypatch):  # noqa: F811
    google(app, monkeypatch, "new@x.in", email_verified=False)
    assert google_login(app).status_code == 401


def test_google_and_password_signup_at_the_same_moment(app, monkeypatch, store):  # noqa: F811
    """Whoever is saved first, the other never gets into the same account."""
    google(app, monkeypatch, "race@x.in")

    async def go():
        async with store() as db:
            await db.users.create_index("email", unique=True)
            async with browser(app) as c:
                a, b = await asyncio.gather(
                    c.post("/api/auth/register", json={"name": "A", "email": "race@x.in", "password": PW}),
                    c.post("/api/auth/google/session", json={"session_id": "s"}))
            assert sorted([a.status_code, b.status_code]) in ([200, 400], [200, 409])
            assert await db.users.count_documents({"email": "race@x.in"}) == 1
    asyncio.run(go())


# ---------- cookies and mixed credentials ----------

def cookie_flags(r):
    return {h.split("=")[0]: h.lower() for h in r.headers.get_list("set-cookie")}


def test_cookie_flags_on_the_live_site_and_on_localhost(app, monkeypatch):  # noqa: F811
    google(app, monkeypatch, "g@x.in")

    async def go(base):
        async with browser(app, base) as c:
            return (cookie_flags(await c.post("/api/auth/login", json={"email": "t@x.in", "password": PW})),
                    cookie_flags(await c.post("/api/auth/google/session", json={"session_id": "s"})))
    pw, g = asyncio.run(go(LIVE_SITE))
    for c in (pw["access_token"], g["session_token"]):
        assert "; secure" in c and "httponly" in c
    assert "samesite=lax" in pw["access_token"] and "samesite=none" in g["session_token"]
    pw, g = asyncio.run(go(LOCAL))
    for c in (pw["access_token"], g["session_token"]):
        assert "secure" not in c and "httponly" in c and "samesite=lax" in c


@pytest.mark.parametrize("base", [LIVE_SITE, LOCAL])
def test_switching_accounts_in_one_browser(app, monkeypatch, base):  # noqa: F811
    google(app, monkeypatch, "g@x.in")

    async def go():
        async with browser(app, base) as c:
            async def who():
                r = await c.get("/api/auth/me")
                return r.json().get("email")
            await c.post("/api/auth/google/session", json={"session_id": "s"})
            assert await who() == "g@x.in"
            await c.post("/api/auth/login", json={"email": "t@x.in", "password": PW})
            assert await who() == "t@x.in"                       # was still the Google account
            assert await app.server.db.user_sessions.count_documents({}) == 0
            await c.post("/api/auth/google/session", json={"session_id": "s"})
            assert await who() == "g@x.in" and "access_token" not in c.cookies
            await c.post("/api/auth/logout")
            assert (await c.get("/api/auth/me")).status_code == 401 and not c.cookies
    asyncio.run(go())


def test_conflicting_credentials_never_mix_accounts(app):  # noqa: F811
    other, _ = app.register("b@x.in")
    a, b = app.h["Authorization"][7:], other["Authorization"][7:]
    app.db(app.server.db.user_sessions.insert_one({"user_id": app.uid, "session_token": "gs-a",
           "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()}))

    def who(header=None, **cookies):
        app.c.cookies.clear()
        for k, v in cookies.items(): app.c.cookies.set(k, v)
        r = app.c.get("/api/auth/me", headers={"Authorization": header} if header else {})
        app.c.cookies.clear()
        return r.json().get("email") or r.status_code
    assert who(f"Bearer {b}", access_token=a) == "b@x.in"
    assert who(f"Bearer {b}", session_token="gs-a") == "b@x.in"               # was account A
    assert who("Bearer junk", access_token=a) == 401                          # a bad header never falls back to a cookie
    assert who("Bearer junk", session_token="gs-a") == 401
    assert who("Basic abc", access_token=a) == 401 and who("Bearer", access_token=a) == 401
    assert who(session_token="gs-a", access_token=b) == 401                   # two people: refuse
    assert who(session_token="gs-a", access_token=a) == "t@x.in"              # the same person twice
    assert who(session_token="stale", access_token=b) == "b@x.in"
    assert who(session_token="gs-a", access_token="stale") == "t@x.in"


def test_any_authorization_header_is_not_a_way_around_the_cross_site_check(app):  # noqa: F811
    app.c.cookies.set("access_token", app.h["Authorization"][7:])
    r = app.c.post("/api/checkin", headers={"Origin": "https://evil.example", "Authorization": "Basic x"})
    assert r.status_code == 401
    r = app.c.post("/api/checkin", headers={"Origin": "null"})
    assert r.status_code == 403
    assert app.c.post("/api/checkin", headers={"Origin": ORIGIN}).status_code == 200


# ---------- deletion and export ----------

async def left_over(db, uid):
    return {n: c for n in await db.list_collection_names() if n != "deleted_accounts"
            if (c := await db[n].count_documents({"$or": [{"user_id": uid}, {"id": uid}]}))}


def delete(c, h): return c.post("/api/account/delete", json={"confirm": "DELETE", "password": PW}, headers=h)


def test_old_collections_are_exported_and_deleted_for_this_user_only(app, store):  # noqa: F811
    async def go():
        async with store() as db:
            await db.checkins.insert_many([
                {"user_id": app.uid, "at": datetime(2026, 7, 1), "note": "mine"}, {"user_id": "someone-else", "note": "theirs"}])
            async with browser(app) as c:
                out = (await c.get("/api/account/export", headers=app.h)).json()
                assert [x["note"] for x in out["data"]["checkins"]] == ["mine"] and "theirs" not in str(out)
                assert "deleted_accounts" not in out["data"] and "user_sessions" not in out["data"]
                assert (await delete(c, app.h)).json() == {"ok": True, "complete": True}
            assert await left_over(db, app.uid) == {}
            assert await db.checkins.count_documents({"user_id": "someone-else"}) == 1
            log = await db.deleted_accounts.find_one({"_id": app.uid})
            assert log["finished_at"] and set(log) == {"_id", "requested_at", "finished_at"}      # no email or name kept
    asyncio.run(go())


def test_request_in_flight_during_deletion_leaves_nothing_behind(app, store, monkeypatch):  # noqa: F811
    async def go():
        async with store() as db:
            started, go_on = asyncio.Event(), asyncio.Event()

            async def slow(desc):
                started.set()
                await go_on.wait()
                return "Other"
            monkeypatch.setattr(app.server, "ai_categorize", slow)
            async with browser(app) as c:
                late = asyncio.create_task(c.post("/api/expenses", json={"description": "late", "amount": 5}, headers=app.h))
                await started.wait()
                assert (await delete(c, app.h)).status_code == 200
                go_on.set()
                await late
                assert await left_over(db, app.uid) == {}
                assert (await c.get("/api/expenses", headers=app.h)).status_code == 401
    asyncio.run(go())


def test_many_writes_racing_with_deletion(app, store):  # noqa: F811
    async def go():
        async with store() as db:
            async with browser(app) as c:
                calls = [c.post("/api/expenses", json={"description": f"x{i}", "amount": 5}, headers=app.h) for i in range(15)]
                calls += [c.post("/api/goals", json={"title": "G", "target_amount": 9, "target_date": app.day(9)}, headers=app.h) for _ in range(5)]
                calls += [c.get("/api/health-score", headers=app.h), c.post("/api/checkin", headers=app.h), delete(c, app.h), delete(c, app.h)]
                codes = [r.status_code for r in await asyncio.gather(*calls)]
            assert set(codes) <= {200, 401, 404} and await left_over(db, app.uid) == {}
    asyncio.run(go())


@pytest.mark.parametrize("broken", ["goals.delete_many", "users.delete_one", "deleted_accounts.update_one"])
def test_interrupted_deletion_closes_the_account_and_finishes_later(app, store, broken):  # noqa: F811
    async def go():
        async with store() as db:
            await db.goals.insert_one({"id": "g", "user_id": app.uid})
            await db.goals.insert_one({"id": "g2", "user_id": "someone-else"})
            app.server.db = Flaky(db, [broken])
            async with browser(app) as c:
                assert (await delete(c, app.h)).json() == {"ok": True, "complete": False}
                assert (await c.get("/api/goals", headers=app.h)).status_code == 401       # closed straight away
                app.server.db = db                                                         # the database is back
                await app.server._sweep_deletions()                                        # as at the next start
                assert await left_over(db, app.uid) == {}
                assert await db.goals.count_documents({"user_id": "someone-else"}) == 1
                assert (await c.post("/api/auth/register", json={"name": "N", "email": "t@x.in", "password": PW})).status_code == 200
    asyncio.run(go())


def test_half_deleted_email_can_be_used_again_without_the_old_data(app):  # noqa: F811
    app.post("/expenses", description="old", amount=5)
    app.db(app.server.db.users.update_one({"id": app.uid}, {"$set": {"deleting": "2027-01-01"}}))
    app.post("/auth/login", 401, email="t@x.in", password=PW)
    h, uid = app.register("t@x.in")
    assert uid != app.uid and app.get("/expenses", h=h) == []
    assert app.db(app.server.db.expenses.count_documents({})) == 0


def test_failed_first_step_changes_nothing(app):  # noqa: F811
    app.post("/expenses", description="keep", amount=5)
    real = app.server.db
    app.server.db = Flaky(real, ["users.update_one"])
    with pytest.raises(AutoReconnect):
        app.post("/account/delete", confirm="DELETE", password=PW)
    app.server.db = real
    assert len(app.get("/expenses")) == 1


def test_one_users_data_never_appears_in_anothers_export(app):  # noqa: F811
    other, _ = app.register("b@x.in")
    for h, word in ((app.h, "ALPHA"), (other, "BRAVO")):
        app.call("POST", "/expenses", h=h, json={"description": word, "amount": 1})
        app.call("POST", "/goals", h=h, json={"title": word, "target_amount": 10, "target_date": app.day(9)})
        app.call("POST", "/debts", h=h, json={"name": word, "balance": 10, "apr": 1, "min_payment": 1})
    mine, theirs = str(app.get("/account/export")), str(app.get("/account/export", h=other))
    assert "ALPHA" in mine and "BRAVO" not in mine and "BRAVO" in theirs and "ALPHA" not in theirs
