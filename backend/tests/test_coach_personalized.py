"""Offline tests for personalized AI Coach answers: the per-user financial snapshot sent to Gemini,
missing/zero/invalid data, Mongo failures, user isolation, and the Gemini retry/classification rules.

No network and no real database: in-memory Mongo (mongomock-motor), a fake Gemini, fictional users
and fictional amounts.
    cd backend && python -m pytest tests/test_coach_personalized.py -q
"""
import asyncio
import math
import re

import httpx
import pytest

pytest.importorskip("mongomock_motor")
import mongomock_motor  # noqa: E402

from test_coach_reliability import FakeGemini, SESSION, _chat, coach, motor_limits  # noqa: E402,F401

QUESTION = "Analyze my actual financial numbers and tell me my current financial condition"


def _snapshot(prompt):
    return prompt.split("CONVERSATION:\n", 1)[0]


def _ym(server):
    return server.now_utc().strftime("%Y-%m")


def _seed_finances(server, uid, *, income=True, expenses=True):
    ym = _ym(server)
    d = f"{ym}-01"
    docs = []
    if income:
        docs.append({"id": f"i-{uid}", "user_id": uid, "description": "Salary", "amount": 60000.0,
                     "type": "income", "category": "Income", "date": d})
    if expenses:
        docs += [
            {"id": f"e1-{uid}", "user_id": uid, "description": "Rent", "amount": 18000.0, "type": "expense", "category": "Rent", "date": d},
            {"id": f"e2-{uid}", "user_id": uid, "description": "Groceries", "amount": 6000.0, "type": "expense", "category": "Food", "date": d},
        ]
    run = asyncio.run
    if docs:
        run(server.db.expenses.insert_many(docs))
    run(server.db.budgets.insert_one({"user_id": uid, "category": "Food", "monthly_limit": 5000.0}))
    run(server.db.debts.insert_one({"id": f"d-{uid}", "user_id": uid, "name": "Card A", "balance": 45000.0,
                                    "apr": 36.0, "min_payment": 3000.0}))
    run(server.db.goals.insert_one({"id": f"g-{uid}", "user_id": uid, "title": "Emergency fund", "target_amount": 100000.0,
                                    "saved_amount": 25000.0, "target_date": "2027-12-31", "created_at": server.now_iso()}))
    run(server.db.recurring.insert_one({"id": f"r-{uid}", "user_id": uid, "name": "Phone plan", "amount": 500.0,
                                        "category": "Bills", "frequency": "monthly", "next_due": "2099-01-01", "active": True}))
    run(server.db.sips.insert_one({"id": f"s-{uid}", "user_id": uid, "name": "Index SIP", "monthly_amount": 2000.0,
                                   "start_date": "2026-01-01", "expected_return": 12, "active": True}))


def _register(c, name, email):
    tok = c.post("/api/auth/register", json={"name": name, "email": email, "password": "Passw0rd!x"}).json()["token"]
    c.cookies.clear()
    h = {"Authorization": f"Bearer {tok}"}
    return h, c.get("/api/auth/me", headers=h).json()["id"]


# ---------- 1-2: general and personalized questions ----------

def test_general_question_gets_a_reply(coach):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: gem.text("A SIP is a fixed monthly investment into a fund.\nACTIONS: []")
    assert _chat(c, h, "What is SIP?").json() == {"reply": "A SIP is a fixed monthly investment into a fund.", "actions": []}


def test_personalized_question_sends_the_users_real_figures(coach):
    server, c, h, gem, uid = coach
    _seed_finances(server, uid)
    gem.respond = lambda p: gem.text('Surplus ₹36,000.\nACTIONS: [{"label": "Pay Card A", "route": "/app/debts"}]')
    r = _chat(c, h, QUESTION).json()
    assert r == {"reply": "Surplus ₹36,000.", "actions": [{"label": "Pay Card A", "route": "/app/debts"}]}
    snap = _snapshot(gem.prompt())
    assert "income ₹60,000 (1 entries)" in snap
    assert "spending ₹24,000 (2 entries)" in snap
    assert "Surplus ₹36,000; cash-flow savings rate 60% (surplus ÷ income)" in snap
    assert "Food ₹6,000 of ₹5,000 (120%, OVER)" in snap
    assert "Card A ₹45,000 at 36% APR, min payment/EMI ₹3,000/month" in snap
    assert "EMI burden: ₹3,000 is 5% of this month's recorded income" in snap
    assert "Emergency fund ₹25,000 of ₹1,00,000 (25%), target 2027-12-31" in snap
    assert "Phone plan ₹500/monthly" in snap
    assert "1 active SIPs totalling ₹2,000/month" in snap
    assert "Nugvio Health Score (calculated by the app" in snap
    assert "UNAVAILABLE" not in snap and "NOT RECORDED" not in snap


