"""Offline tests for AI Coach hardening: the whole-request deadline, Gemini retry rules, the
daily allowance (ported from security/phase1-hardening), concurrency, failure replies not counted,
snapshot honesty when data can't be loaded, and the health-score history write.

No network, no live Gemini, in-memory Mongo (mongomock-motor), fictional users and amounts.
    cd backend && python -m pytest tests/test_coach_hardening.py -q
"""
import asyncio
import os
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest

pytest.importorskip("mongomock_motor")
import mongomock_motor  # noqa: E402

from test_auth_startup import ORIGIN, _load_server  # noqa: E402
from test_coach_reliability import FakeGemini, SESSION, _chat, coach, motor_limits  # noqa: E402,F401

RealAsyncClient = httpx.AsyncClient   # captured before any test replaces server.httpx.AsyncClient
QUESTION = "Analyze my actual financial numbers and tell me my current financial condition"
PW = "Passw0rd!x"


@pytest.fixture()
def limited(coach, monkeypatch):
    """The coach fixture with the real default allowance restored."""
    server = coach[0]
    monkeypatch.setattr(server, "COACH_DAILY_LIMIT", 5)
    return coach


def _counted(server, uid):
    return asyncio.run(server.db.coach_messages.count_documents(
        server._coach_counted_query(uid, server.ist_day_start_iso())))


# ---------- 1. whole-request deadline ----------

def test_slow_snapshot_is_cut_off_by_the_request_deadline(coach, monkeypatch):
    server, c, h, gem, uid = coach
    monkeypatch.setattr(server, "COACH_REQUEST_TIMEOUT", 0.5)

    async def slow_snapshot(user):
        await asyncio.sleep(30)

    monkeypatch.setattr(server, "_coach_snapshot", slow_snapshot)
    t0 = time.monotonic()
    r = _chat(c, h, QUESTION)
    assert time.monotonic() - t0 < 5
    assert r.status_code == 200
    assert r.json() == {"reply": server.COACH_ERROR_REPLIES["timeout"], "actions": [], "error": "timeout"}
    assert gem.calls == []
    stored = asyncio.run(server.db.coach_messages.find({"user_id": uid, "role": "coach"}, {"_id": 0}).to_list(10))
    assert [m.get("error") for m in stored] == ["timeout"]
    assert _counted(server, uid) == 0                      # a timeout never uses the allowance
    assert server._coach_inflight == {}                    # reservation released


def test_hanging_gemini_attempt_is_cut_off_by_asyncio_not_httpx(coach, monkeypatch):
    server, c, h, gem, uid = coach
    monkeypatch.setattr(server, "COACH_REQUEST_TIMEOUT", 8.0)   # Gemini gets 8 - 5 = 3 s

    class Hanging(gem.client_class()):
        async def post(self, url, headers=None, json=None):
            gem.calls.append(json)
            await asyncio.sleep(60)                         # ignores the httpx timeout entirely

    monkeypatch.setattr(server.httpx, "AsyncClient", Hanging)
    t0 = time.monotonic()
    r = _chat(c, h, QUESTION).json()
    elapsed = time.monotonic() - t0
    assert r["error"] == "timeout"
    assert 2 < elapsed < 6
    assert len(gem.calls) == 1                              # no time left for a retry


def test_request_timeout_fits_inside_the_frontend_timeout(coach):
    server = coach[0]
    assert server.COACH_REQUEST_TIMEOUT + server.COACH_SAVE_RESERVE < 120     # frontend COACH_TIMEOUT_MS
    assert server.COACH_RESERVE_TIMEOUT < server.COACH_REQUEST_TIMEOUT


# ---------- 2-5. Gemini retry rules ----------

def _err(code, **error):
    return (code, {"error": error})


def test_per_day_quota_429_is_not_retried(coach):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: _err(429, status="RESOURCE_EXHAUSTED", message="quota", details=[
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
         "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "20s"}])
    r = _chat(c, h, QUESTION).json()
    assert r == {"reply": server.COACH_ERROR_REPLIES["quota_exhausted"], "actions": [], "error": "quota_exhausted"}
    assert len(gem.calls) == 1 and gem.sleeps == []


def test_per_minute_429_waits_for_retry_info(coach):
    server, c, h, gem, _ = coach
    outs = iter([_err(429, status="RESOURCE_EXHAUSTED", details=[
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
         "violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel"}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "7s"}]),
        gem.text("ok")])
    gem.respond = lambda p: next(outs)
    assert _chat(c, h, QUESTION).json()["reply"] == "ok"
    assert gem.sleeps == [7.0]


