"""The payday answer, longer frequencies, and the corrected score, goals, recap and net worth.
Every expected number here is worked out by hand in the comment next to it. Offline."""
import math
from datetime import date, datetime, timedelta, timezone

import pytest

import finance as f
from test_features import app  # noqa: F401

TODAY = date(2027, 1, 10)


def income(amount=40000, due="2027-02-01", **k):
    return {"name": "Salary", "type": "income", "amount": amount, "frequency": "monthly", "next_due": due, "due_day": int(due[-2:]), **k}


def bill(name, amount, due, category="Bills", **k):
    return {"name": name, "type": "expense", "amount": amount, "frequency": "monthly", "next_due": due, "category": category, **k}


def spent(amount, days_ago, category="Food"):
    return {"day": TODAY - timedelta(days=days_ago), "amount": amount, "category": category, "description": "x"}


# ---------- frequencies ----------

@pytest.mark.parametrize("start,freq,due_day,want", [
    ("2027-01-31", "quarterly", 31, "2027-04-30"), ("2027-04-30", "quarterly", 31, "2027-07-31"), ("2026-11-15", "quarterly", 15, "2027-02-15"),
    ("2026-08-31", "half_yearly", 31, "2027-02-28"), ("2027-12-01", "half_yearly", 1, "2028-06-01"),
    ("2028-02-29", "yearly", 29, "2029-02-28"), ("2031-02-28", "yearly", 29, "2032-02-29"), ("2026-12-31", "monthly", 31, "2027-01-31")])
def test_next_date(start, freq, due_day, want):
    assert f.next_due(date.fromisoformat(start), freq, due_day).isoformat() == want


def test_monthly_share_of_every_frequency(app):  # noqa: F811
    for freq in f.FREQUENCIES:
        app.post("/recurring", name=freq, amount=1200, category="Bills", frequency=freq, next_due=app.day(3))
    # 1200 x (30 + 52/12 + 1 + 1/3 + 1/6 + 1/12) = 36000 + 5200 + 1200 + 400 + 200 + 100
    assert app.get("/recurring")["monthly_committed"] == 43100
    app.post("/recurring", 422, name="x", amount=1, category="Bills", frequency="sometimes", next_due=app.day(3))


# ---------- will it last until payday? ----------

def test_enough_money():
    p = f.payday_outlook(TODAY, 20000, [spent(3000, 29), spent(3000, 0)], [income(), bill("Rent", 8000, "2027-01-25", "Rent")], [])
    # 22 days. Everyday: 6000 over 30 days = 200 a day, 4400. 20000 - 8000 - 4400 = 7600. Per day: 12000 / 22
    assert (p["status"], p["days"], p["bills"], p["everyday"], p["left"]) == ("enough", 22, 8000, 4400, 7600)
    assert p["per_day"] == pytest.approx(545.45) and "runs_out" not in p and p["payday"] == "2027-02-01"


def test_running_short_says_when_and_what_to_do():
    p = f.payday_outlook(TODAY, 9000, [spent(6000, 29), spent(3000, 0)], [income(), bill("Rent", 5000, "2027-01-20", "Rent"), bill("Netflix", 500, "2027-01-15", "Entertainment")], [])
    # 300 a day for 22 days = 6600. 9000 - 5500 - 6600 = -3100.
    # Day 10 (20 Jan): 9000 - 500 - 5000 - 3000 = 500. Day 11: 200. Day 12 (22 Jan): -100.
    assert (p["status"], p["left"], p["runs_out"]) == ("short", -3100, "2027-01-22")
    text = " ".join(a["text"] for a in p["actions"])
    assert "₹159 a day" in text and "₹300" in text and "Pausing Netflix" in text and "Rent" not in text      # 3500 / 22


def test_bills_alone_are_more_than_the_balance():
    p = f.payday_outlook(TODAY, 4000, [], [income(), bill("Rent", 9000, "2027-01-20", "Rent")], [])
    assert p["status"] == "short" and p["per_day"] == 0 and "₹5,000 more than you have" in p["actions"][0]["text"]


@pytest.mark.parametrize("balance,status", [(5400, "tight"), (5399, "tight"), (4400, "tight"), (4399, "short"), (5401, "enough")])
def test_edges_between_answers(balance, status):
    # 200 a day for 22 days = 4400; "tight" is less than 1000 left
    want = "enough" if balance - 4400 >= 1000 else status
    assert f.payday_outlook(TODAY, balance, [spent(3000, 29), spent(3000, 0)], [income()], [])["status"] == want


