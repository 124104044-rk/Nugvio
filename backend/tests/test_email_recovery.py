"""Email codes: sign-up, forgotten password, older accounts, limits, and what attackers could try.
Email is always fake here. Tests using `store` also run on a real local MongoDB (NUGVIO_TEST_MONGO_URL)."""
import asyncio
import json
import logging
import re
import time
from datetime import timedelta

import httpx
import pytest

import emailer
from email_codes import MAX_TRIES, CodeError
from test_account_safety import Flaky, browser, google, google_login, store  # noqa: F401
from test_features import PW, app  # noqa: F401

NEW = "N3w-password!"


class Outbox(list):
    """Stands in for the email provider."""
    daily_limit, fail = 1000, False
    def __bool__(self): return True        # an empty mailbox is still a mailbox

    async def send(self, to, subject, text, key):
        if self.fail:
            raise emailer.EmailError("provider answered 500", True)
        self.append((to, subject, text))


def code_in(text):
    return re.search(r"\d{4} \d{4}", text).group()


@pytest.fixture()
def box(app, monkeypatch):  # noqa: F811
    """Email switched on. box.later(s) moves the clock; box.wait() lets background sending finish."""
    server, out, real = app.server, Outbox(), app.server.now_utc
    monkeypatch.setattr(server, "mailer", out)
    clock = {"s": 0}
    monkeypatch.setattr(server, "now_utc", lambda: real() + timedelta(seconds=clock["s"]))
    out.later = lambda s: clock.update(s=clock["s"] + s)
    out.start_of_hour = lambda: out.later(-(server.now_utc().timestamp() % 3600))      # limits count per clock hour

    def wait():
        end = time.time() + 5
        while server._background and time.time() < end:
            time.sleep(0.005)
        return out
    out.wait = wait
    out.code = lambda: code_in(wait()[-1][2])
    confirm(app)        # the usual case; the "older accounts" tests undo it
    return out


def confirm(app, email="t@x.in", yes=True):  # noqa: F811
    app.db(app.server.db.users.update_one({"email": email}, {"$set" if yes else "$unset": {"email_verified_at": "2026-01-01"}}))


def signup(app, email, pw=PW, name="N"):  # noqa: F811
    return app.post("/auth/register", 202, name=name, email=email, password=pw)["ticket"]


def forgot(app, email="t@x.in"):  # noqa: F811
    return app.post("/auth/password/forgot", email=email)["ticket"]


def user(app, email="t@x.in"):  # noqa: F811
    return app.db(app.server.db.users.find_one({"email": email}))


def wrong(code):
    return f"{(int(code.replace(' ', '')) + 1) % 10 ** 8:08d}"


# ---------- sign-up ----------

def test_signup_creates_nothing_until_the_code_comes_back(app, box):  # noqa: F811
    t = signup(app, "new@x.in")
    assert box.wait()[0][0] == "new@x.in" and user(app, "new@x.in") is None
    app.post("/auth/login", 401, email="new@x.in", password=PW)
    d = app.post("/auth/register/verify", ticket=t, code=box.code())
    assert user(app, "new@x.in")["email_verified_at"] and d["nug_points"] == 100
    me = app.get("/auth/me", h={"Authorization": f"Bearer {d['token']}"})
    assert me["can_confirm_email"] is False and "password_hash" not in me
    app.post("/auth/login", email="new@x.in", password=PW)
    app.post("/auth/register/verify", 400, ticket=t, code=box.code())                # replay


def test_stranger_cannot_prepare_an_account_for_someone_else(app, box):  # noqa: F811
    """Pre-hijacking: the stranger signs up with the victim's email first. The victim's own sign-up must
    get the victim's password, and the stranger's page must not work with the victim's code."""
    theirs = signup(app, "v@x.in", "Attacker-pw1")
    their_code = box.code()
    box.later(61)
    mine = signup(app, "v@x.in", NEW)
    my_code = box.code()
    app.post("/auth/register/verify", 400, ticket=theirs, code=my_code)
    app.post("/auth/register/verify", 400, ticket=mine, code=their_code)
    app.post("/auth/register/verify", ticket=mine, code=my_code)
    app.post("/auth/register/verify", 400, ticket=theirs, code=their_code)            # cleared by the success
    app.post("/auth/login", 401, email="v@x.in", password="Attacker-pw1")
    app.post("/auth/login", email="v@x.in", password=NEW)


