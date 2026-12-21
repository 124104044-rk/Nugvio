"""Backend validation hardening (H-1, H-2, M-1).

H-1  NaN/Infinity nested inside `notif_prefs` was stored, then every /auth/me returned 500.
H-2  Huge finite amounts (1e308) were accepted; their sums overflowed to inf and the health
     score, cashflow and investment endpoints returned 500.
M-1  The 422 handler crashed (500) on non-finite values nested in the echoed `input`, and it
     echoed submitted input, including passwords.

Offline only: in-memory Mongo (mongomock-motor), fictional users, no LLM calls (every expense
is created with an explicit category, so AI categorisation never runs).
    cd backend && python -m pytest tests/test_validation_hardening.py -q
"""
import asyncio
import json
import math

import pytest

pytest.importorskip("mongomock_motor")
from fastapi.testclient import TestClient  # noqa: E402

from test_auth_startup import ORIGIN, _load_server  # noqa: E402

MAX = 1_000_000_000          # ₹100 crore / 100 crore units
OVER = 1_000_000_001         # maximum + 1
NON_FINITE = ["Infinity", "-Infinity", "NaN"]
PASSWORD = "Passw0rd!x"


@pytest.fixture()
def env():
    server = _load_server(ORIGIN)
    with TestClient(server.app) as c:
        r = c.post("/api/auth/register", json={
            "name": "Fictional Hardening Tester", "email": "hardening.tester@example.com", "password": PASSWORD})
        body = r.json()
        c.cookies.clear()
        yield server, c, {"Authorization": f"Bearer {body['token']}", "Content-Type": "application/json"}, body["id"]


def _run(coro):
    return asyncio.run(coro)


def _docs(server, coll, uid):
    return _run(getattr(server.db, coll).find({"user_id": uid}, {"_id": 0}).to_list(None))


def _user(server, uid):
    return _run(server.db.users.find_one({"id": uid}, {"_id": 0}))


def _send(c, h, method, path, raw):
    return c.request(method, path, content=raw, headers=h)


def _strict_json(text):
    """Parse a response body, failing on NaN/Infinity literals (they are not valid JSON)."""
    def bad(tok):
        raise AssertionError(f"non-finite literal in response: {tok}")
    return json.loads(text, parse_constant=bad)


def _assert_safe_422(r, *secrets):
    assert r.status_code == 422, (r.status_code, r.text)
    body = _strict_json(r.text)
    assert isinstance(body["detail"], list) and body["detail"]
    for err in body["detail"]:
        assert set(err) <= {"type", "loc", "msg", "ctx"}, err   # never "input" or "url"
        assert err["type"] and err["msg"] and isinstance(err["loc"], list)
    for s in secrets:
        assert s not in r.text
    return body["detail"]


# ---------- create-model bodies: (path, valid body, numeric fields with their limits) ----------
# Each entry: field -> (exact maximum, maximum + 1). Lower bounds already existed on create models.
CREATE = {
    "expense": ("/api/expenses", {"description": "Chai", "amount": 20, "category": "Food"},
                {"amount": (MAX, OVER)}),
    "budget": ("/api/budgets", {"category": "Food", "monthly_limit": 5000},
               {"monthly_limit": (MAX, OVER)}),
    "goal": ("/api/goals", {"title": "Bike", "target_amount": 90000, "target_date": "2027-06-01", "saved_amount": 0},
             {"target_amount": (MAX, OVER), "saved_amount": (MAX, OVER)}),
    "debt": ("/api/debts", {"name": "Card", "balance": 40000, "apr": 36, "min_payment": 2000},
             {"balance": (MAX, OVER), "apr": (200, 200.01), "min_payment": (MAX, OVER)}),
    "recurring": ("/api/recurring", {"name": "Netflix", "amount": 649, "category": "Entertainment",
                                     "frequency": "monthly", "next_due": "2027-01-05"},
                  {"amount": (MAX, OVER)}),
    "holding": ("/api/investments/holdings", {"name": "Index Fund", "kind": "MF", "units": 10,
                                              "avg_price": 100, "current_price": 110},
                {"units": (MAX, OVER), "avg_price": (MAX, OVER), "current_price": (MAX, OVER)}),
    "sip": ("/api/investments/sips", {"name": "Nifty SIP", "monthly_amount": 2500,
                                      "start_date": "2026-01-01", "expected_return": 12},
            {"monthly_amount": (MAX, OVER), "expected_return": (40, 40.01)}),
    "asset": ("/api/assets", {"name": "Savings a/c", "kind": "Bank", "value": 50000},
              {"value": (MAX, OVER)}),
}
COLL = {"expense": "expenses", "budget": "budgets", "goal": "goals", "debt": "debts", "recurring": "recurring",
        "holding": "holdings", "sip": "sips", "asset": "assets"}

