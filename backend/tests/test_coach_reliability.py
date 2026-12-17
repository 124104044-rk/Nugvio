"""Offline tests for AI Coach reliability: prompt history window, /coach/history window,
ACTIONS parsing, and Gemini failure handling.

No network and no real database: an in-memory Mongo (mongomock-motor), a fake Gemini, and
fictional users.
    cd backend && python -m pytest tests/test_coach_reliability.py -q

mongomock-motor's cursor.to_list() ignores its `length` argument and returns every document,
which hid the history bug. The `motor_limits` fixture restores the real driver's contract
(motor 3.3.1, see requirements.txt: `to_list(length)` returns at most `length` documents), and
test_driver_shim_reproduces_the_original_bug proves the shim exposes the old behaviour.
"""
import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest

pytest.importorskip("mongomock_motor")
import mongomock_motor  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from test_auth_startup import ORIGIN, _load_server  # noqa: E402

FALLBACK = "I'm here — ask me anything about money."
OFFLINE = "My brain is offline for a moment. Please try again in a bit."
FAKE_KEY = "fake-gemini-key-not-real-123"
SESSION = "s-test"


@pytest.fixture()
def motor_limits(monkeypatch):
    original = mongomock_motor.AsyncCursor.to_list

    async def to_list(self, length=None, *args, **kwargs):
        docs = await original(self)
        return docs if length is None else docs[:length]

    monkeypatch.setattr(mongomock_motor.AsyncCursor, "to_list", to_list)


class FakeGemini:
    """Stands in for httpx.AsyncClient inside server.py; records every request payload."""

    def __init__(self):
        self.calls = []
        self.respond = lambda payload: self.text("Here is my answer.\nACTIONS: []")

    @staticmethod
    def text(t, **cand):
        return {"candidates": [{"content": {"parts": [{"text": t}]}, **cand}]}

    def client_class(self):
        fake = self

        class Client:
            def __init__(self, *a, **k):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def post(self, url, headers=None, json=None):
                fake.calls.append(json)
                out = fake.respond(json)
                if isinstance(out, Exception):
                    raise out
                status, body = out if isinstance(out, tuple) else (200, out)
                return httpx.Response(status, json=body, request=httpx.Request("POST", url))

        return Client

    def prompt(self, i=-1):
        return self.calls[i]["contents"][0]["parts"][0]["text"]