def test_thinking_is_capped_and_output_budget_raised(coach):
    server, c, h, gem, _ = coach
    _chat(c, h, QUESTION)
    gen = gem.calls[-1]["generationConfig"]
    assert gen["thinkingConfig"] == {"thinkingLevel": "low"}
    assert gen["maxOutputTokens"] >= 2048


# ---------- 3-7: missing, zero and invalid data ----------

def test_no_financial_records(coach):
    server, c, h, gem, _ = coach
    r = _chat(c, h, QUESTION).json()
    assert r["reply"] == "Here is my answer."
    snap = _snapshot(gem.prompt())
    assert "income NOT RECORDED" in snap
    assert "spending NOT RECORDED (no expenses ever logged)" in snap
    assert "Surplus and cash-flow savings rate CANNOT BE CALCULATED" in snap
    for none in ("Budgets: none set.", "Debts/EMIs: none recorded", "Savings goals: none set.", "Investments: none recorded."):
        assert none in snap
    assert "₹0 (" not in snap                      # never shows missing income/spend as ₹0


def test_missing_income(coach):
    server, c, h, gem, uid = coach
    _seed_finances(server, uid, income=False)
    _chat(c, h, QUESTION)
    snap = _snapshot(gem.prompt())
    assert "income NOT RECORDED, spending ₹24,000" in snap
    assert "Surplus and cash-flow savings rate CANNOT BE CALCULATED (no income recorded)" in snap
    assert "EMI-to-income ratio: CANNOT BE CALCULATED" in snap


def test_missing_expenses(coach):
    server, c, h, gem, uid = coach
    _seed_finances(server, uid, expenses=False)
    _chat(c, h, QUESTION)
    snap = _snapshot(gem.prompt())
    assert "income ₹60,000 (1 entries), spending NOT RECORDED (no expenses ever logged)" in snap
    assert "Food ₹0 of ₹5,000 (0%)" in snap


def test_zero_income_is_not_divided_by(coach):
    server, c, h, gem, uid = coach
    asyncio.run(server.db.expenses.insert_one({"id": "z", "user_id": uid, "amount": 0.0, "type": "income",
                                               "date": f"{_ym(server)}-02", "description": "legacy"}))
    _chat(c, h, QUESTION)
    snap = _snapshot(gem.prompt())
    assert "income ₹0 (1 entries)" in snap
    assert "savings rate CANNOT BE CALCULATED (income is ₹0)" in snap


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_legacy_non_finite_values_are_left_out_not_fatal(coach, bad):
    server, c, h, gem, uid = coach
    _seed_finances(server, uid)
    ym = _ym(server)
    asyncio.run(server.db.expenses.insert_one({"id": "bad", "user_id": uid, "amount": bad, "type": "expense",
                                               "category": "Food", "date": f"{ym}-03", "description": "legacy"}))
    asyncio.run(server.db.holdings.insert_one({"id": "h", "user_id": uid, "name": "Legacy", "kind": "MF",
                                               "units": bad, "avg_price": 10.0, "current_price": 10.0}))
    r = _chat(c, h, QUESTION)
    assert r.status_code == 200 and r.json()["reply"] == "Here is my answer."
    snap = _snapshot(gem.prompt())
    assert "spending ₹24,000 (2 entries)" in snap            # cash flow still computed from valid entries
    assert "Investments: UNAVAILABLE" in snap                # whole-section helper refused the bad holding
    assert "stored entries had invalid amounts and were left out" in snap
    assert not re.search(r"\b(nan|inf|infinity)\b", snap, re.I)