def test_google_user_first_then_an_old_signup_code(app, box, monkeypatch):  # noqa: F811
    t = signup(app, "g@x.in", "Attacker-pw1")
    code = box.code()
    google(app, monkeypatch, "g@x.in")
    assert google_login(app).status_code == 200
    app.post("/auth/register/verify", 409, ticket=t, code=code)
    assert "password_hash" not in user(app, "g@x.in")


# ---------- same answer whether or not an account exists ----------

def test_answers_do_not_reveal_accounts(app, box):  # noqa: F811
    app.db(app.server.db.users.insert_many([
        {"id": "g", "email": "g@x.in", "name": "G", "auth_provider": "google"},
        {"id": "d", "email": "demo@nugvio.in", "name": "D", "password_hash": "x"}]))
    for path, extra in (("/auth/password/forgot", {}), ("/auth/register", {"name": "N", "password": PW})):
        box.later(61)
        seen = set()
        for email in ("t@x.in", "nobody@x.in", "g@x.in", "demo@nugvio.in"):
            r = app.c.post("/api" + path, json={"email": email, **extra})
            d = r.json()
            again = app.c.post("/api" + path, json={"email": email, **extra})
            resend = app.c.post("/api/auth/code/resend", json={"ticket": d["ticket"]})
            bad = app.c.post("/api" + ("/auth/register/verify" if extra else "/auth/password/reset"),
                             json={"ticket": d["ticket"], "code": "1", "new_password": NEW})
            seen.add((r.status_code, len(d.pop("ticket")), str(d), again.status_code, resend.status_code, bad.status_code, bad.text))
        assert len(seen) == 1, seen
    sent = [(to, s) for to, s, _ in box.wait()]
    assert ("g@x.in", "How to log in to NugVio") in sent and ("t@x.in", "You already have a NugVio account") in sent
    assert not [s for s in sent if s[0] == "demo@nugvio.in"] and ("nobody@x.in", "Reset your NugVio password") not in sent


def test_login_does_the_same_work_without_an_account(app, monkeypatch):  # noqa: F811
    checked, real = [], app.server.verify_pw
    monkeypatch.setattr(app.server, "verify_pw", lambda p, h: checked.append(h) or real(p, h))
    app.post("/auth/login", 401, email="nobody@x.in", password=PW)
    assert checked == [app.server.NO_ACCOUNT_HASH] and app.server.NO_ACCOUNT_HASH.startswith("$2b$12$")


# ---------- reset ----------

def test_reset_changes_password_ends_sessions_and_notifies(app, box):  # noqa: F811
    other = app.post("/auth/login", email="t@x.in", password=PW)["token"]
    app.db(app.server.db.user_sessions.insert_one({"id": "s", "user_id": app.uid, "session_token": "g-old",
        "created_at": app.server.now_iso(), "expires_at": "2999-01-01T00:00:00+00:00"}))
    first = forgot(app)
    first_code = box.code()
    box.later(61)
    t = forgot(app)
    r = app.post("/auth/password/reset", ticket=t, code=box.code(), new_password=NEW)
    assert r == {"ok": True, "google_linked": False}
    for h in (app.h["Authorization"], f"Bearer {other}", "Bearer g-old"):
        app.get("/auth/me", 401, h={"Authorization": h})
    app.post("/auth/password/reset", 400, ticket=first, code=first_code, new_password=PW)      # older code
    app.post("/auth/login", 401, email="t@x.in", password=PW)
    box.later(-61)                                                    # a login token from the future is refused
    me = app.get("/auth/me", h={"Authorization": "Bearer " + app.post("/auth/login", email="t@x.in", password=NEW)["token"]})
    assert me["id"] == app.uid and not {"notice", "sessions_after"} & set(me)
    assert box.wait()[-1][:2] == ("t@x.in", "Your NugVio password was changed")
    assert "notice" not in user(app)