def test_429_with_a_delay_longer_than_the_deadline_is_not_retried(coach, monkeypatch):
    server, c, h, gem, _ = coach

    class Client(gem.client_class()):
        async def post(self, url, headers=None, json=None):
            gem.calls.append(json)
            return httpx.Response(429, json={"error": {}}, headers={"retry-after": "300"},
                                  request=httpx.Request("POST", url))

    monkeypatch.setattr(server.httpx, "AsyncClient", Client)
    assert _chat(c, h, QUESTION).json()["error"] == "rate_limited"
    assert len(gem.calls) == 1 and gem.sleeps == []


@pytest.mark.parametrize("failure", [_err(502), _err(503, status="UNAVAILABLE"), httpx.ConnectError("x"),
                                     httpx.ReadError("x"), httpx.ReadTimeout("x")])
def test_transient_failures_are_retried_then_succeed(coach, failure):
    server, c, h, gem, _ = coach
    outs = iter([failure, gem.text("recovered")])
    gem.respond = lambda p: next(outs)
    assert _chat(c, h, QUESTION).json() == {"reply": "recovered", "actions": []}
    assert len(gem.calls) == 2 and gem.sleeps == [1.0]


@pytest.mark.parametrize("error", [
    {"status": "INVALID_ARGUMENT", "message": "Request payload size exceeds the limit: 20971520 bytes."},
    {"status": "INVALID_ARGUMENT", "message": "Invalid JSON payload received."},
    {"status": "FAILED_PRECONDITION", "message": "User location is not supported for the API use."},
    {},
])
def test_permanent_400_is_not_retried(coach, error):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: (400, {"error": error})
    assert _chat(c, h, QUESTION).json()["error"] == "bad_request"
    assert len(gem.calls) == 1
    assert "thinkingConfig" in gem.calls[0]["generationConfig"]


def test_400_field_violation_on_thinking_retries_without_it(coach):
    server, c, h, gem, _ = coach
    outs = iter([(400, {"error": {"status": "INVALID_ARGUMENT", "message": "Invalid value", "details": [
        {"@type": "type.googleapis.com/google.rpc.BadRequest",
         "fieldViolations": [{"field": "generation_config.thinking_config.thinking_level"}]}]}}),
        gem.text("fine")])
    gem.respond = lambda p: next(outs)
    assert _chat(c, h, QUESTION).json()["reply"] == "fine"
    assert [("thinkingConfig" in call["generationConfig"]) for call in gem.calls] == [True, False]


def test_error_messages_never_reach_the_logs(coach, caplog):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: (400, {"error": {"status": "INVALID_ARGUMENT", "message": "SECRET-PROVIDER-DETAIL"}})
    _chat(c, h, QUESTION)
    assert "SECRET-PROVIDER-DETAIL" not in caplog.text
    assert "INVALID_ARGUMENT" in caplog.text


# ---------- 6. daily allowance and demo allowance ----------

def test_defaults_are_5_and_50(monkeypatch):
    monkeypatch.delenv("COACH_DAILY_LIMIT", raising=False)
    monkeypatch.delenv("COACH_DEMO_DAILY_LIMIT", raising=False)
    server = _load_server(ORIGIN)
    assert (server.COACH_DAILY_LIMIT, server.COACH_DEMO_DAILY_LIMIT) == (5, 50)


def test_ordinary_user_gets_5_successful_replies_per_day(limited):
    server, c, h, gem, uid = limited
    for i in range(5):
        r = _chat(c, h, f"q{i}")
        assert r.status_code == 200 and r.json()["reply"] == "Here is my answer.", i
    r = _chat(c, h, "one more")
    assert r.status_code == 429
    assert "today's 5 AI Coach messages" in r.json()["detail"]
    assert len(gem.calls) == 5
    users = asyncio.run(server.db.coach_messages.count_documents({"user_id": uid, "role": "user"}))
    assert users == 5                                       # a refused question is not saved