def test_decimal128_amounts_are_read(coach):
    bson = pytest.importorskip("bson")
    server, c, h, gem, uid = coach
    asyncio.run(server.db.expenses.insert_one({"id": "d", "user_id": uid, "amount": bson.Decimal128("1500.50"),
                                               "type": "income", "date": f"{_ym(server)}-04"}))
    _chat(c, h, QUESTION)
    assert "income ₹1,500 (1 entries)" in _snapshot(gem.prompt()) or "income ₹1,501 (1 entries)" in _snapshot(gem.prompt())


# ---------- 8-9: authentication and Mongo failure ----------

def test_invalid_token_is_rejected_before_any_ai_call(coach):
    server, c, h, gem, _ = coach
    r = c.post("/api/coach/chat", json={"session_id": SESSION, "text": QUESTION}, headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401
    assert gem.calls == []


def test_one_failing_collection_marks_only_its_section_unavailable(coach, monkeypatch, caplog):
    server, c, h, gem, uid = coach
    _seed_finances(server, uid)
    real_find = mongomock_motor.AsyncMongoMockCollection.find

    def find(self, *a, **k):
        if self.name == "debts":
            raise RuntimeError("SECRET-DB-DETAIL")
        return real_find(self, *a, **k)

    monkeypatch.setattr(mongomock_motor.AsyncMongoMockCollection, "find", find)
    r = _chat(c, h, QUESTION)
    assert r.status_code == 200 and r.json()["reply"] == "Here is my answer."
    snap = _snapshot(gem.prompt())
    assert "Debts/EMIs: UNAVAILABLE" in snap
    assert "income ₹60,000" in snap                          # other sections intact
    assert "Debts/EMIs section unavailable (RuntimeError)" in caplog.text
    assert "SECRET-DB-DETAIL" not in caplog.text


def test_snapshot_failure_tells_gemini_not_to_guess(coach, monkeypatch):
    server, c, h, gem, _ = coach

    async def boom(user):
        raise RuntimeError("down")

    monkeypatch.setattr(server, "_coach_snapshot", boom)
    assert _chat(c, h, QUESTION).json()["reply"] == "Here is my answer."
    assert "SNAPSHOT OF THIS USER: UNAVAILABLE right now. Do not guess" in gem.prompt()


def test_financial_data_never_leaks_between_users(coach):
    server, c, h, gem, uid = coach
    _seed_finances(server, uid)
    h2, uid2 = _register(c, "Second Fictional", "second.fictional@example.com")
    asyncio.run(server.db.expenses.insert_one({"id": "o", "user_id": uid2, "amount": 777.0, "type": "income",
                                               "date": f"{_ym(server)}-05", "description": "x"}))
    _chat(c, h2, QUESTION)
    snap2 = _snapshot(gem.prompt())
    assert "income ₹777 (1 entries)" in snap2
    for other in ("60,000", "45,000", "Card A", "Phone plan", "Index", "25,000"):
        assert other not in snap2
    _chat(c, h, QUESTION)
    assert "777" not in _snapshot(gem.prompt())


def test_financial_figures_are_not_logged(coach, caplog):
    server, c, h, gem, uid = coach
    _seed_finances(server, uid)
    gem.respond = lambda p: (500, {"error": {}})
    _chat(c, h, QUESTION)
    for s in ("60,000", "60000", "Card A", "45,000", QUESTION):
        assert s not in caplog.text


# ---------- 10-16: Gemini outcomes ----------

def test_transient_failure_then_success_is_retried(coach):
    server, c, h, gem, _ = coach
    outs = iter([(503, {"error": {"status": "UNAVAILABLE"}}), httpx.ReadTimeout("t"), gem.text("Recovered.\nACTIONS: []")])
    gem.respond = lambda p: next(outs)
    assert _chat(c, h, QUESTION).json() == {"reply": "Recovered.", "actions": []}
    assert len(gem.calls) == 3 and gem.sleeps == [1.0, 2.0]


def test_429_retry_after_is_honoured_within_bounds(coach, monkeypatch):
    server, c, h, gem, _ = coach
    outs = iter([429, 200])
    original = gem.client_class()

    class Client(original):
        async def post(self, url, headers=None, json=None):
            gem.calls.append(json)
            if next(outs) == 429:
                return httpx.Response(429, json={"error": {}}, headers={"retry-after": "4"}, request=httpx.Request("POST", url))
            return httpx.Response(200, json=gem.text("ok"), request=httpx.Request("POST", url))

    monkeypatch.setattr(server.httpx, "AsyncClient", Client)
    assert _chat(c, h, QUESTION).json()["reply"] == "ok"
    assert gem.sleeps == [4.0]


def test_400_about_thinking_retries_once_without_it_then_stops(coach):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: (400, {"error": {"status": "INVALID_ARGUMENT",
                                             "message": "Thinking level is not supported for this model."}})
    r = _chat(c, h, QUESTION).json()
    assert r["error"] == "bad_request"
    assert len(gem.calls) == 2
    assert "thinkingConfig" in gem.calls[0]["generationConfig"]
    assert "thinkingConfig" not in gem.calls[1]["generationConfig"]
    assert gem.sleeps == []


def test_400_without_thinking_is_not_retried(coach, monkeypatch):
    server, c, h, gem, _ = coach
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "off")
    gem.respond = lambda p: (400, {"error": {}})
    assert _chat(c, h, QUESTION).json()["error"] == "bad_request"
    assert len(gem.calls) == 1