def test_ended_google_session_stays_ended_if_cleanup_fails(app, box, monkeypatch):  # noqa: F811
    app.db(app.server.db.user_sessions.insert_one({"id": "s", "user_id": app.uid, "session_token": "g-old",
        "created_at": app.server.now_iso(), "expires_at": "2999-01-01T00:00:00+00:00"}))
    app.get("/auth/me", h={"Authorization": "Bearer g-old"})
    t, code = forgot(app), box.code()
    with monkeypatch.context() as m:
        m.setattr(app.server, "db", Flaky(app.server.db, {"user_sessions.delete_many", "email_codes.delete_many"}))
        app.post("/auth/password/reset", ticket=t, code=code, new_password=NEW)
        box.wait()
    app.get("/auth/me", 401, h={"Authorization": "Bearer g-old"})


def test_failed_notice_is_sent_later(app, box):  # noqa: F811
    t, code = forgot(app), box.code()
    box.fail = True
    app.post("/auth/password/reset", ticket=t, code=code, new_password=NEW)
    box.wait()
    assert user(app)["notice"] == "reset_done"
    box.fail = False
    app.db(app.server._send_leftover_notices())
    assert box[-1][1] == "Your NugVio password was changed" and "notice" not in user(app)


def test_code_expires_after_ten_minutes(app, box):  # noqa: F811
    t, code = forgot(app), box.code()
    box.later(601)
    app.post("/auth/password/reset", 400, ticket=t, code=code, new_password=NEW)
    app.post("/auth/code/resend", ticket=t)
    fresh = box.code()
    app.post("/auth/password/reset", 400, ticket=t, code=code if code != fresh else wrong(code), new_password=NEW)
    box.later(595)
    app.post("/auth/password/reset", ticket=t, code=fresh, new_password=NEW)


def test_five_tries_then_even_the_right_code_fails(app, box):  # noqa: F811
    t, code = forgot(app), box.code()
    for left in (4, 3, 2, 1, 0):
        d = app.post("/auth/password/reset", 400, ticket=t, code=wrong(code), new_password=NEW)["detail"]
        assert (f"{left} tr" in d) == (left > 0)
    app.post("/auth/password/reset", 400, ticket=t, code=code, new_password=NEW)
    app.post("/auth/login", email="t@x.in", password=PW)


def test_bad_new_password_does_not_use_a_try(app, box):  # noqa: F811
    t, code = forgot(app), box.code()
    for _ in range(MAX_TRIES + 1):
        app.post("/auth/password/reset", 422, ticket=t, code=code, new_password="short")
    app.post("/auth/password/reset", ticket=t, code=code, new_password=NEW)


def test_code_works_for_its_own_purpose_only(app, box):  # noqa: F811
    t, code = forgot(app), box.code()
    app.post("/auth/register/verify", 400, ticket=t, code=code)
    app.post("/account/email/verify", 400, ticket=t, code=code)
    box.later(61)
    confirm(app, yes=False)
    v = app.post("/account/email/code")["ticket"]
    confirm(app)
    app.post("/auth/password/reset", 400, ticket=v, code=box.code(), new_password=NEW)


def test_password_changed_meanwhile_makes_the_code_useless(app, box):  # noqa: F811
    t, code = forgot(app), box.code()
    app.post("/account/password", current_password=PW, new_password=NEW)
    app.post("/auth/password/reset", 400, ticket=t, code=code, new_password="Other-pass1")
    app.post("/auth/login", email="t@x.in", password=NEW)


def test_old_password_cannot_overwrite_a_reset_in_progress(app, box, monkeypatch):  # noqa: F811
    """Someone with the old password starts a change; the reset finishes before it is saved."""
    real = app.server._confirm_password

    async def slow(*a):
        old = await real(*a)
        await app.server.db.users.update_one({"id": app.uid}, {"$set": {"password_hash": "reset-won"}})
        return old
    monkeypatch.setattr(app.server, "_confirm_password", slow)
    app.post("/account/password", 401, current_password=PW, new_password=NEW)
    assert user(app)["password_hash"] == "reset-won"