def test_demo_account_gets_the_demo_allowance(limited, monkeypatch):
    server, c, h, gem, _ = limited
    monkeypatch.setattr(server, "COACH_DEMO_DAILY_LIMIT", 8)   # keep the test short; default is 50
    demo = os.environ.get("ADMIN_EMAIL", "demo@nugvio.in")
    tok = c.post("/api/auth/register", json={"name": "Demo", "email": demo, "password": PW}).json()["token"]
    c.cookies.clear()
    dh = {"Authorization": f"Bearer {tok}"}
    for i in range(8):
        assert _chat(c, dh, f"d{i}").status_code == 200, i
    assert _chat(c, dh, "d-over").status_code == 429


def test_allowance_resets_at_ist_midnight(limited):
    server, c, h, gem, uid = limited
    start = datetime.fromisoformat(server.ist_day_start_iso()).astimezone(server.IST)
    assert (start.hour, start.minute, start.second) == (0, 0, 0)
    before = (datetime.fromisoformat(server.ist_day_start_iso()) - timedelta(seconds=1)).isoformat()
    asyncio.run(server.db.coach_messages.insert_many([
        {"id": f"y{i}", "user_id": uid, "session_id": SESSION, "role": "coach", "text": "yesterday", "at": before}
        for i in range(9)]))
    assert _chat(c, h, "today").status_code == 200


def test_one_users_allowance_does_not_affect_another(limited):
    server, c, h, gem, _ = limited
    for i in range(5):
        _chat(c, h, f"q{i}")
    assert _chat(c, h, "over").status_code == 429
    tok = c.post("/api/auth/register", json={"name": "Other", "email": "other.fictional@example.com",
                                            "password": PW}).json()["token"]
    c.cookies.clear()
    assert _chat(c, {"Authorization": f"Bearer {tok}"}, "hi").status_code == 200


# ---------- 8. failure replies never use the allowance ----------

@pytest.mark.parametrize("failure", [
    _err(500), _err(401), _err(429), _err(400), httpx.ReadTimeout("t"),
    {"candidates": []}, {"promptFeedback": {"blockReason": "SAFETY"}},
    {"candidates": [{"content": {}, "finishReason": "MAX_TOKENS"}]},
])
def test_failed_replies_do_not_use_the_allowance(limited, failure):
    server, c, h, gem, uid = limited
    gem.respond = lambda p: failure
    for _ in range(7):
        r = _chat(c, h, "x")
        assert r.status_code == 200 and "error" in r.json()
    assert _counted(server, uid) == 0
    gem.respond = lambda p: gem.text("real answer")
    assert _chat(c, h, "now").json()["reply"] == "real answer"


def test_missing_key_does_not_use_the_allowance(limited, monkeypatch):
    server, c, h, gem, uid = limited
    monkeypatch.delenv("GEMINI_API_KEY")
    for _ in range(7):
        assert _chat(c, h, "x").json()["error"] == "config"
    assert _counted(server, uid) == 0


def test_legacy_untagged_failure_replies_are_not_counted(limited):
    server, c, h, gem, uid = limited
    now = server.now_iso()
    asyncio.run(server.db.coach_messages.insert_many([
        {"id": f"l{i}", "user_id": uid, "session_id": SESSION, "role": "coach",
         "text": t, "at": now} for i, t in enumerate([server.COACH_OFFLINE, server.COACH_FALLBACK] * 3)]))
    assert _counted(server, uid) == 0
    assert _chat(c, h, "still allowed").status_code == 200


# ---------- 7. concurrent requests ----------

async def _until(cond):
    for _ in range(20_000):
        if cond():
            return
        await asyncio.sleep(0)
    raise AssertionError("condition never became true")