def test_unknown_is_never_filled_in():
    p = f.payday_outlook(TODAY, None, [], [], [])
    assert (p["status"], p["needs"], p["payday"], p["balance"], p["actions"]) == ("unknown", ["balance", "payday"], None, None, [])
    p = f.payday_outlook(TODAY, None, [], [income()], [])
    assert (p["status"], p["needs"], p["days"]) == ("unknown", ["balance"], 22) and "left" not in p
    p = f.payday_outlook(TODAY, 0, [], [income()], [])                   # zero is an answer, not "missing"
    assert p["needs"] == [] and p["balance"] == 0 and p["status"] == "bills_covered"


def test_without_spending_history_only_the_bills_are_judged():
    p = f.payday_outlook(TODAY, 10000, [], [income(), bill("Rent", 6000, "2027-01-20")], [])
    assert (p["status"], p["everyday"], p["left"], p["after_bills"]) == ("bills_covered", None, None, 4000)


def test_salary_that_is_late_or_due_today_is_not_counted():
    for due, want in (("2027-01-05", "2027-02-05"), ("2027-01-10", "2027-02-10")):
        p = f.payday_outlook(TODAY, 1000, [], [income(due=due)], [])
        assert (p["payday"], p["income_late"], p["balance"]) == (want, True, 1000)


def test_bills_on_payday_overdue_bills_and_smaller_incomes():
    items = [income(), bill("On payday", 700, "2027-02-01"), bill("Late", 300, "2027-01-02"), {**income(500, "2027-01-12"), "name": "Tuition job"}]
    p = f.payday_outlook(TODAY, 5000, [], items, [])
    # Late from 2 Jan counts once (its next one, 2 Feb, is after payday). The bill on payday is paid by the salary.
    assert p["bills"] == 300 and p["income_name"] == "Salary" and p["after_bills"] == 4700
    assert "Check Late" in p["actions"][0]["text"]


def test_debt_minimum_is_counted_once_and_not_twice_with_its_emi():
    debts = [{"id": "a", "name": "Bike loan", "balance": 50000, "apr": 12, "min_payment": 3000}, {"id": "b", "name": "Card", "balance": 9000, "apr": 40, "min_payment": 1000}]
    p = f.payday_outlook(TODAY, 20000, [], [income(), bill("Bike EMI", 3000, "2027-01-15", "EMI", debt_id="a")], debts)
    assert (p["bills"], p["debt_payments"], p["after_bills"]) == (3000, 1000, 16000)


def test_yearly_fee_is_counted_only_when_it_falls_before_payday():
    fee = {**bill("College fee", 30000, "2027-01-20", "Education"), "frequency": "yearly"}
    assert f.payday_outlook(TODAY, 50000, [], [income(), fee], [])["bills"] == 30000
    assert f.payday_outlook(TODAY, 50000, [], [income(), {**fee, "next_due": "2027-06-20"}], [])["bills"] == 0


def test_salary_one_day_after_the_window_is_not_a_false_alarm():
    """Salary on 1 January has been posted; the next one, 1 February, is day 31."""
    jan1 = date(2027, 1, 1)
    r = f.forecast_cashflow(jan1, 45000, [], [income(40000, "2027-02-01"), bill("Rent", 12000, "2027-01-05", "Rent")], [])
    m = r["month_check"]
    assert (m["status"], m["expected_income"], m["left_over"]) == ("enough", 40000, 28000)
    assert any("a day after these 30 days" in n for n in r["notes"]) and r["forecast"][-1]["balance"] == 33000      # the chart never includes it
    r = f.forecast_cashflow(date(2027, 1, 10), 45000, [], [income(40000, "2027-02-10")], [])       # and never twice
    assert r["month_check"]["expected_income"] == 40000


@pytest.mark.parametrize("balance", [None, 0, 0.01, 1e9])
def test_outlook_is_always_finite(balance):
    for spending in ([], [spent(0.01, 0)], [spent(1e9, 3)]):
        for days in (1, 31, 300):
            due = (TODAY + timedelta(days=days)).isoformat()
            p = f.payday_outlook(TODAY, balance, spending, [income(1e9, due)], [])
            assert all(math.isfinite(v) for v in p.values() if isinstance(v, (int, float)))