def test_deleted_account_cannot_be_reset(app, box):  # noqa: F811
    t, code = forgot(app), box.code()
    app.post("/account/delete", confirm="DELETE", password=PW)
    app.post("/auth/password/reset", 400, ticket=t, code=code, new_password=NEW)
    assert user(app) is None


# ---------- Google after recovery ----------

def test_owner_recovers_account_and_connects_google(app, box, monkeypatch):  # noqa: F811
    google(app, monkeypatch, "t@x.in")
    proof = google_login(app).json()["link_token"]
    t, code = forgot(app), box.code()
    r = app.post("/auth/password/reset", ticket=t, code=code, new_password=NEW, link_token=proof)
    assert r["google_linked"] and google_login(app).json()["id"] == app.uid
    app.post("/auth/login", 401, email="t@x.in", password=PW)


def test_recovery_alone_or_a_foreign_proof_does_not_connect_google(app, box, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app.server, "mailer", None)
    app.register("o@x.in")
    monkeypatch.setattr(app.server, "mailer", box)
    google(app, monkeypatch, "o@x.in")
    foreign = google_login(app).json()["link_token"]
    t, code = forgot(app), box.code()
    assert not app.post("/auth/password/reset", ticket=t, code=code, new_password=NEW, link_token=foreign)["google_linked"]
    assert "google_linked_at" not in user(app) and "google_linked_at" not in user(app, "o@x.in")
    google(app, monkeypatch, "t@x.in")
    assert google_login(app).status_code == 409


# ---------- older accounts ----------

def test_older_account_keeps_working_and_can_confirm(app, box):  # noqa: F811
    confirm(app, yes=False)
    assert app.get("/auth/me")["can_confirm_email"] is True
    app.post("/auth/login", email="t@x.in", password=PW)
    t = app.post("/account/email/code")["ticket"]
    code = box.code()
    app.post("/account/email/verify", 400, ticket=t, code=wrong(code))
    app.post("/account/email/verify", ticket=t, code=code)
    assert app.get("/auth/me")["can_confirm_email"] is False
    app.post("/account/email/code", 400)


def test_mailbox_owner_never_gets_an_unconfirmed_account(app, box, monkeypatch):  # noqa: F811
    """Someone may have registered with another person's address. Reading that mailbox must not open the account."""
    confirm(app, yes=False)
    app.post("/expenses", description="Private", amount=99)
    before = user(app)
    t = forgot(app)
    to, subject, text = box.wait()[-1][:3]
    assert to == "t@x.in" and subject == "About your NugVio account" and not re.search(r"\d{4} \d{4}", text)
    for code in ("12345678", "00000000"):
        app.post("/auth/password/reset", 400, ticket=t, code=code, new_password=NEW)
    google(app, monkeypatch, "t@x.in")                                # the real mailbox owner has Google too
    assert google_login(app).status_code == 409
    assert user(app) == before and len(app.get("/expenses")) == 1     # the account's own user notices nothing
    box.later(61)
    app.post("/auth/register", 202, name="N", email="t@x.in", password=NEW)
    assert box.wait()[-1][1] == "About your NugVio account" and user(app) == before


def test_account_that_lost_its_confirmation_meanwhile_is_not_reset(app, box):  # noqa: F811
    """The rule is checked again in the step that changes the password, not only when the code is sent."""
    t, code = forgot(app), box.code()
    confirm(app, yes=False)
    app.post("/auth/password/reset", 400, ticket=t, code=code, new_password=NEW)
    app.post("/auth/login", email="t@x.in", password=PW)


