"""Offline tests for one-answer-per-question AI Coach requests: duplicate submissions (request_id),
replay of answers that finished after the browser gave up, retries after a failure, and the
persistence races around the request deadline.

No network, no live Gemini, in-memory Mongo (mongomock-motor), fictional users.
    cd backend && python -m pytest tests/test_coach_idempotency.py -q
"""
import asyncio

import httpx
import pytest

pytest.importorskip("mongomock_motor")

from test_auth_startup import ORIGIN, _load_server  # noqa: E402
from test_coach_reliability import FakeGemini, SESSION, coach, motor_limits  # noqa: E402,F401

RealAsyncClient = httpx.AsyncClient
PW = "Passw0rd!x"
RID = "req-0001-abcdef"


def _ask(c, h, text="How am I doing?", rid=RID, session=SESSION):
    body = {"session_id": session, "text": text}
    if rid is not None:
        body["request_id"] = rid
    return c.post("/api/coach/chat", json=body, headers=h)


def _docs(server, uid, **filt):
    return asyncio.run(server.db.coach_messages.find({"user_id": uid, **filt}, {"_id": 0}).sort("at", 1).to_list(100))


def _counted(server, uid):
    return asyncio.run(server.db.coach_messages.count_documents(
        server._coach_counted_query(uid, server.ist_day_start_iso())))


@pytest.fixture(autouse=True)
def coach_indexes(request):
    """The test loader skips app startup, so create the Coach indexes the way startup does."""
    if "coach" in request.fixturenames:
        asyncio.run(request.getfixturevalue("coach")[0].ensure_coach_indexes())


@pytest.fixture()
def limited(coach, monkeypatch):
    monkeypatch.setattr(coach[0], "COACH_DAILY_LIMIT", 5)
    return coach


# ---------- duplicates and replay ----------

def test_resend_after_success_replays_without_a_second_gemini_call(limited):
    server, c, h, gem, uid = limited
    first = _ask(c, h).json()
    again = _ask(c, h).json()
    assert first == {"reply": "Here is my answer.", "actions": []}
    assert again == {"reply": "Here is my answer.", "actions": [], "replayed": True}
    assert len(gem.calls) == 1
    assert [(m["role"], m["text"]) for m in _docs(server, uid)] == [
        ("user", "How am I doing?"), ("coach", "Here is my answer.")]
    assert _counted(server, uid) == 1


def test_retry_after_a_failure_replaces_the_failure_in_place(limited):
    server, c, h, gem, uid = limited
    gem.respond = lambda p: (500, {"error": {}})
    assert _ask(c, h).json()["error"] == "unavailable"
    gem.respond = lambda p: gem.text("Second time lucky.\nACTIONS: []")
    assert _ask(c, h).json() == {"reply": "Second time lucky.", "actions": []}
    docs = _docs(server, uid)
    assert [(m["role"], m["text"], m.get("error")) for m in docs] == [
        ("user", "How am I doing?", None), ("coach", "Second time lucky.", None)]
    assert _counted(server, uid) == 1
    hist = c.get(f"/api/coach/history?session_id={SESSION}", headers=h).json()
    assert [m["role"] for m in hist] == ["user", "coach"]


def test_retry_prompt_contains_the_question_once(coach):
    server, c, h, gem, uid = coach
    gem.respond = lambda p: (503, {"error": {}})
    _ask(c, h, text="UNIQUE QUESTION")
    gem.respond = lambda p: gem.text("ok")
    _ask(c, h, text="UNIQUE QUESTION")
    assert gem.prompt().count("UNIQUE QUESTION") == 1


def test_replay_works_even_when_the_allowance_is_used_up(limited):
    server, c, h, gem, uid = limited
    for i in range(5):
        assert _ask(c, h, rid=f"req-{i:04d}-xyz").status_code == 200
    assert _ask(c, h, rid="req-new-question").status_code == 429
    r = _ask(c, h, rid="req-0002-xyz")                 # an answered question: replayed, not refused
    assert r.status_code == 200 and r.json()["replayed"] is True
    assert len(gem.calls) == 5