@pytest.fixture()
def coach(motor_limits, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    server = _load_server(ORIGIN)
    gem = FakeGemini()
    monkeypatch.setattr(server.httpx, "AsyncClient", gem.client_class())
    with TestClient(server.app) as c:
        tok = c.post("/api/auth/register", json={
            "name": "Fictional Tester", "email": "fictional.tester@example.com", "password": "Passw0rd!x",
        }).json()["token"]
        c.cookies.clear()
        uid = c.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()["id"]
        yield server, c, {"Authorization": f"Bearer {tok}"}, gem, uid


def _seed(server, uid, n, session=SESSION):
    """Store n alternating user/coach messages with strictly increasing `at` (now_iso format)."""
    start = datetime.now(timezone.utc) - timedelta(days=1)
    docs = [{
        "id": f"m{i}", "user_id": uid, "session_id": session,
        "role": "user" if i % 2 == 0 else "coach", "text": f"MSG-{i:03d}",
        "at": (start + timedelta(seconds=i)).isoformat(),
    } for i in range(n)]
    asyncio.run(server.db.coach_messages.insert_many(docs))
    return [d["text"] for d in docs]


def _convo_lines(prompt):
    return [ln for ln in prompt.split("CONVERSATION:\n", 1)[1].split("\n\n")[0].splitlines() if ln]


def _chat(c, h, text, session=SESSION):
    return c.post("/api/coach/chat", json={"session_id": session, "text": text}, headers=h)


# ---------- prompt history window ----------

def test_driver_shim_reproduces_the_original_bug(coach):
    """Guard: with real driver limits, the OLD query (oldest 20, then last 8) loses new messages."""
    server, _, _, _, uid = coach
    texts = _seed(server, uid, 30)
    old = asyncio.run(server.db.coach_messages.find(
        {"user_id": uid, "session_id": SESSION}, {"_id": 0}).sort("at", 1).to_list(20))
    assert [m["text"] for m in old[-8:]] == texts[12:20]  # newest message (MSG-029) missing


def test_prompt_has_newest_8_in_order_after_30_messages(coach):
    server, c, h, gem, uid = coach
    texts = _seed(server, uid, 30)
    r = _chat(c, h, "LATEST QUESTION?")
    assert r.status_code == 200
    lines = _convo_lines(gem.prompt())
    expected = texts[-7:] + ["LATEST QUESTION?"]
    assert [ln.split(": ", 1)[1] for ln in lines] == expected
    assert lines[-1] == "USER: LATEST QUESTION?"


def test_latest_question_included_on_every_turn_past_20_messages(coach):
    server, c, h, gem, uid = coach
    for i in range(14):  # 28 stored messages by the end
        _chat(c, h, f"QUESTION-{i:02d}")
        assert _convo_lines(gem.prompt())[-1] == f"USER: QUESTION-{i:02d}"


def test_prompt_with_fewer_than_8_messages(coach):
    server, c, h, gem, uid = coach
    texts = _seed(server, uid, 3)
    _chat(c, h, "SHORT CONVO?")
    assert [ln.split(": ", 1)[1] for ln in _convo_lines(gem.prompt())] == texts + ["SHORT CONVO?"]


def test_prompt_only_uses_this_users_session(coach):
    server, c, h, gem, uid = coach
    _seed(server, uid, 5, session="other-session")
    _seed(server, "someone-else", 5)
    _chat(c, h, "ONLY ME")
    assert _convo_lines(gem.prompt()) == ["USER: ONLY ME"]


# ---------- /coach/history window ----------

def test_history_returns_newest_200_in_chronological_order(coach):
    server, c, h, _, uid = coach
    texts = _seed(server, uid, 250)
    msgs = c.get(f"/api/coach/history?session_id={SESSION}", headers=h).json()
    assert [m["text"] for m in msgs] == texts[-200:]
    assert set(msgs[0]) == {"id", "user_id", "session_id", "role", "text", "at"}  # format unchanged


def test_history_with_fewer_than_200(coach):
    server, c, h, _, uid = coach
    texts = _seed(server, uid, 5)
    assert [m["text"] for m in c.get(f"/api/coach/history?session_id={SESSION}", headers=h).json()] == texts


# ---------- ACTIONS parsing ----------

@pytest.mark.parametrize("raw, text, actions", [
    ('Pay it down.\nACTIONS: [{"label": "Pay ₹2,000 extra", "route": "/app/debts"}]',
     "Pay it down.", [{"label": "Pay ₹2,000 extra", "route": "/app/debts"}]),
    ('Fine.\nACTIONS: [{"label": "Hack", "route": "https://evil.example"}, {"route": "/app/goals"}]',
     "Fine.", []),                                                       # disallowed route / no label
    ("Save more.\nACTIONS: []", "Save more.", []),                      # valid, empty
    ('Save more.\nACTIONS: [{"label": "x", "route": }]', "Save more.", []),   # malformed JSON
    ('Save more.\nACTIONS: [{"label": "Pay ₹2,0', "Save more.", []),        # truncated (no closing ])
    ("Save more.\nACTIONS:", "Save more.", []),                         # marker with no content
    ("Save more.\n```\nACTIONS: [", "Save more.", []),                  # truncated inside a code fence
    ("Just a normal answer with no buttons.", "Just a normal answer with no buttons.", []),
])
def test_parse_coach_actions(coach, raw, text, actions):
    server = coach[0]
    assert server._parse_coach_actions(raw) == (text, actions)


def test_truncated_actions_never_reach_the_user(coach):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: gem.text('Cut that spend.\nACTIONS: [{"label": "Pay', finishReason="MAX_TOKENS")
    r = _chat(c, h, "help").json()
    assert r == {"reply": "Cut that spend.", "actions": []}


def test_actions_only_reply_falls_back(coach):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: gem.text('ACTIONS: [{"label": "Go", "route": "/app/goals"}]')
    assert _chat(c, h, "help").json() == {"reply": FALLBACK, "actions": []}


# ---------- Gemini failures and diagnostics ----------

def test_missing_key_uses_fallback_and_logs_name_only(coach, monkeypatch, caplog):
    server, c, h, gem, _ = coach
    monkeypatch.setenv("GEMINI_API_KEY", "  ")
    r = _chat(c, h, "hello there")
    assert r.json() == {"reply": FALLBACK, "actions": []}
    assert gem.calls == []
    assert "GEMINI_API_KEY is not set" in caplog.text


@pytest.mark.parametrize("body", [
    {"candidates": [{"content": {"role": "model"}, "finishReason": "MAX_TOKENS"}]},  # no parts
    {"promptFeedback": {"blockReason": "SAFETY"}},                                  # no candidates
    {"candidates": [{"content": {"parts": [{"text": "   "}]}}]},                    # blank text
])
def test_empty_gemini_response_uses_fallback_and_logs_reason(coach, caplog, body):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: body
    assert _chat(c, h, "PRIVATE QUESTION TEXT").json() == {"reply": FALLBACK, "actions": []}
    assert "Gemini returned no text" in caplog.text
    assert "PRIVATE QUESTION TEXT" not in caplog.text


@pytest.mark.parametrize("failure", [
    httpx.ReadTimeout("timed out"),
    httpx.ConnectError("unreachable"),
    (401, {"error": {"message": "API key not valid"}}),
    (404, {"error": {"message": "model not found"}}),
    (429, {"error": {"message": "quota exceeded"}}),
    (500, {"error": {}}),
    (200, ["not", "an", "object"]),
    (200, {"candidates": []}),
])
def test_gemini_failures_use_offline_reply_without_leaking(coach, caplog, failure):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: failure
    r = _chat(c, h, "PRIVATE QUESTION TEXT")
    assert r.status_code == 200
    assert r.json() == {"reply": OFFLINE, "actions": []}
    assert "Coach Gemini failed" in caplog.text
    for secret in (FAKE_KEY, "PRIVATE QUESTION TEXT", "fictional.tester@example.com", "Fictional Tester"):
        assert secret not in caplog.text


def test_successful_reply_is_saved_and_returned(coach):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: gem.text('Build an emergency fund.\nACTIONS: [{"label": "Plan it", "route": "/app/emergency"}]')
    r = _chat(c, h, "what first?").json()
    assert r == {"reply": "Build an emergency fund.", "actions": [{"label": "Plan it", "route": "/app/emergency"}]}
    hist = c.get(f"/api/coach/history?session_id={SESSION}", headers=h).json()
    assert [(m["role"], m["text"]) for m in hist] == [("user", "what first?"), ("coach", "Build an emergency fund.")]


def test_no_name_or_email_sent_to_gemini(coach):
    server, c, h, gem, _ = coach
    _chat(c, h, "how am I doing?")
    sent = str(gem.calls[-1])
    assert "Fictional Tester" not in sent and "fictional.tester@example.com" not in sent


def test_user_with_no_financial_data_still_gets_a_reply(coach):
    server, c, h, gem, _ = coach
    assert _chat(c, h, "anything?").json()["reply"] == "Here is my answer."


def test_coach_requires_login(coach):
    server, c, h, gem, _ = coach
    assert c.post("/api/coach/chat", json={"session_id": SESSION, "text": "hi"}).status_code == 401
    assert c.get(f"/api/coach/history?session_id={SESSION}").status_code == 401
    assert gem.calls == []