def test_confirming_first_makes_recovery_available(app, box):  # noqa: F811
    confirm(app, yes=False)
    t = app.post("/account/email/code")["ticket"]
    app.post("/account/email/verify", ticket=t, code=box.code())
    box.later(61)
    t = forgot(app)
    app.post("/auth/password/reset", ticket=t, code=box.code(), new_password=NEW)
    app.post("/auth/login", email="t@x.in", password=NEW)


def test_confirm_code_of_another_user_is_refused(app, box, monkeypatch):  # noqa: F811
    with monkeypatch.context() as m:
        m.setattr(app.server, "mailer", None)
        h2, _ = app.register("o@x.in")
    confirm(app, yes=False)
    t, code = app.post("/account/email/code")["ticket"], box.code()
    app.call("POST", "/account/email/verify", 400, h=h2, json={"ticket": t, "code": code})
    assert "email_verified_at" not in user(app, "o@x.in") and "email_verified_at" not in user(app)


def test_everything_as_before_while_email_is_off(app):  # noqa: F811
    assert app.server.mailer is None and app.get("/auth/options") == {"email": False}
    assert app.get("/auth/me")["can_confirm_email"] is False
    app.register("plain@x.in")
    for path, body in (("/auth/password/forgot", {"email": "t@x.in"}), ("/auth/code/resend", {"ticket": "x"}), ("/account/email/code", {}),
                       ("/auth/register/verify", {"ticket": "x", "code": "1"}), ("/account/email/verify", {"ticket": "x", "code": "1"}),
                       ("/auth/password/reset", {"ticket": "x", "code": "1", "new_password": NEW})):
        app.post(path, 503, **body)
    assert app.db(app.server.db.email_codes.count_documents({})) == 0


def test_every_sign_in_works_while_email_is_off(app, monkeypatch):  # noqa: F811
    async def never(*a, **k): raise AssertionError("an email was about to be sent")
    monkeypatch.setattr(emailer.Provider, "send", never)
    app.post("/auth/login", 401, email="t@x.in", password="wrong-password")
    token = app.post("/auth/login", email="t@x.in", password=PW)["token"]
    google(app, monkeypatch, "g@x.in")                                                 # new with Google, twice
    assert google_login(app).json()["id"] == google_login(app).json()["id"]
    google(app, monkeypatch, "t@x.in")                                                 # Google on a password account
    proof = google_login(app).json()["link_token"]
    app.post("/auth/google/link", 401, link_token=proof, password="wrong-password")
    app.post("/auth/google/link", link_token=proof, password=PW)
    assert google_login(app).json()["id"] == app.uid
    app.post("/account/password", current_password=PW, new_password=NEW)
    app.get("/auth/me", 401, h={"Authorization": f"Bearer {token}"})
    app.post("/auth/login", email="t@x.in", password=NEW)


def test_switching_email_off_again_locks_nobody_out(app, box, monkeypatch):  # noqa: F811
    app.post("/auth/register/verify", ticket=signup(app, "new@x.in"), code=box.code())
    app.post("/auth/password/reset", ticket=forgot(app), code=box.code(), new_password=NEW)
    box.wait()
    box.later(61)
    waiting, code = signup(app, "late@x.in"), box.code()
    box.later(-61)                                                    # a login token from the future is refused
    monkeypatch.setattr(app.server, "mailer", None)
    for email, pw in (("new@x.in", PW), ("t@x.in", NEW)):
        app.get("/auth/me", h={"Authorization": "Bearer " + app.post("/auth/login", email=email, password=pw)["token"]})
    app.post("/auth/register/verify", 503, ticket=waiting, code=code)
    app.register("late@x.in")                                         # starts again, without a code


# ---------- limits ----------

def test_cooldown_and_hourly_limit_per_email(app, box):  # noqa: F811
    box.start_of_hour()
    t = forgot(app)
    r = app.c.post("/api/auth/password/forgot", json={"email": "T@x.in"})
    assert r.status_code == 429 and 0 < int(r.headers["retry-after"]) <= 60
    app.post("/auth/code/resend", 429, ticket=t)
    app.post("/auth/register", 429, name="N", email="t@x.in", password=PW)            # one cooldown for all emails
    got = []
    for _ in range(6):
        box.later(61)
        got.append(app.c.post("/api/auth/password/forgot", json={"email": "t@x.in"}).status_code)
    assert got == [200] * 4 + [429] * 2 and len(box.wait()) == 5
    box.later(3600)
    forgot(app)


