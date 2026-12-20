"""Money inputs must be finite numbers.

Python's JSON parser accepts the non-standard literals Infinity / -Infinity / NaN. Before the
FiniteModel base class, `{"amount": Infinity}` passed `gt=0`, was stored, and from then on every
aggregate for that account (expense list, health score) returned HTTP 500.

Offline: in-memory Mongo (mongomock-motor) and a fictional user.
    cd backend && python -m pytest tests/test_input_validation.py -q
"""
import pytest

pytest.importorskip("mongomock_motor")
from fastapi.testclient import TestClient  # noqa: E402

from test_auth_startup import ORIGIN, _load_server  # noqa: E402


@pytest.fixture()
def client():
    server = _load_server(ORIGIN)
    with TestClient(server.app) as c:
        tok = c.post("/api/auth/register", json={
            "name": "Fictional Tester", "email": "finite.tester@example.com", "password": "Passw0rd!x",
        }).json()["token"]
        c.cookies.clear()
        yield c, {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


def _post(c, h, path, raw):
    return c.post(path, content=raw, headers=h)


@pytest.mark.parametrize("bad", ["Infinity", "-Infinity", "NaN"])
def test_expense_rejects_non_finite_amount_and_account_stays_healthy(client, bad):
    c, h = client
    r = _post(c, h, "/api/expenses", '{"description": "x", "amount": %s}' % bad)
    assert r.status_code == 422
    assert c.get("/api/expenses", headers=h).status_code == 200
    assert c.get("/api/expenses", headers=h).json() == []
    assert c.get("/api/health-score", headers=h).status_code == 200


@pytest.mark.parametrize("path,raw", [
    ("/api/budgets", '{"category": "Food", "monthly_limit": Infinity}'),
    ("/api/goals", '{"title": "t", "target_amount": Infinity, "target_date": "2027-01-01"}'),
    ("/api/debts", '{"name": "d", "balance": Infinity, "apr": 10, "min_payment": 100}'),
    ("/api/debts", '{"name": "d", "balance": 1000, "apr": NaN, "min_payment": 100}'),
])
def test_other_money_inputs_reject_non_finite(client, path, raw):
    c, h = client
    assert _post(c, h, path, raw).status_code == 422


def test_normal_amounts_still_accepted(client):
    c, h = client
    r = _post(c, h, "/api/expenses", '{"description": "Lunch", "amount": 249.5, "category": "Food"}')
    assert r.status_code == 200, r.text
    assert c.get("/api/expenses", headers=h).json()[0]["amount"] == 249.5
    assert _post(c, h, "/api/budgets", '{"category": "Food", "monthly_limit": 5000}').status_code == 200


def test_ordinary_422_keeps_type_loc_msg_ctx_but_not_input(client):
    c, h = client
    r = _post(c, h, "/api/expenses", '{"description": "x", "amount": 0}')
    assert r.status_code == 422
    err = r.json()["detail"][0]
    assert err["loc"] == ["body", "amount"] and err["type"] == "greater_than"
    assert err["msg"] and err["ctx"] == {"gt": 0}
    assert "input" not in err and "url" not in err


def test_rejected_infinity_is_not_echoed(client):
    c, h = client
    r = _post(c, h, "/api/expenses", '{"description": "x", "amount": Infinity}')
    assert r.status_code == 422
    err = r.json()["detail"][0]
    assert err["loc"] == ["body", "amount"] and "input" not in err