def test_simultaneous_requests_cannot_exceed_the_allowance(motor_limits, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-not-real")
    server = _load_server(ORIGIN)
    state = {"entered": 0}

    async def main():
        release = asyncio.Event()

        class Holding:
            def __init__(self, *a, **k):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def post(self, url, headers=None, json=None):
                state["entered"] += 1
                await release.wait()
                return httpx.Response(200, json=FakeGemini.text("held answer"), request=httpx.Request("POST", url))

        async with RealAsyncClient(transport=httpx.ASGITransport(app=server.app), base_url="http://test") as ac:
            tok = (await ac.post("/api/auth/register", json={"name": "Conc", "email": "conc.fictional@example.com",
                                                              "password": PW})).json()["token"]
            ac.cookies.clear()
            h = {"Authorization": f"Bearer {tok}"}
            monkeypatch.setattr(server.httpx, "AsyncClient", Holding)
            tasks = [asyncio.create_task(ac.post("/api/coach/chat", json={"session_id": "s1", "text": f"q{i}"},
                                                 headers=h)) for i in range(12)]
            await _until(lambda: sum(t.done() for t in tasks) + state["entered"] == 12)
            refused_early = sum(t.done() for t in tasks)
            release.set()
            results = await asyncio.gather(*tasks)
            after = await ac.post("/api/coach/chat", json={"session_id": "s1", "text": "after"}, headers=h)
            return results, refused_early, after

    results, refused_early, after = asyncio.run(main())
    assert state["entered"] == 5                         # never more than 5 Gemini calls at once
    assert refused_early == 7
    assert sorted(r.status_code for r in results) == [200] * 5 + [429] * 7
    assert after.status_code == 429 and "today's 5 AI Coach messages" in after.json()["detail"]
    assert server._coach_inflight == {}


# ---------- 9-10. snapshot honesty ----------

def _seed_income_and_debt(server, uid, **debt):
    ym = server.now_utc().strftime("%Y-%m")
    asyncio.run(server.db.expenses.insert_one({"id": f"i-{uid}", "user_id": uid, "amount": 50000.0, "type": "income",
                                               "date": f"{ym}-01", "description": "Salary"}))
    asyncio.run(server.db.debts.insert_one({"id": f"d-{uid}", "user_id": uid, "name": "Loan B",
                                            "balance": 20000.0, "apr": 14.0, "min_payment": 2500.0, **debt}))


def test_income_load_failure_is_not_reported_as_missing_income(coach, monkeypatch):
    server, c, h, gem, uid = coach
    _seed_income_and_debt(server, uid)
    real_find = mongomock_motor.AsyncMongoMockCollection.find

    def find(self, filt=None, *a, **k):
        # Only the Coach's own cash-flow query (it projects "type"); other helpers still work.
        if self.name == "expenses" and a and isinstance(a[0], dict) and "type" in a[0]:
            raise RuntimeError("down")
        return real_find(self, filt, *a, **k)

    monkeypatch.setattr(mongomock_motor.AsyncMongoMockCollection, "find", find)
    _chat(c, h, QUESTION)
    snap = gem.prompt().split("CONVERSATION:", 1)[0]
    assert "Cash flow: UNAVAILABLE" in snap
    assert "EMI-to-income ratio: UNAVAILABLE (income could not be loaded)" in snap
    assert "no income recorded" not in snap and "NOT RECORDED" not in snap


@pytest.mark.parametrize("field, value, text", [
    ("apr", float("nan"), "APR INVALID in stored data"),
    ("min_payment", float("inf"), "EMI INVALID in stored data"),
    ("min_payment", "2500", "EMI INVALID in stored data"),
    ("apr", None, "APR not recorded"),
])
def test_invalid_apr_or_emi_is_reported_explicitly(coach, field, value, text):
    server, c, h, gem, uid = coach
    _seed_income_and_debt(server, uid, **{field: value})
    _chat(c, h, QUESTION)
    snap = gem.prompt().split("CONVERSATION:", 1)[0]
    assert text in snap
    if field == "min_payment":
        assert "only 0 of 1 debts have a valid EMI, so the true total is higher" in snap
        assert "EMI burden: at least ₹0" in snap


def test_invalid_debt_balance_is_disclosed(coach):
    server, c, h, gem, uid = coach
    _seed_income_and_debt(server, uid)
    asyncio.run(server.db.debts.insert_one({"id": "bad", "user_id": uid, "name": "Legacy", "balance": float("nan"),
                                            "apr": 10.0, "min_payment": 100.0}))
    _chat(c, h, QUESTION)
    assert "1 debt(s) have an INVALID stored balance" in gem.prompt()


def test_savings_rate_and_goal_savings_are_labelled_apart(coach):
    server, c, h, gem, uid = coach
    _seed_income_and_debt(server, uid)
    asyncio.run(server.db.goals.insert_one({"id": "g", "user_id": uid, "title": "Trip", "target_amount": 10000.0,
                                            "saved_amount": 2000.0, "target_date": "2027-06-30",
                                            "created_at": server.now_iso()}))
    _chat(c, h, QUESTION)
    snap = gem.prompt()
    assert "cash-flow savings rate 100% (surplus ÷ income)" in snap
    assert "Total held in savings goals ₹2,000 (money set aside, not a savings rate)" in snap
    assert "Savings (goal-savings score, not the cash-flow savings rate)" in snap


# ---------- 11. health-score history ----------

def test_coach_records_todays_health_snapshot_like_before(coach):
    server, c, h, gem, uid = coach
    assert asyncio.run(server.db.health_snapshots.count_documents({"user_id": uid})) == 0
    _chat(c, h, QUESTION)                                   # nothing recorded: no score is made up or saved
    assert asyncio.run(server.db.health_snapshots.count_documents({"user_id": uid})) == 0
    for path, body in (("expenses", {"description": "Lunch", "amount": 200, "category": "Food"}), ("budgets", {"category": "Food", "monthly_limit": 900}),
                       ("goals", {"title": "Trip", "target_amount": 900, "target_date": "2099-01-01"})):
        assert c.post(f"/api/{path}", json=body, headers=h).status_code == 200
    _chat(c, h, QUESTION)
    snaps = asyncio.run(server.db.health_snapshots.find({"user_id": uid}, {"_id": 0}).to_list(5))
    assert len(snaps) == 1
    assert snaps[0]["date"] == server.today_ist().isoformat()
    assert set(snaps[0]["components"]) == {k for k, *_ in server.SCORE_COMPONENTS} - {"investments"}
    _chat(c, h, QUESTION)                                   # same day: updated, not duplicated
    assert asyncio.run(server.db.health_snapshots.count_documents({"user_id": uid})) == 1


# ---------- step 5: 408, Retry-After dates, configuration, snapshot fields ----------
from email.utils import format_datetime  # noqa: E402


def test_408_is_retried_as_a_timeout(coach):
    server, c, h, gem, _ = coach
    outs = iter([_err(408, status="DEADLINE_EXCEEDED"), gem.text("after 408")])
    gem.respond = lambda p: next(outs)
    assert _chat(c, h, QUESTION).json()["reply"] == "after 408"
    assert len(gem.calls) == 2


def test_repeated_408_ends_as_a_timeout_error(coach):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: _err(408)
    assert _chat(c, h, QUESTION).json()["error"] == "timeout"
    assert len(gem.calls) == 3


@pytest.mark.parametrize("value, expected", [
    ("30", 30.0), (" 2.5 ", 2.5), ("0", 0.0),
    ("-1", None), ("nan", None), ("inf", None), ("soon", None), ("", None), (None, None),
])
def test_retry_after_seconds_values(coach, value, expected):
    assert coach[0]._retry_after_seconds(value) == expected


def test_retry_after_http_dates(coach):
    server = coach[0]
    future = format_datetime(server.now_utc() + timedelta(seconds=40), usegmt=True)
    past = format_datetime(server.now_utc() - timedelta(hours=1), usegmt=True)
    assert 35 <= server._retry_after_seconds(future) <= 41
    assert server._retry_after_seconds(past) == 0.0
    assert server._retry_after_seconds("Wed, 99 Foo 2026 25:61:00 GMT") is None


def test_429_retry_after_http_date_is_honoured(coach, monkeypatch):
    server, c, h, gem, _ = coach
    when = format_datetime(server.now_utc() + timedelta(seconds=6), usegmt=True)
    outs = iter(["429", "200"])

    class Client(gem.client_class()):
        async def post(self, url, headers=None, json=None):
            gem.calls.append(json)
            if next(outs) == "429":
                return httpx.Response(429, json={"error": {}}, headers={"retry-after": when},
                                      request=httpx.Request("POST", url))
            return httpx.Response(200, json=gem.text("after the date"), request=httpx.Request("POST", url))

    monkeypatch.setattr(server.httpx, "AsyncClient", Client)
    assert _chat(c, h, QUESTION).json()["reply"] == "after the date"
    assert len(gem.sleeps) == 1 and 4 <= gem.sleeps[0] <= 6.5


def test_daily_quota_without_retry_info_is_still_not_retried(coach):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: _err(429, status="RESOURCE_EXHAUSTED", details=[
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
         "violations": [{"quotaId": "GenerateContentInputTokensPerModelPerDay-FreeTier"}]}])
    assert _chat(c, h, QUESTION).json()["error"] == "quota_exhausted"
    assert len(gem.calls) == 1