def test_limits_per_visitor(app, box):  # noqa: F811
    box.start_of_hour()
    got = [app.c.post("/api/auth/password/forgot", json={"email": f"u{i}@x.in"}).status_code for i in range(32)]
    assert got == [200] * 30 + [429] * 2
    got = [app.c.post("/api/auth/password/reset", json={"ticket": "x", "code": "1", "new_password": NEW}).status_code for _ in range(62)]
    assert got == [400] * 60 + [429] * 2


def test_daily_total_stops_sending_but_not_answering(app, box, caplog):  # noqa: F811
    box.daily_limit = 1
    with caplog.at_level(logging.INFO):
        app.db(app.server._send_email("a@x.in", "exists"))
        app.db(app.server._send_email("b@x.in", "exists"))
    assert len(box) == 1 and "daily limit" in caplog.text and "@x.in" not in caplog.text


# ---------- storage and logs ----------

def test_no_code_ticket_or_password_is_stored_or_logged(app, box, caplog):  # noqa: F811
    with caplog.at_level(logging.DEBUG):
        t, t2 = signup(app, "new@x.in"), forgot(app)
        texts = [x[2] for x in box.wait()]
        app.post("/auth/password/reset", 400, ticket=t2, code="12345678" if "1234 5678" not in texts[-1] else "1", new_password=NEW)
    stored = str(app.db(app.server.db.email_codes.find().to_list(None))) + str(app.db(app.server.db.email_limits.find().to_list(None)))
    for secret in [t, t2, PW, *[code_in(x) for x in texts], *[code_in(x).replace(" ", "") for x in texts]]:
        assert secret not in stored and secret not in caplog.text
    limits = str(app.db(app.server.db.email_limits.find().to_list(None)))
    assert "x.in" not in limits and "testclient" not in limits
    assert "code_hash" not in str(app.get("/account/export"))


def test_codes_are_removed_by_the_database(app, store):  # noqa: F811
    async def go():
        async with store() as db:
            await app.server.create_email_indexes(db)
            for name in ("email_codes", "email_limits"):
                info = await db[name].index_information()
                assert any(i["key"][0][0] == "expires_at" and i.get("expireAfterSeconds", 0) == 0 for i in info.values())
            if hasattr(db, "command") and "mongomock" not in type(db).__module__:
                assert (await db.email_codes.index_information())["expires_at_1"]["expireAfterSeconds"] == 0
    asyncio.run(go())


# ---------- many requests at once ----------

def run_race(app, store, box, prepare, request):  # noqa: F811
    async def go():
        async with store() as db:
            async with browser(app) as c:
                body = await prepare(c)
                for _ in range(200):
                    if len(box): break
                    await asyncio.sleep(0.01)
                return await request(c, db, body, code_in(box[-1][2]))
    return asyncio.run(go())


def test_one_code_resets_once_when_used_twenty_times_at_once(app, box, store):  # noqa: F811
    async def prepare(c): return (await c.post("/api/auth/password/forgot", json={"email": "t@x.in"})).json()["ticket"]

    async def request(c, db, t, code):
        rs = await asyncio.gather(*[c.post("/api/auth/password/reset", json={"ticket": t, "code": code, "new_password": f"Password-{i}"}) for i in range(20)])
        assert sorted(r.status_code for r in rs) == [200] + [400] * 19
        winner = next(i for i, r in enumerate(rs) if r.status_code == 200)
        u = await db.users.find_one({"email": "t@x.in"})
        assert u["session_version"] == 1 and app.server.verify_pw(f"Password-{winner}", u["password_hash"])
    run_race(app, store, box, prepare, request)