def test_requests_without_an_id_are_independent(coach):
    server, c, h, gem, uid = coach
    _ask(c, h, rid=None)
    _ask(c, h, rid=None)
    assert len(gem.calls) == 2
    assert [m["role"] for m in _docs(server, uid)] == ["user", "coach", "user", "coach"]


@pytest.mark.parametrize("bad", ["short", "x" * 65, "has space!", "../../etc", ""])
def test_malformed_request_id_is_rejected(coach, bad):
    server, c, h, gem, uid = coach
    assert _ask(c, h, rid=bad).status_code == 422
    assert gem.calls == []


def test_another_users_request_id_never_replays_their_answer(coach):
    server, c, h, gem, uid = coach
    gem.respond = lambda p: gem.text("PRIVATE ANSWER FOR USER A")
    _ask(c, h)
    tok = c.post("/api/auth/register", json={"name": "B", "email": "b.fictional@example.com", "password": PW}).json()["token"]
    c.cookies.clear()
    gem.respond = lambda p: gem.text("answer for B")
    r = _ask(c, {"Authorization": f"Bearer {tok}"}).json()       # same request_id, other user
    assert r == {"reply": "answer for B", "actions": []}
    assert len(gem.calls) == 2


def test_concurrent_duplicate_is_refused_while_the_first_is_answered(motor_limits, monkeypatch):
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
                return httpx.Response(200, json=FakeGemini.text("the one answer"), request=httpx.Request("POST", url))

        async with RealAsyncClient(transport=httpx.ASGITransport(app=server.app), base_url="http://test") as ac:
            tok = (await ac.post("/api/auth/register", json={"name": "D", "email": "dup.fictional@example.com",
                                                              "password": PW})).json()["token"]
            ac.cookies.clear()
            h = {"Authorization": f"Bearer {tok}"}
            monkeypatch.setattr(server.httpx, "AsyncClient", Holding)
            body = {"session_id": "s1", "text": "q", "request_id": RID}
            first = asyncio.create_task(ac.post("/api/coach/chat", json=body, headers=h))
            for _ in range(20_000):
                if state["entered"]:
                    break
                await asyncio.sleep(0)
            dup = await ac.post("/api/coach/chat", json=body, headers=h)      # browser retry while running
            release.set()
            done = await first
            replay = await ac.post("/api/coach/chat", json=body, headers=h)   # retry after it finished
            return dup, done, replay

    dup, done, replay = asyncio.run(main())
    assert dup.status_code == 409 and "still being answered" in dup.json()["detail"]
    assert done.json() == {"reply": "the one answer", "actions": []}
    assert replay.json() == {"reply": "the one answer", "actions": [], "replayed": True}
    assert state["entered"] == 1
    assert server._coach_active == set() and server._coach_inflight == {}


# ---------- persistence races around the request deadline ----------
import time  # noqa: E402

import mongomock_motor  # noqa: E402
from pymongo.errors import DuplicateKeyError  # noqa: E402


def _slow_success_save(monkeypatch, delay):
    """Make the success write of a coach reply take `delay` seconds (a slow database)."""
    real = mongomock_motor.AsyncMongoMockCollection.update_one

    async def update_one(self, flt, update, *a, **k):
        if self.name == "coach_messages" and flt.get("role") == "coach" and "$unset" in update:
            await asyncio.sleep(delay)
        return await real(self, flt, update, *a, **k)

    monkeypatch.setattr(mongomock_motor.AsyncMongoMockCollection, "update_one", update_one)


def _coach_docs(server, uid):
    return _docs(server, uid, role="coach")