def test_through_the_api_with_a_stale_balance(app):  # noqa: F811
    assert app.get("/cashflow/predict")["payday"]["needs"] == ["balance", "payday"]
    a = app.post("/assets", name="SBI", kind="Bank", value=9000)
    app.post("/recurring", name="Salary", amount=40000, category="Salary", type="income", frequency="monthly", next_due=app.day(10))
    d = app.get("/cashflow/predict")
    assert d["payday"]["status"] == "bills_covered" and d["payday"]["days"] == 10 and d["balance_age_days"] == 0
    app.db(app.server.db.assets.update_one({"id": a["id"]}, {"$set": {"updated_at": (app.server.now_utc() - timedelta(days=12)).isoformat()}}))
    assert app.get("/cashflow/predict")["balance_age_days"] == 12
    app.patch(f"/assets/{a['id']}", value=8000)
    d = app.get("/cashflow/predict")
    assert d["balance_age_days"] == 0 and d["payday"]["balance"] == 8000


def test_shortage_reaches_the_bell_and_the_action_center(app):  # noqa: F811
    app.post("/assets", name="SBI", kind="Bank", value=1000)
    app.post("/recurring", name="Salary", amount=40000, category="Salary", type="income", frequency="monthly", next_due=app.day(10))
    app.post("/recurring", name="Rent", amount=9000, category="Rent", frequency="monthly", next_due=app.day(4))
    assert app.get("/alerts")["alerts"][0]["id"] == "risk-payday"
    top = app.get("/action-center")["insights"][0]
    assert top["id"] == "payday" and top["severity"] == "high" and "₹8,000 more" in top["message"]


# ---------- quick start ----------

QUICK = {"balance": 15000, "income": 40000, "bills": [{"name": "Rent", "amount": 9000, "category": "Rent"}, {"name": "Phone", "amount": 500}], "emergency_savings": 5000}


def quick(app, key="quick-start-1", code=200, **change):  # noqa: F811
    body = {**QUICK, "payday": app.day(12), **change}
    body["bills"] = [{"next_due": app.day(3), **b} for b in body["bills"]]
    return app.call("POST", "/quick-start", code, json={k: v for k, v in body.items() if v is not None}, h={**app.h, "Idempotency-Key": key})


def test_quick_start_gives_an_answer_at_once_and_repeating_it_adds_nothing(app):  # noqa: F811
    for _ in range(3):
        p = quick(app)["payday"]
        assert (p["status"], p["balance"], p["bills"], p["after_bills"], p["per_day"]) == ("bills_covered", 15000, 9500, 5500, 458.33)
    assert len(app.get("/assets")) == 1 and len(app.get("/recurring")["items"]) == 3
    g, = app.get("/goals")
    assert (g["saved_amount"], g["target_amount"]) == (5000, 28500)      # 3 x (9000 + 500)
    assert app.get("/emergency-fund")["current"] == 5000


def test_quick_start_continues_after_stopping_halfway(app):  # noqa: F811
    real, calls = app.server._create_once, []

    async def third_fails(*a):
        calls.append(1)
        if len(calls) == 3: raise app.server.HTTPException(503, "down")
        return await real(*a)
    app.server._create_once = third_fails
    quick(app, code=503)
    app.server._create_once = real
    quick(app)
    assert len(app.get("/assets")) == 1 and len(app.get("/recurring")["items"]) == 3


def test_quick_start_every_field_is_optional(app):  # noqa: F811
    p = quick(app, balance=None, income=None, payday=None, bills=[], emergency_savings=None)["payday"]
    assert p["needs"] == ["balance", "payday"] and app.get("/assets") == [] and app.get("/goals") == []
    quick(app, "quick-start-2", 422, payday=None)
    app.post("/quick-start", 422, balance=1)                             # no retry key


# ---------- health score ----------

def test_no_score_from_nothing(app):  # noqa: F811
    b = app.get("/health-score/breakdown")
    assert b["overall"] is None and b["target"] is None and b["delta"] is None and (b["counted"], b["parts"]) == (1, 6)
    assert app.get("/recap/weekly")["health_score"] is None