def test_guesses_at_the_same_moment_still_get_five_tries(app, box, store):  # noqa: F811
    async def prepare(c): return (await c.post("/api/auth/password/forgot", json={"email": "t@x.in"})).json()["ticket"]

    async def request(c, db, t, code):
        rs = await asyncio.gather(*[c.post("/api/auth/password/reset", json={"ticket": t, "code": wrong(code), "new_password": NEW}) for _ in range(30)])
        assert sum("isn't right" in r.text for r in rs) == MAX_TRIES
        assert (await c.post("/api/auth/password/reset", json={"ticket": t, "code": code, "new_password": NEW})).status_code == 400
    run_race(app, store, box, prepare, request)


def test_signup_verified_many_times_makes_one_account(app, box, store):  # noqa: F811
    async def prepare(c):
        return (await c.post("/api/auth/register", json={"name": "R", "email": "race@x.in", "password": PW})).json()["ticket"]

    async def request(c, db, t, code):
        rs = await asyncio.gather(*[c.post("/api/auth/register/verify", json={"ticket": t, "code": code}) for _ in range(15)])
        assert sorted(r.status_code for r in rs) == [200] + [400] * 14
        assert await db.users.count_documents({"email": "race@x.in"}) == 1
    run_race(app, store, box, prepare, request)


def test_many_requests_at_once_send_one_email(app, box, store):  # noqa: F811
    async def prepare(c):
        rs = await asyncio.gather(*[c.post("/api/auth/password/forgot", json={"email": "t@x.in"}) for _ in range(20)])
        assert sorted(r.status_code for r in rs) == [200] + [429] * 19

    async def request(c, db, *_):
        await asyncio.sleep(0.05)
        assert len(box) == 1
    run_race(app, store, box, prepare, request)


def test_a_checked_code_can_be_used_once_or_not_after_a_new_one(app, store):  # noqa: F811
    """Other safeguards also stop a replay, so this checks the single use itself."""
    async def go():
        async with store() as db:
            codes, now = app.server.email_codes, app.server.now_utc()
            ticket, code = await codes.create(db, "reset", "a@x.in", now)
            row = await codes.check(db, "reset", ticket, code, now)
            rs = await asyncio.gather(*[codes.use(db, row) for _ in range(10)], return_exceptions=True)
            assert [type(x) for x in rs].count(CodeError) == 9
            ticket, code = await codes.create(db, "reset", "a@x.in", now)
            row = await codes.check(db, "reset", ticket, code, now)
            await codes.renew(db, ticket, now)
            with pytest.raises(CodeError):
                await codes.use(db, row)
    asyncio.run(go())


# ---------- providers (fake web) ----------