CREATE_FIELDS = [(k, f) for k, (_, _, fields) in CREATE.items() for f in fields]
# Tax returns a calculation and stores nothing, so it is checked separately.
TAX = ("/api/tax/estimate", {"annual_income": 1200000, "regime": "old", "deductions_80c": 150000,
                             "hra": 0, "other_deductions": 0})
TAX_FIELDS = ["annual_income", "deductions_80c", "hra", "other_deductions"]


def _raw(body, field, literal):
    """JSON for body with `field` set to a raw token (Infinity/NaN are not producible via json.dumps)."""
    return json.dumps({**body, field: "__V__"}).replace('"__V__"', literal)


# 1. Top-level NaN / +Infinity / -Infinity on every create model, nothing stored.
@pytest.mark.parametrize("bad", NON_FINITE)
@pytest.mark.parametrize("kind,field", CREATE_FIELDS)
def test_create_rejects_non_finite_and_stores_nothing(env, kind, field, bad):
    server, c, h, uid = env
    path, body, _ = CREATE[kind]
    r = _send(c, h, "POST", path, _raw(body, field, bad))
    _assert_safe_422(r)
    assert _docs(server, COLL[kind], uid) == []


@pytest.mark.parametrize("bad", NON_FINITE)
@pytest.mark.parametrize("field", TAX_FIELDS)
def test_tax_rejects_non_finite(env, field, bad):
    _, c, h, _ = env
    _assert_safe_422(_send(c, h, "POST", TAX[0], _raw(TAX[1], field, bad)))


# 5. Exact maximum accepted, maximum + 1 rejected, on every bounded create field.
@pytest.mark.parametrize("kind,field", CREATE_FIELDS)
def test_create_boundaries(env, kind, field):
    server, c, h, uid = env
    path, body, fields = CREATE[kind]
    at_max, over = fields[field]
    r = c.post(path, json={**body, field: over}, headers=h)
    err = _assert_safe_422(r)[0]
    assert err["loc"] == ["body", field] and err["type"] == "less_than_equal"
    assert _docs(server, COLL[kind], uid) == []
    r = c.post(path, json={**body, field: at_max}, headers=h)
    assert r.status_code == 200, r.text
    stored = _docs(server, COLL[kind], uid)
    assert len(stored) == 1 and stored[0][field] == at_max


@pytest.mark.parametrize("field", TAX_FIELDS)
def test_tax_boundaries(env, field):
    _, c, h, _ = env
    assert c.post(TAX[0], json={**TAX[1], field: MAX}, headers=h).status_code == 200
    _assert_safe_422(c.post(TAX[0], json={**TAX[1], field: OVER}, headers=h))


def test_goal_saved_amount_rejects_negative(env):
    server, c, h, uid = env
    path, body, _ = CREATE["goal"]
    _assert_safe_422(c.post(path, json={**body, "saved_amount": -1}, headers=h))
    assert _docs(server, "goals", uid) == []


def test_categorize_hint_amount_is_bounded_before_any_ai_call(env):
    _, c, h, _ = env
    for raw in ('{"description": "x", "amount": Infinity}', '{"description": "x", "amount": -1}',
                '{"description": "x", "amount": %d}' % OVER):
        _assert_safe_422(_send(c, h, "POST", "/api/expenses/categorize", raw))