def test_only_recorded_parts_count(app):  # noqa: F811
    app.post("/expenses", description="Lunch", amount=1000, category="Food")
    app.post("/budgets", category="Food", monthly_limit=900)
    app.post("/goals", title="Trip", target_amount=9000, target_date=app.day(90), saved_amount=1000)
    h = app.get("/health-score")
    # savings 1000/2000 = 50 (weight 25), spending 80 (20), debt 100 (20), emergency 0 of 6000 (15), discipline 5 (10)
    assert h["overall"] == int((50 * 25 + 80 * 20 + 100 * 20 + 0 * 15 + 5 * 10) / 90) == 54
    assert h["counted"]["investment_score"] is False
    b = app.get("/health-score/breakdown")
    assert all(c["how"] for c in b["components"]) and b["totals"]["month_spend"] == 1000


def test_complete_profile_scores_as_before(app):  # noqa: F811
    app.post("/expenses", description="Lunch", amount=1000, category="Food")
    app.post("/budgets", category="Food", monthly_limit=9000)
    app.post("/goals", title="Trip", target_amount=9000, target_date=app.day(90), saved_amount=1000)
    app.post("/investments/sips", name="S", monthly_amount=5000, start_date="2026-01-01", expected_return=10)
    # 0.25x50 + 0.2x100 + 0.2x100 + 0.15x0 + 0.1x50 + 0.1x5
    assert app.get("/health-score")["overall"] == 58


def test_reason_for_a_change(app):  # noqa: F811
    app.post("/expenses", description="Lunch", amount=1000, category="Food")
    app.post("/budgets", category="Food", monthly_limit=900)
    app.db(app.server.db.health_snapshots.insert_one({"user_id": app.uid, "date": app.day(-7), "score": 90,
                                                      "components": {"spending": 20, "debt": 20, "emergency": 0, "savings": 10, "discipline": 0}}))
    b = app.get("/health-score/breakdown")
    assert b["changes"] == ["Savings is no longer counted", "Spending dropped -4 pts"] and b["delta"] == b["overall"] - 90


# ---------- goals, emergency fund, net worth, recap, budgets ----------

def test_priorities_and_whether_a_month_can_pay_for_them(app):  # noqa: F811
    for title, prio, days in (("Later", "low", 30), ("Soon", "normal", 60), ("First", "high", 300)):
        app.post("/goals", title=title, target_amount=6000, target_date=app.day(days), priority=prio)
    app.post("/goals", title="Done", target_amount=10, target_date=app.day(5), saved_amount=10, priority="high")
    d = app.get("/goals-autopilot")
    assert [g["title"] for g in d["goals"]] == ["First", "Soon", "Later", "Done"] and d["goals"][-1]["status"] == "done"
    assert d["plan"]["monthly_room"] is None and d["plan"]["fits"] is None            # no income set: unknown
    app.post("/recurring", name="Salary", amount=20000, category="Salary", type="income", frequency="monthly", next_due=app.day(5))
    app.post("/recurring", name="Rent", amount=12000, category="Rent", frequency="monthly", next_due=app.day(5))
    p = app.get("/goals-autopilot")["plan"]
    # room 8000; needed 6000/(30/30.44) + 6000/(60/30.44) + 6000/(300/30.44)
    assert p["monthly_room"] == 8000 and p["needed_monthly"] == pytest.approx(6088 + 3044 + 608.8, abs=.1) and p["fits"] is False


def test_goal_edit_and_a_date_that_has_passed(app):  # noqa: F811
    g = app.post("/goals", title="Trip", target_amount=6000, target_date=app.day(-5))
    assert app.get("/goals-autopilot")["goals"][0]["status"] == "missed"
    assert any(i["id"].startswith("goal-missed") for i in app.get("/action-center")["insights"])
    app.patch(f"/goals/{g['id']}", target_date=app.day(60), title="Goa")
    got = app.get("/goals-autopilot")["goals"][0]
    assert got["title"] == "Goa" and got["status"] != "missed" and got["saved_amount"] == 0


@pytest.mark.parametrize("title,yes", [("Emergency Fund", True), ("My emergency savings 2027", True), ("emergency", True),
                                       ("Emergency laptop repair", False), ("Laptop", False)])
def test_only_an_emergency_fund_is_an_emergency_fund(app, title, yes):  # noqa: F811
    app.post("/goals", title=title, target_amount=6000, target_date=app.day(60), saved_amount=700)
    assert app.get("/emergency-fund")["current"] == (700 if yes else 0)
    if not yes:
        app.patch(f"/goals/{app.get('/goals')[0]['id']}", emergency=True)
        assert app.get("/emergency-fund")["current"] == 700