@pytest.mark.parametrize("model", ["gemini/../../v1/files", "gemini-x?key=1", "gemini x", "../x", "a" * 101])
def test_unsafe_model_name_is_a_config_error_and_never_sent(coach, monkeypatch, caplog, model):
    server, c, h, gem, _ = coach
    monkeypatch.setenv("GEMINI_MODEL", model)
    assert _chat(c, h, QUESTION).json()["error"] == "config"
    assert gem.calls == []
    assert model not in caplog.text


@pytest.mark.parametrize("value, sent", [("high", "high"), ("MINIMAL", "minimal"), ("bogus", "low"), ("off", None)])
def test_thinking_level_setting(coach, monkeypatch, caplog, value, sent):
    server, c, h, gem, _ = coach
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", value)
    _chat(c, h, QUESTION)
    gen = gem.calls[-1]["generationConfig"]
    assert gen.get("thinkingConfig") == ({"thinkingLevel": sent} if sent else None)
    if value == "bogus":
        assert "GEMINI_THINKING_LEVEL is invalid" in caplog.text and "bogus" not in caplog.text


@pytest.mark.parametrize("raw, expected", [("7", 7), (" 12 ", 12), ("0", 0), ("five", 5), ("-3", 5), ("2.5", 5), ("", 5)])
def test_invalid_allowance_settings_fall_back_instead_of_crashing(monkeypatch, caplog, raw, expected):
    monkeypatch.setenv("COACH_DAILY_LIMIT", raw)
    monkeypatch.setenv("COACH_DEMO_DAILY_LIMIT", "lots")
    server = _load_server(ORIGIN)                         # importing must not raise
    assert server.COACH_DAILY_LIMIT == expected
    assert server.COACH_DEMO_DAILY_LIMIT == 50
    assert "COACH_DEMO_DAILY_LIMIT is invalid" in caplog.text and "lots" not in caplog.text