# ---------- PATCH / action models, always against a real fictional record ----------
def _create(c, h, kind, **override):
    path, body, _ = CREATE[kind]
    r = c.post(path, json={**body, **override}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()["id"]


# (kind, PATCH path template, field, values that must be rejected, exact maximum)
PATCH_CASES = [
    ("expense", "/api/expenses/{id}", "amount", [0, -500, OVER], MAX),
    ("recurring", "/api/recurring/{id}", "amount", [0, -500, OVER], MAX),
    ("holding", "/api/investments/holdings/{id}", "units", [0, -1, OVER], MAX),
    ("holding", "/api/investments/holdings/{id}", "current_price", [0, -1, OVER], MAX),
    ("sip", "/api/investments/sips/{id}", "monthly_amount", [0, -100, OVER], MAX),
    ("sip", "/api/investments/sips/{id}", "expected_return", [-1, 40.01], 40),
    ("asset", "/api/assets/{id}", "value", [-1, OVER], MAX),
    ("goal", "/api/goals/{id}/autopilot", "monthly_commit", [-1, OVER], MAX),
]


@pytest.mark.parametrize("kind,tmpl,field,rejects,at_max", PATCH_CASES)
def test_patch_rejections_leave_record_unchanged(env, kind, tmpl, field, rejects, at_max):
    server, c, h, uid = env
    rid = _create(c, h, kind)
    path = tmpl.format(id=rid)
    before = _docs(server, COLL[kind], uid)
    raws = [json.dumps({field: v}) for v in rejects] + ['{"%s": %s}' % (field, b) for b in NON_FINITE]
    for raw in raws:
        _assert_safe_422(_send(c, h, "PATCH", path, raw))
        assert _docs(server, COLL[kind], uid) == before, raw   # validation, not a 404, blocked it
    # The same record accepts the exact maximum, so the rejections above were not about the id.
    r = c.patch(path, json={field: at_max}, headers=h)
    assert r.status_code == 200, r.text
    assert _docs(server, COLL[kind], uid)[0][field] == at_max


def test_goal_contribution_bounds_leave_goal_and_points_unchanged(env):
    server, c, h, uid = env
    gid = _create(c, h, "goal")
    goal_before, pts_before = _docs(server, "goals", uid), _user(server, uid)["nug_points"]
    for raw in ['{"amount": %d}' % OVER, '{"amount": 0}', '{"amount": -5}'] + ['{"amount": %s}' % b for b in NON_FINITE]:
        _assert_safe_422(_send(c, h, "POST", f"/api/goals/{gid}/contribute", raw))
    assert _docs(server, "goals", uid) == goal_before
    assert _user(server, uid)["nug_points"] == pts_before
    assert _docs(server, "contributions", uid) == []
    r = c.post(f"/api/goals/{gid}/contribute", json={"amount": 2500}, headers=h)
    assert r.status_code == 200 and r.json()["saved_amount"] == 2500


def test_debt_payment_bounds_leave_debt_unchanged(env):
    server, c, h, uid = env
    did = _create(c, h, "debt")
    before = _docs(server, "debts", uid)
    for raw in ['{"amount": %d}' % OVER, '{"amount": 0}'] + ['{"amount": %s}' % b for b in NON_FINITE]:
        _assert_safe_422(_send(c, h, "POST", f"/api/debts/{did}/pay", raw))
    assert _docs(server, "debts", uid) == before
    assert _docs(server, "debt_payments", uid) == []
    r = c.post(f"/api/debts/{did}/pay", json={"amount": 5000}, headers=h)
    assert r.status_code == 200, r.text
    assert _docs(server, "debts", uid)[0]["balance"] == 35000


# ---------- H-1: notif_prefs ----------
VALID_PREFS = {"risk_alerts": True, "spending_alerts": False, "goal_alerts": True}
BAD_PREFS = [
    '{"notif_prefs": {"risk_alerts": true, "a": Infinity}}',      # top level of the dict
    '{"notif_prefs": {"risk_alerts": -Infinity}}',
    '{"notif_prefs": {"x": {"y": {"z": NaN}}}}',                   # nested dicts
    '{"notif_prefs": {"x": [1, 2, -Infinity]}}',                   # nested list
    '{"notif_prefs": {"x": [{"y": [true, NaN]}]}}',                # dict / list mix
    '{"notif_prefs": %s}' % ('{"d": ' * 300 + 'NaN' + '}' * 300),  # deep nesting
]


@pytest.mark.parametrize("raw", BAD_PREFS)
def test_notif_prefs_rejects_nested_non_finite_and_never_persists(env, raw):
    server, c, h, uid = env
    assert c.patch("/api/me", json={"notif_prefs": VALID_PREFS}, headers=h).status_code == 200
    before = _user(server, uid)
    errs = _assert_safe_422(_send(c, h, "PATCH", "/api/me", raw))
    assert errs[0]["loc"] == ["body", "notif_prefs"]
    assert _user(server, uid) == before
    me = c.get("/api/auth/me", headers=h)
    assert me.status_code == 200 and me.json()["notif_prefs"] == VALID_PREFS


def test_notif_prefs_rejection_also_blocks_other_fields_in_same_request(env):
    server, c, h, uid = env
    r = _send(c, h, "PATCH", "/api/me", '{"name": "Renamed", "notif_prefs": {"a": NaN}}')
    _assert_safe_422(r)
    assert _user(server, uid)["name"] == "Fictional Hardening Tester"


def test_valid_notif_prefs_behaviour_unchanged(env):
    server, c, h, uid = env
    r = c.patch("/api/me", json={"notif_prefs": VALID_PREFS}, headers=h)
    assert r.status_code == 200 and r.json()["notif_prefs"] == VALID_PREFS
    # The dict stays flexible: extra keys, strings, nested data and finite numbers are still accepted.
    flexible = {"risk_alerts": False, "quiet_hours": {"from": 22, "to": 7.5}, "channels": ["email", 1]}
    r = c.patch("/api/me", json={"notif_prefs": flexible, "name": "Asha"}, headers=h)
    assert r.status_code == 200, r.text
    assert _user(server, uid)["notif_prefs"] == flexible and _user(server, uid)["name"] == "Asha"
    assert c.get("/api/auth/me", headers=h).status_code == 200


# ---------- M-1: the 422 handler ----------
MALFORMED = [
    '{"amount": Infinity}',                                  # missing field + Infinity in echoed body
    '{"description": "x", "amount": [Infinity]}',
    '{"description": "x", "amount": {"v": NaN}}',
    '{"description": "x", "amount": [[{"a": [-Infinity]}]]}',
    '[NaN, {"amount": Infinity}]',                           # body is not an object
    '{"description": "x", "amount": ',                       # invalid JSON
    'NaN',
]


@pytest.mark.parametrize("raw", MALFORMED)
def test_malformed_nested_values_get_safe_422_not_500(env, raw):
    server, c, h, uid = env
    _assert_safe_422(_send(c, h, "POST", "/api/expenses", raw))
    assert _docs(server, "expenses", uid) == []


def test_passwords_are_never_echoed(env):
    _, c, h, _ = env
    secret_short = "abc12"
    errs = _assert_safe_422(c.post("/api/auth/register", json={
        "email": "second.tester@example.com", "password": secret_short, "name": "T"}), secret_short)
    assert errs[0]["loc"] == ["body", "password"] and errs[0]["ctx"] == {"min_length": 6}
    secret = "Sup3rSecretValue!"
    _assert_safe_422(c.post("/api/auth/register", json={
        "email": "not-an-email", "password": secret, "name": "T"}), secret)
    _assert_safe_422(c.post("/api/auth/login", json={"password": secret}), secret)
    _assert_safe_422(c.post("/api/auth/register", json={"email": "x@example.com", "password": secret}), secret)


def test_422_keeps_ctx_for_bounds_and_drops_non_scalar_ctx(env):
    _, c, h, _ = env
    err = _assert_safe_422(c.post("/api/expenses", json={"description": "x", "amount": OVER}, headers=h))[0]
    assert err["ctx"] == {"le": MAX}
    err = _assert_safe_422(_send(c, h, "PATCH", "/api/me", '{"notif_prefs": {"a": NaN}}'))[0]
    assert err["type"] == "value_error" and "NaN or Infinity" in err["msg"]
    assert "ctx" not in err   # its ctx holds an exception object, which is not a safe scalar


# ---------- query parameters ----------
@pytest.mark.parametrize("path,bad,good", [
    ("/api/investments/projection?years={}", ["0", "51", "-1", "nan", "inf", "100000"], ["1", "10", "50"]),
    ("/api/expenses?limit={}", ["0", "-1", "2001"], ["1", "6", "2000"]),
    ("/api/debts/strategy?extra_payment={}", ["-1", "nan", "inf", "-inf", str(OVER)], ["0", "10000", str(MAX)]),
    ("/api/allocate?amount={}", ["-1", "nan", "inf", str(OVER)], ["0", "5000", str(MAX)]),
])
def test_query_parameter_bounds(env, path, bad, good):
    _, c, h, _ = env
    for v in bad:
        _assert_safe_422(c.get(path.format(v), headers=h))
    for v in good:
        r = c.get(path.format(v), headers=h)
        assert r.status_code == 200, (v, r.text)
        _strict_json(r.text)


def test_query_defaults_unchanged(env):
    _, c, h, _ = env
    assert len(c.get("/api/investments/projection", headers=h).json()["series"]) == 10
    assert c.get("/api/expenses", headers=h).status_code == 200
    assert c.get("/api/debts/strategy", headers=h).status_code == 200
    assert c.get("/api/allocate", headers=h).status_code == 200


# ---------- 6 & 9. ordinary Indian amounts and valid create/update still work ----------
def test_normal_indian_amounts_and_updates_still_work(env):
    server, c, h, uid = env
    r = c.post("/api/expenses", json={"description": "Lunch", "amount": 249.50, "category": "Food"}, headers=h)
    assert r.status_code == 200 and r.json()["amount"] == 249.5
    eid = r.json()["id"]
    assert c.post("/api/expenses", json={"description": "Rent", "amount": 18500, "category": "Rent"},
                  headers=h).status_code == 200
    assert c.post("/api/expenses", json={"description": "Salary", "amount": 65000, "type": "income",
                                         "category": "Income"}, headers=h).status_code == 200
    assert c.patch(f"/api/expenses/{eid}", json={"amount": 275.75}, headers=h).json()["amount"] == 275.75
    gid = _create(c, h, "goal", target_amount=250000, saved_amount=15000.5)
    assert c.post(f"/api/goals/{gid}/contribute", json={"amount": 2500}, headers=h).json()["saved_amount"] == 17500.5
    assert c.patch(f"/api/goals/{gid}/autopilot", json={"monthly_commit": 5000}, headers=h).status_code == 200
    _create(c, h, "debt", balance=120000, apr=42, min_payment=5000)
    rid = _create(c, h, "recurring")
    assert c.patch(f"/api/recurring/{rid}", json={"amount": 199, "active": False}, headers=h).status_code == 200
    hid = _create(c, h, "holding", units=12.345, avg_price=87.65, current_price=91.2)
    assert c.patch(f"/api/investments/holdings/{hid}", json={"current_price": 93.4, "units": 15}, headers=h).status_code == 200
    sid = _create(c, h, "sip")
    assert c.patch(f"/api/investments/sips/{sid}", json={"monthly_amount": 3000, "expected_return": 11.5},
                   headers=h).status_code == 200
    aid = _create(c, h, "asset", value=75000)
    assert c.patch(f"/api/assets/{aid}", json={"value": 0}, headers=h).status_code == 200
    assert c.post("/api/budgets", json={"category": "Food", "monthly_limit": 6000}, headers=h).status_code == 200
    r = c.post(TAX[0], json=TAX[1], headers=h)
    assert r.status_code == 200 and r.json()["recommended"] in ("new", "old")

    assert _docs(server, "recurring", uid)[0]["amount"] == 199
    h_doc = _docs(server, "holdings", uid)[0]
    assert (h_doc["units"], h_doc["current_price"], h_doc["avg_price"]) == (15, 93.4, 87.65)
    s_doc = _docs(server, "sips", uid)[0]
    assert (s_doc["monthly_amount"], s_doc["expected_return"]) == (3000, 11.5)
    assert _docs(server, "assets", uid)[0]["value"] == 0
    for path in ("/api/health-score", "/api/health-score/breakdown", "/api/cashflow/predict",
                 "/api/investments/holdings", "/api/investments/summary", "/api/investments/projection",
                 "/api/networth"):
        r = c.get(path, headers=h)
        assert r.status_code == 200, (path, r.text)
        _strict_json(r.text)


# ---------- 7. aggregates ----------
AGG_ROUTES = ["/api/health-score", "/api/health-score/breakdown", "/api/cashflow/predict",
              "/api/investments/holdings", "/api/investments/summary", "/api/investments/projection?years=50",
              "/api/networth"]


def _seed_legal_maximums(server, uid):
    """Fill every read cap with the largest values validation now allows (direct inserts: 2,000
    API calls would be slow, and these are exactly the values the API accepts)."""
    today = server.now_iso()
    _run(server.db.expenses.insert_many([
        {"id": f"e{i}", "user_id": uid, "description": "max", "amount": float(MAX),
         "category": "Investments", "type": "expense", "date": today} for i in range(2000)]))
    _run(server.db.goals.insert_many([
        {"id": f"g{i}", "user_id": uid, "title": "max", "target_amount": float(MAX), "saved_amount": float(MAX),
         "target_date": "2030-01-01"} for i in range(50)]))
    _run(server.db.debts.insert_many([
        {"id": f"d{i}", "user_id": uid, "name": "max", "balance": float(MAX), "apr": 200.0,
         "min_payment": float(MAX)} for i in range(50)]))
    _run(server.db.holdings.insert_many([
        {"id": f"h{i}", "user_id": uid, "name": "max", "kind": "Stock", "units": float(MAX),
         "avg_price": float(MAX), "current_price": float(MAX)} for i in range(100)]))
    _run(server.db.sips.insert_many([
        {"id": f"s{i}", "user_id": uid, "name": "max", "monthly_amount": float(MAX), "expected_return": 40.0,
         "start_date": "2026-01-01", "active": True} for i in range(100)]))
    _run(server.db.assets.insert_many([
        {"id": f"a{i}", "user_id": uid, "name": "max", "kind": "Bank", "value": float(MAX)} for i in range(100)]))


def test_aggregates_stay_finite_at_legal_maximums(env):
    server, c, h, uid = env
    _seed_legal_maximums(server, uid)
    for path in AGG_ROUTES:
        r = c.get(path, headers=h)
        assert r.status_code == 200, (path, r.text)
        _strict_json(r.text)
    assert c.get("/api/investments/summary", headers=h).json()["current_value"] == 1e20


def test_aggregates_via_api_at_maximum(env):
    _, c, h, _ = env
    for _ in range(3):
        assert c.post("/api/expenses", json={"description": "Big", "amount": MAX, "category": "Rent"},
                      headers=h).status_code == 200
    _create(c, h, "holding", units=MAX, avg_price=MAX, current_price=MAX)
    _create(c, h, "asset", value=MAX)
    for path in AGG_ROUTES:
        r = c.get(path, headers=h)
        assert r.status_code == 200, (path, r.text)
        _strict_json(r.text)


# Legacy rows that predate validation: (collection, document, routes that must answer 409)
LEGACY = [
    ("expenses", {"description": "old", "amount": math.inf, "category": "Food", "type": "expense"},
     ["/api/health-score", "/api/health-score/breakdown", "/api/cashflow/predict"]),
    ("expenses", {"description": "old", "amount": 1e308, "category": "Food", "type": "expense", "copies": 2},
     ["/api/health-score", "/api/health-score/breakdown", "/api/cashflow/predict"]),   # finite, sum overflows
    ("goals", {"title": "old", "target_amount": 1000, "saved_amount": math.nan, "target_date": "2030-01-01"},
     ["/api/health-score", "/api/networth"]),
    ("debts", {"name": "old", "balance": -math.inf, "apr": 10, "min_payment": 100},
     ["/api/health-score", "/api/networth"]),
    ("holdings", {"name": "old", "kind": "Stock", "units": 1e200, "avg_price": 1e200, "current_price": 1e200},
     ["/api/investments/holdings", "/api/investments/summary", "/api/networth"]),       # product overflows
    ("holdings", {"name": "old", "kind": "MF", "units": math.nan, "avg_price": 10, "current_price": 10},
     ["/api/investments/holdings", "/api/investments/summary", "/api/networth"]),
    ("sips", {"name": "old", "monthly_amount": math.inf, "expected_return": 12, "start_date": "2026-01-01",
              "active": True},
     ["/api/investments/summary", "/api/investments/projection"]),
    ("assets", {"name": "old", "kind": "Bank", "value": math.nan},      # previously silently fell back to 30000
     ["/api/cashflow/predict", "/api/networth"]),
]


@pytest.mark.parametrize("coll,doc,routes", LEGACY)
def test_legacy_non_finite_data_gets_controlled_409_and_is_not_modified(env, coll, doc, routes):
    server, c, h, uid = env
    doc = dict(doc)
    copies = doc.pop("copies", 1)
    if coll == "expenses":
        doc["date"] = server.now_iso()
    _run(getattr(server.db, coll).insert_many(
        [{**doc, "id": f"legacy{i}", "user_id": uid} for i in range(copies)]))
    before = _docs(server, coll, uid)
    for path in routes:
        r = c.get(path, headers=h)
        assert r.status_code == 409, (path, r.status_code, r.text)
        assert r.json() == {"detail": "Some saved amounts in your account are invalid. "
                                      "Edit or delete the affected entries and try again."}
    after = _docs(server, coll, uid)
    assert repr(after) == repr(before)   # repr: nan != nan, but the stored values must be untouched
    # The account itself is still usable.
    assert c.get("/api/auth/me", headers=h).status_code == 200