def test_emergency_target_is_the_users_choice(app):  # noqa: F811
    app.post("/expenses", description="Rent", amount=9000, category="Rent")
    assert app.get("/emergency-fund")["recommended"] == 54000
    app.patch("/me", emergency_months=3)
    assert app.get("/emergency-fund")["recommended"] == 27000 and app.get("/emergency-fund?months=12")["recommended"] == 108000
    app.patch("/me", 422, emergency_months=0)


def test_net_worth_does_not_count_the_same_money_twice(app):  # noqa: F811
    assert app.get("/networth")["has_data"] is False
    a = app.post("/assets", name="SBI Savings", kind="Bank", value=10000)
    app.post("/assets", 409, name="sbi  savings", kind="Bank", value=10000)
    app.post("/assets", name="SBI Savings", kind="Other", value=1)
    app.post("/goals", title="Trip", target_amount=6000, target_date=app.day(60), saved_amount=4000)
    assert app.get("/networth")["net_worth"] == 14001
    app.patch("/me", goal_savings_in_accounts=True)
    d = app.get("/networth")
    assert d["net_worth"] == 10001 and d["assets"]["auto"][0]["counted"] is False and a["value"] == 10000


def test_recap_week_is_seven_india_days_even_just_after_midnight(app, monkeypatch):  # noqa: F811
    now = datetime(2027, 1, 9, 20, 0, tzinfo=timezone.utc)               # 1:30 am on 10 January in India
    monkeypatch.setattr(app.server, "now_utc", lambda: now)
    token = app.server.pyjwt.encode({"sub": app.uid, "exp": datetime(2100, 1, 1)}, app.server.JWT_SECRET, algorithm="HS256")
    h = {"Authorization": f"Bearer {token}"}
    for day, amount in (("2027-01-10", 1), ("2027-01-04", 10), ("2027-01-03", 100), ("2026-12-28", 1000), ("2026-12-27", 10000)):
        app.call("POST", "/expenses", h=h, json={"description": "x", "amount": amount, "date": day})
    d = app.get("/recap/weekly", h=h)
    assert d["period"] == {"from": "2027-01-04", "to": "2027-01-10"} and (d["spent"], d["spent_prev_week"]) == (11, 1100)
    assert d["goal_progress_pct"] is None and d["budget_used_pct"] is None and d["has_data"] is True


def test_budget_suggestions_come_from_real_spending(app):  # noqa: F811
    assert app.get("/budgets/suggestions") == []
    app.post("/expenses", description="Food", amount=2950, category="Food", date=app.day(-59))
    app.post("/expenses", description="Food", amount=2950, category="Food", date=app.day(-1))
    app.post("/expenses", description="Rent", amount=9000, category="Rent")
    app.post("/expenses", description="Pay", amount=90000, type="income")
    assert app.get("/budgets/suggestions") == [{"category": "Food", "average": 2950, "monthly_limit": 3000}]     # 5900 over 60 days
    app.post("/budgets", category="Food", monthly_limit=1)
    assert app.get("/budgets/suggestions") == []


def test_spare_money_leaves_out_bills_still_to_come(app, monkeypatch):  # noqa: F811
    now = datetime(2027, 1, 5, 6, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(app.server, "now_utc", lambda: now)
    h = {"Authorization": "Bearer " + app.server.pyjwt.encode({"sub": app.uid, "exp": datetime(2100, 1, 1)}, app.server.JWT_SECRET, algorithm="HS256")}
    app.call("POST", "/expenses", h=h, json={"description": "Salary", "amount": 40000, "type": "income"})
    app.call("POST", "/recurring", h=h, json={"name": "Rent", "amount": 12000, "category": "Rent", "frequency": "monthly", "next_due": "2027-01-20"})
    app.call("POST", "/recurring", h=h, json={"name": "Later", "amount": 999, "category": "Bills", "frequency": "monthly", "next_due": "2027-02-02"})
    d = app.get("/allocate", h=h)
    assert (d["still_due"], d["surplus"], d["amount"]) == (12000, 28000, 28000)
    assert sum(i["amount"] for i in d["items"]) == 28000


def test_nothing_recorded_is_not_all_clear(app):  # noqa: F811
    ids = [i["id"] for i in app.get("/action-center")["insights"]]
    assert ids == ["payday-setup"]