def test_save_finishing_just_after_the_deadline_returns_the_real_answer(limited, monkeypatch):
    server, c, h, gem, uid = limited
    monkeypatch.setattr(server, "COACH_REQUEST_TIMEOUT", 2.0)
    monkeypatch.setattr(server, "COACH_SAVE_RESERVE", 0.8)
    _slow_success_save(monkeypatch, 2.3)                 # ends ~0.3 s after the deadline
    r = _ask(c, h).json()
    assert r == {"reply": "Here is my answer.", "actions": []}
    docs = _coach_docs(server, uid)
    assert [(d["text"], d.get("error")) for d in docs] == [("Here is my answer.", None)]
    assert _counted(server, uid) == 1
    assert server._coach_active == set() and server._coach_inflight == {}


def test_save_finishing_after_the_response_leaves_one_success_and_no_timeout_record(limited, monkeypatch):
    server, c, h, gem, uid = limited
    monkeypatch.setattr(server, "COACH_REQUEST_TIMEOUT", 2.0)
    monkeypatch.setattr(server, "COACH_SAVE_RESERVE", 0.5)
    _slow_success_save(monkeypatch, 4.0)
    t0 = time.monotonic()
    r = _ask(c, h).json()
    assert r["error"] == "timeout" and time.monotonic() - t0 < 3.5
    # The save is still running: the question stays in progress and keeps its allowance slot.
    assert (uid, RID) in server._coach_active
    assert sum(server._coach_inflight.values()) == 1
    assert _ask(c, h).status_code == 409                # a resend now can't start a second answer
    for _ in range(80):                                  # wait for the late save to land
        if not server._coach_active:
            break
        time.sleep(0.1)
    assert server._coach_active == set() and server._coach_inflight == {}
    docs = _coach_docs(server, uid)
    assert [(d["text"], d.get("error")) for d in docs] == [("Here is my answer.", None)]   # no timeout record
    replay = _ask(c, h).json()                           # Try again: the saved answer, no new Gemini call
    assert replay == {"reply": "Here is my answer.", "actions": [], "replayed": True}
    assert len(gem.calls) == 1
    assert _counted(server, uid) == 1


def test_timeout_before_any_answer_records_a_timeout_and_allows_a_real_retry(limited, monkeypatch):
    server, c, h, gem, uid = limited
    real_snapshot = server._coach_snapshot
    monkeypatch.setattr(server, "COACH_REQUEST_TIMEOUT", 0.5)

    async def slow_snapshot(user):
        await asyncio.sleep(30)

    monkeypatch.setattr(server, "_coach_snapshot", slow_snapshot)
    assert _ask(c, h).json()["error"] == "timeout"
    assert [d.get("error") for d in _coach_docs(server, uid)] == ["timeout"]
    assert server._coach_active == set()
    monkeypatch.setattr(server, "COACH_REQUEST_TIMEOUT", 105.0)
    monkeypatch.setattr(server, "_coach_snapshot", real_snapshot)
    assert _ask(c, h).json() == {"reply": "Here is my answer.", "actions": []}
    assert [(d["text"], d.get("error")) for d in _coach_docs(server, uid)] == [("Here is my answer.", None)]


def _save(server, uid, reply, error=None, rid=RID):
    body = server.CoachMsgIn(session_id=SESSION, text="q", request_id=rid)
    return asyncio.run(server._coach_save_reply(body, {"id": uid}, rid, reply, [], error))


@pytest.mark.parametrize("order, final", [
    ([("ANSWER", None), ("late timeout", "timeout")], ("ANSWER", None)),        # failure lands late
    ([("early timeout", "timeout"), ("ANSWER", None)], ("ANSWER", None)),       # success lands late
    ([("first fail", "unavailable"), ("second fail", "timeout")], ("second fail", "timeout")),
    ([("ANSWER", None), ("ANSWER 2", None)], ("ANSWER 2", None)),
])
def test_writes_in_any_order_leave_exactly_one_consistent_record(coach, order, final):
    server, c, h, gem, uid = coach
    for reply, error in order:
        _save(server, uid, reply, error)
    docs = _coach_docs(server, uid)
    assert [(d["text"], d.get("error")) for d in docs] == [final]