def _snap(gem):
    return gem.prompt().split("CONVERSATION:", 1)[0]


@pytest.mark.parametrize("goal, text", [
    ({"target_amount": 10000.0, "saved_amount": float("nan")}, "Trip (saved amount INVALID in stored data)"),
    ({"target_amount": 10000.0}, "Trip (saved amount not recorded)"),
    ({"target_amount": float("inf"), "saved_amount": 100.0}, "Trip (target INVALID in stored data)"),
    ({"saved_amount": 100.0}, "Trip (target not recorded)"),
])
def test_unusable_goal_amounts_are_disclosed_not_dropped_or_zeroed(coach, goal, text):
    server, c, h, gem, uid = coach
    asyncio.run(server.db.goals.insert_many([
        {"id": "g1", "user_id": uid, "title": "Trip", "target_date": "2027-01-01", "created_at": server.now_iso(), **goal},
        {"id": "g2", "user_id": uid, "title": "Laptop", "target_amount": 50000.0, "saved_amount": 5000.0,
         "target_date": "2027-06-01", "created_at": server.now_iso()}]))
    _chat(c, h, QUESTION)
    snap = _snap(gem)
    assert text in snap and "progress CANNOT BE CALCULATED" in snap
    assert "Laptop ₹5,000 of ₹50,000 (10%)" in snap
    assert "Total held in savings goals ₹5,000" in snap and "excluding the goals listed below" in snap
    assert "Trip ₹0" not in snap


@pytest.mark.parametrize("item, text", [
    ({"amount": 300.0, "frequency": "fortnightly"}, "Gym (frequency not recognised)"),
    ({"amount": float("nan"), "frequency": "monthly"}, "Gym (amount INVALID in stored data)"),
    ({"frequency": "monthly"}, "Gym (amount not recorded)"),
])
def test_unusable_recurring_items_are_disclosed(coach, item, text):
    server, c, h, gem, uid = coach
    asyncio.run(server.db.recurring.insert_many([
        {"id": "r1", "user_id": uid, "name": "Gym", "category": "Health", "next_due": "2099-01-01", "active": True, **item},
        {"id": "r2", "user_id": uid, "name": "Phone", "amount": 500.0, "category": "Bills", "frequency": "monthly",
         "next_due": "2099-01-01", "active": True}]))
    _chat(c, h, QUESTION)
    snap = _snap(gem)
    assert "Recurring commitments left out of the monthly total: " + text in snap
    assert "1 active, about ₹500/month (Phone ₹500/monthly), excluding those listed below" in snap