def send_with(monkeypatch, provider, answers):
    seen = []

    def handle(request):
        seen.append(request)
        a = answers[min(len(seen), len(answers)) - 1]
        if isinstance(a, Exception): raise a
        return a if isinstance(a, httpx.Response) else httpx.Response(a)
    real = httpx.AsyncClient
    monkeypatch.setattr(emailer.httpx, "AsyncClient", lambda: real(transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(emailer, "RETRY_WAITS", (0, 0))
    asyncio.run(provider.send("a@x.in", "S", "T", "key-1"))
    return seen


@pytest.mark.parametrize("name,host,header", [("resend", "api.resend.com", "authorization"), ("brevo", "api.brevo.com", "api-key")])
def test_provider_requests(monkeypatch, name, host, header):
    p = emailer.load_mailer({"EMAIL_PROVIDER": name, "EMAIL_API_KEY": "k-123", "EMAIL_FROM": "no-reply@n.in"})
    seen = send_with(monkeypatch, p, [500, httpx.ConnectTimeout("x"), 201])
    assert len(seen) == 3 and seen[0].url.host == host and seen[0].url.scheme == "https" and "k-123" in seen[0].headers[header]
    body = seen[0].content.decode()
    assert "a@x.in" in body and "no-reply@n.in" in body and "k-123" not in body
    if name == "resend":
        assert {r.headers["idempotency-key"] for r in seen} == {"key-1"}


def test_provider_refusal_is_not_repeated_and_says_nothing_private(monkeypatch):
    p = emailer.Brevo("k-123", "no-reply@n.in")
    with pytest.raises(emailer.EmailError) as e:
        send_with(monkeypatch, p, [401, 201])
    assert str(e.value) == "provider answered 401"


def test_resend_still_working_on_it_is_tried_again_with_the_same_key(monkeypatch):
    seen = send_with(monkeypatch, emailer.Resend("k", "no-reply@n.in"), [httpx.ReadTimeout("x"), 409, 200])
    assert len(seen) == 3 and {r.headers["idempotency-key"] for r in seen} == {"key-1"}
    assert all(r.headers["user-agent"] for r in seen)                 # Resend refuses requests without one


def test_wait_asked_for_by_the_provider_is_respected_within_reason(monkeypatch):
    waits = []

    async def sleep(s): waits.append(s)
    monkeypatch.setattr(emailer.asyncio, "sleep", sleep)
    slow = [httpx.Response(429, headers={"Retry-After": x}) for x in ("4", "86400")]
    send_with(monkeypatch, emailer.Resend("k", "no-reply@n.in"), [*slow, 200])
    assert waits == [4, emailer.LONGEST_WAIT]


def test_signup_and_reset_through_the_real_resend_code(app, monkeypatch):  # noqa: F811
    """Everything but Resend itself: configuration, our Resend class and the whole flow, against a fake Resend."""
    inbox, real = [], httpx.AsyncClient

    def resend(request):
        assert str(request.url) == "https://api.resend.com/emails" and request.headers["authorization"] == "Bearer re_fake"
        inbox.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "x"})
    monkeypatch.setattr(emailer.httpx, "AsyncClient", lambda: real(transport=httpx.MockTransport(resend)))
    monkeypatch.setattr(app.server, "mailer", emailer.load_mailer(
        {"EMAIL_PROVIDER": "resend", "EMAIL_API_KEY": "re_fake", "EMAIL_FROM": "no-reply@n.in"}))

    def latest(n):
        end = time.time() + 5
        while len(inbox) < n and time.time() < end:
            time.sleep(0.005)
        assert len(inbox) == n
        return inbox[-1]
    confirm(app)
    t = signup(app, "new@x.in")
    first = latest(1)
    assert set(first) == {"from", "to", "subject", "text"} and first["from"] == "NugVio <no-reply@n.in>" and first["to"] == ["new@x.in"]
    app.post("/auth/register/verify", ticket=t, code=code_in(first["text"]))
    t = forgot(app)
    app.post("/auth/password/reset", ticket=t, code=code_in(latest(2)["text"]), new_password=NEW)
    assert latest(3)["subject"] == "Your NugVio password was changed"
    app.post("/auth/login", email="t@x.in", password=NEW)


@pytest.mark.parametrize("env,ok", [
    ({}, None), ({"EMAIL_PROVIDER": "off"}, None), ({"EMAIL_API_KEY": "k"}, None),
    ({"EMAIL_PROVIDER": "resend"}, ValueError), ({"EMAIL_PROVIDER": "nope", "EMAIL_API_KEY": "k", "EMAIL_FROM": "a@n.in"}, ValueError),
    ({"EMAIL_PROVIDER": "brevo", "EMAIL_API_KEY": "k", "EMAIL_FROM": "N <a@n.in>"}, ValueError),
    ({"EMAIL_PROVIDER": "brevo", "EMAIL_API_KEY": "k", "EMAIL_FROM": "a@n.in", "EMAIL_DAILY_LIMIT": "many"}, ValueError)])
def test_configuration(env, ok):
    if ok:
        with pytest.raises(ValueError): emailer.load_mailer(env)
    else:
        assert emailer.load_mailer(env) is None


def test_email_wording():
    for kind in ("signup", "reset", "verify", "exists", "google", "reset_done"):
        subject, text = emailer.message(kind, "12345678")
        assert "1234" not in subject and "http" not in text
        assert ("1234 5678" in text) == (kind in ("signup", "reset", "verify"))