def test_a_racing_duplicate_insert_is_retried_as_an_update(coach, monkeypatch):
    server, c, h, gem, uid = coach
    real = mongomock_motor.AsyncMongoMockCollection.update_one
    calls = {"n": 0}

    async def update_one(self, *a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            await real(self, *a, **k)                    # the "other process" creates the record...
            raise DuplicateKeyError("E11000")            # ...and this upsert loses the race
        return await real(self, *a, **k)

    monkeypatch.setattr(mongomock_motor.AsyncMongoMockCollection, "update_one", update_one)
    _save(server, uid, "ANSWER")
    assert calls["n"] == 2
    assert [(d["text"], d.get("error")) for d in _coach_docs(server, uid)] == [("ANSWER", None)]


def test_the_unique_partial_index_exists(coach):
    server, c, h, gem, uid = coach
    info = asyncio.run(server.db.coach_messages.index_information())["coach_request_once"]
    assert info["unique"] is True
    assert info["key"] == [("user_id", 1), ("request_id", 1), ("role", 1)]
    assert info["partialFilterExpression"] == {"request_id": {"$exists": True}}
    # legacy records without request_id are unaffected
    asyncio.run(server.db.coach_messages.insert_many([
        {"user_id": uid, "role": "coach", "text": "old 1"}, {"user_id": uid, "role": "coach", "text": "old 2"}]))


def test_failure_write_without_the_index_still_never_adds_a_record_next_to_a_success(coach):
    server, c, h, gem, uid = coach
    asyncio.run(server.db.coach_messages.drop_index("coach_request_once"))
    _save(server, uid, "ANSWER")
    _save(server, uid, "late timeout", "timeout")
    assert [(d["text"], d.get("error")) for d in _coach_docs(server, uid)] == [("ANSWER", None)]


# ---------- truncated (MAX_TOKENS) replies ----------

def test_truncated_reply_is_uncounted_retryable_and_replaced_by_the_full_answer(limited):
    server, c, h, gem, uid = limited
    gem.respond = lambda p: gem.text('Your surplus is ₹36,000 and\nACTIONS: [{"label": "Go", "route": "/app/goals"}]',
                                     finishReason="MAX_TOKENS")
    r = _ask(c, h).json()
    assert r["error"] == "truncated" and r["actions"] == []
    assert r["reply"].startswith("Your surplus is ₹36,000 and") and "tap Try again" in r["reply"]
    assert _counted(server, uid) == 0
    gem.respond = lambda p: gem.text("Your surplus is ₹36,000 and your savings rate is 60%.\nACTIONS: []")
    assert _ask(c, h).json() == {"reply": "Your surplus is ₹36,000 and your savings rate is 60%.", "actions": []}
    assert [(d["text"], d.get("error")) for d in _coach_docs(server, uid)] == [
        ("Your surplus is ₹36,000 and your savings rate is 60%.", None)]
    assert _counted(server, uid) == 1


def test_truncated_reply_is_not_sent_back_to_gemini(coach):
    server, c, h, gem, uid = coach
    gem.respond = lambda p: gem.text("HALF AN ANSWER", finishReason="MAX_TOKENS")
    _ask(c, h, rid="req-trunc-0001")
    gem.respond = lambda p: gem.text("ok")
    _ask(c, h, rid="req-next-00001", text="next question")
    assert "HALF AN ANSWER" not in gem.prompt()


def test_truncated_reply_with_only_actions_uses_the_plain_message(coach):
    server, c, h, gem, uid = coach
    gem.respond = lambda p: gem.text('ACTIONS: [{"label": "Pa', finishReason="MAX_TOKENS")
    assert _ask(c, h).json() == {"reply": server.COACH_ERROR_REPLIES["truncated"], "actions": [], "error": "truncated"}