def test_model_is_configurable(coach, monkeypatch):
    server, c, h, gem, _ = coach
    urls = []
    original = gem.client_class()

    class Client(original):
        async def post(self, url, headers=None, json=None):
            urls.append(url)
            return await super().post(url, headers=headers, json=json)

    monkeypatch.setattr(server.httpx, "AsyncClient", Client)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test-model")
    _chat(c, h, "hi")
    assert urls == ["https://generativelanguage.googleapis.com/v1beta/models/gemini-test-model:generateContent"]


def test_retries_stop_at_the_deadline(coach, monkeypatch):
    server, c, h, gem, _ = coach
    # Gemini gets 14 - 5 (save reserve) = 9 s: too short for a 1 s backoff + a 10 s attempt.
    monkeypatch.setattr(server, "COACH_REQUEST_TIMEOUT", 14.0)
    gem.respond = lambda p: (503, {"error": {}})
    assert _chat(c, h, QUESTION).json()["error"] == "unavailable"
    assert len(gem.calls) == 1


def test_partial_max_tokens_reply_is_marked_incomplete(coach):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: gem.text("Your surplus is ₹36,000 and", finishReason="MAX_TOKENS")
    assert _chat(c, h, QUESTION).json() == {
        "reply": "Your surplus is ₹36,000 and\n\n" + server.COACH_ERROR_REPLIES["truncated_partial"],
        "actions": [], "error": "truncated"}


def test_thought_parts_are_not_shown(coach):
    server, c, h, gem, _ = coach
    gem.respond = lambda p: {"candidates": [{"content": {"parts": [
        {"text": "internal reasoning", "thought": True}, {"text": "Final answer.\nACTIONS: []"}]}}]}
    assert _chat(c, h, QUESTION).json()["reply"] == "Final answer."


# ---------- 19: history ----------

def test_error_replies_are_kept_in_history_but_not_sent_to_gemini(coach):
    server, c, h, gem, uid = coach
    asyncio.run(server.db.coach_messages.insert_one({    # a legacy, untagged failure reply
        "id": "legacy", "user_id": uid, "session_id": SESSION, "role": "coach",
        "text": server.COACH_OFFLINE, "at": "2026-01-01T00:00:00+00:00"}))
    gem.respond = lambda p: (500, {"error": {}})
    _chat(c, h, "first question")
    gem.respond = lambda p: gem.text("Answer two.\nACTIONS: []")
    _chat(c, h, "second question")
    convo = gem.prompt().split("CONVERSATION:\n", 1)[1]
    assert "USER: first question" in convo and "USER: second question" in convo
    assert server.COACH_OFFLINE not in convo
    hist = c.get(f"/api/coach/history?session_id={SESSION}", headers=h).json()
    assert [(m["role"], m.get("error")) for m in hist] == [
        ("coach", None), ("user", None), ("coach", "unavailable"), ("user", None), ("coach", None)]
    assert hist[-1]["text"] == "Answer two."
