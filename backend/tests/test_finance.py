"""The money maths, checked against hand-worked figures. No database."""
import os
import sys
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import finance as f  # noqa: E402

D = date.fromisoformat
TODAY = D("2027-01-01")


@pytest.mark.parametrize("stored,day", [
    ("2027-01-05", "2027-01-05"), ("2026-12-31T20:30:00+00:00", "2027-01-01"), ("2026-12-31T18:29:00Z", "2026-12-31"),
    ("2027-01-01T02:00:00+05:30", "2027-01-01"), ("2027-01-01T10:00:00", "2027-01-01"),
    ("05/01/2027", None), ("", None), (None, None), ("2027-02-30", None)])
def test_local_day(stored, day):
    assert f.local_day(stored) == (D(day) if day else None)


@pytest.mark.parametrize("bad", ["", "tomorrow", "2027-13-01", "1989-12-31", "2101-01-01", "01-01-2027"])
def test_check_date_rejects(bad):
    with pytest.raises(ValueError):
        f.check_date(bad)


def test_monthly_due_dates_keep_their_day():
    d, seen = D("2027-01-31"), []
    for _ in range(4):
        d = f.next_due(d, "monthly", 31)
        seen.append(d.isoformat())
    assert seen == ["2027-02-28", "2027-03-31", "2027-04-30", "2027-05-31"]
    assert f.next_due(D("2026-12-15"), "monthly") == D("2027-01-15")
    assert f.next_due(D("2026-12-31"), "weekly") == D("2027-01-07")
    assert f.next_due(D("2028-02-28"), "daily") == D("2028-02-29")


# Worked by hand: slab tax, then +4% cess.
@pytest.mark.parametrize("income,tax", [
    (0, 0), (1_275_000, 0),                  # taxable exactly 12 lakh: full rebate
    (1_285_000, 10_400),                     # taxable 12.1 lakh: relief caps tax at the 10,000 above 12 lakh
    (1_675_000, 124_800),                    # taxable 16 lakh: 20k+40k+60k = 1,20,000
    (2_475_000, 312_000),                    # taxable 24 lakh: 3,00,000
    (5_075_000, 1_123_200),                  # taxable 50 lakh: 10,80,000, no surcharge yet
    (5_085_000, 1_133_600),                  # 10,000 over 50 lakh: relief, +10,000 tax not +1.08 lakh
])
def test_new_regime(income, tax):
    assert f.tax_new_regime(income) == tax


@pytest.mark.parametrize("args,tax", [
    ((700_000, 150_000, 0, 0), 0),           # taxable 5 lakh: rebate
    ((700_100, 150_000, 0, 0), 13_020.8),    # no marginal relief in the old regime: 12,500 + 20% of 100
    ((1_050_000, 0, 0, 0), 117_000),         # taxable 10 lakh: 1,12,500
    ((1_200_000, 999_999, 120_000, 0), 92_040),  # taxable 8.8 lakh (80C capped): 88,500
])
def test_old_regime(args, tax):
    assert f.tax_old_regime(*args) == pytest.approx(tax)


def test_tax_never_falls_or_jumps_as_income_rises():
    for fn in (f.tax_new_regime, lambda x: f.tax_old_regime(x + 600_000, 0, 0, 0)):
        prev = fn(0)
        for income in range(0, 60_000_000, 25_000):
            now = fn(income)
            assert prev <= now <= prev + 25_000 * 1.04 + 13_000 * 1.04 + 1
            prev = now


def debt(name, balance, apr, mp):
    return {"id": name, "name": name, "balance": balance, "apr": apr, "min_payment": mp}


def test_debt_without_interest_is_simple_division():
    r = f.simulate_debts([debt("A", 1000, 0, 100)])
    assert (r["months"], r["total_interest"], r["payable"]) == (10, 0, True)


def test_interest_first_month():
    r = f.simulate_debts([debt("A", 12_000, 12, 12_200)])      # 1% of 12,000 = 120
    assert (r["months"], r["total_interest"]) == (1, 120)


def test_leftover_money_moves_to_the_next_debt_in_the_same_month():
    # 300/month in total; A needs 150 and B 150, so both finish in month 1 only if money cascades.
    r = f.simulate_debts([debt("A", 150, 0, 50), debt("B", 100, 0, 50), debt("C", 50, 0, 50)], extra_payment=150)
    assert r["months"] == 1


def test_debt_that_can_never_be_paid_says_so():
    r = f.simulate_debts([debt("Card", 100_000, 42, 1000)])    # interest alone is 3,500 a month
    assert r["payable"] is False and r["months"] is None and r["total_interest"] is None


def test_avalanche_never_costs_more_than_snowball():
    ds = [debt("Small", 20_000, 10, 1000), debt("Big", 60_000, 40, 2500), debt("Mid", 30_000, 24, 1500)]
    a, s = f.simulate_debts(ds, "avalanche", 2000), f.simulate_debts(ds, "snowball", 2000)
    assert a["order"][0] == "Big" and s["order"][0] == "Small"
    assert a["total_interest"] <= s["total_interest"]


@pytest.mark.parametrize("start,today,n", [
    ("2027-01-01", "2027-01-01", 1), ("2026-12-15", "2027-01-01", 1), ("2026-12-01", "2027-01-01", 2),
    ("2027-01-02", "2027-01-01", 0), ("2026-10-31", "2026-11-30", 2), ("2025-01-10", "2027-01-10", 25)])
def test_sip_instalments(start, today, n):
    assert f.sip_instalments(D(start), D(today)) == n


def spend(amount, days_ago, desc="Lunch", cat="Food", **kw):
    return {"amount": amount, "day": TODAY - timedelta(days=days_ago), "description": desc, "category": cat, **kw}


def rec(name, amount, due, freq="monthly", type="expense", **kw):
    return {"name": name, "amount": amount, "next_due": due, "frequency": freq, "type": type, "category": "Bills", **kw}


def test_nothing_recorded_means_nothing_invented():
    r = f.forecast_cashflow(TODAY, None, [], [], [])
    assert r["forecast"] == [] and r["warnings"] == [] and r["avg_daily_spend"] == 0
    assert r["starting_balance"] is None and r["month_check"]["status"] == "unknown"
    assert r["month_check"]["expected_income"] is None and r["confidence"] == "low"


def test_forecast_adds_up_by_hand():
    spending = [spend(300, d) for d in range(0, 30)]
    r = f.forecast_cashflow(TODAY, 10_000, spending, [
        rec("Salary", 30_000, "2027-01-05", type="income"), rec("Rent", 12_000, "2027-01-03")],
        [debt("Loan", 50_000, 10, 3000)])
    assert r["avg_daily_spend"] == 300
    bal = {x["day"]: x["balance"] for x in r["forecast"]}
    assert bal[1] == 10_000 - 400                       # 300 everyday + 3000/30 debt
    assert bal[2] == 10_000 - 800 - 12_000              # rent on 3 Jan
    assert bal[30] == 10_000 + 30_000 - 12_000 - 3000 - 9000
    assert r["warnings"][0]["day"] == 2 and "3 Jan" in r["warnings"][0]["message"]
    m = r["month_check"]
    assert (m["expected_income"], m["total_outgo"], m["left_over"], m["status"]) == (30_000, 24_000, 6000, "enough")
    assert r["confidence"] == "good"


def test_bills_are_not_counted_twice():
    spending = [spend(700, 6), spend(12_000, 3, "PG Rent (recurring)", "Rent"), spend(199, 3, "netflix"),
                spend(500, 2, "Gym", recurring_id="r9")]
    r = f.forecast_cashflow(TODAY, 1, spending, [rec("PG Rent", 12_000, "2027-01-29"), rec("Netflix", 199, "2027-01-29")], [])
    assert r["avg_daily_spend"] == 100                  # only the 700, over 7 days


def test_emi_entered_as_recurring_replaces_the_debt_minimum():
    r = f.forecast_cashflow(TODAY, 1, [], [{**rec("Bike EMI", 3000, "2027-01-05"), "category": "EMI"}], [debt("Bike loan", 50_000, 10, 3000)])
    assert r["month_check"]["debt_payments"] == 0 and r["month_check"]["bills"] == 3000


def emi(name, amount, due="2027-01-05", **k):
    return {**rec(name, amount, due), "category": "EMI", **k}


LOANS = [debt("Loan A", 50_000, 10, 2000), debt("Loan B", 90_000, 10, 3000)]


@pytest.mark.parametrize("items,total", [
    ([], 5000),
    ([emi("Loan A", 2000)], 5000),                             # the reported bug: this gave 2,000
    ([emi("Loan A EMI", 2000)], 5000),
    ([emi("EMI", 2000)], 5000),                                # no name, but only Loan A has this amount
    ([emi("Loan A EMI", 2000), emi("loan  b emi", 3000)], 5000),
    ([emi("Loan A", 1500)], 5000),                             # pays part of the minimum: 1500 + 500 + 3000
    ([emi("Loan A", 2500)], 5500),
    ([emi("Loan A", 500, "2027-01-02", frequency="weekly")], 2500 + 3000),     # 5 weekly payments cover the minimum
    ([emi("Loan C EMI", 2000)], 7000),                         # a different loan with the same amount
    ([emi("Loan A EMI", 9000)], 14_000),                       # similar name but a very different amount
    ([emi("HDFC", 3000, debt_id="b")], 5000),                  # chosen by the user
    ([emi("Loan A", 2000, debt_id="b")], 2000 + 1000 + 2000),  # the user's choice beats the name
    ([emi("Loan A", 2000, type="income")], 5000),
])
def test_each_emi_covers_only_its_own_debt(items, total):
    debts = [{**LOANS[0], "id": "a"}, {**LOANS[1], "id": "b"}]
    m = f.forecast_cashflow(TODAY, 100_000, [], items, debts)["month_check"]
    assert m["total_outgo"] == pytest.approx(total)


def test_forecast_balance_includes_every_loan():
    r = f.forecast_cashflow(TODAY, 100_000, [], [emi("Loan A", 2000)], LOANS)
    assert r["forecast"][-1]["balance"] == 95_000
    assert (r["month_check"]["bills"], r["month_check"]["debt_payments"]) == (2000, 3000)


def test_unmatched_emi_is_explained_and_paid_off_debts_are_ignored():
    r = f.forecast_cashflow(TODAY, None, [], [emi("Scooter EMI", 2000)], LOANS)
    assert any("Scooter EMI: not matched" in n for n in r["notes"])
    r = f.forecast_cashflow(TODAY, None, [], [emi("Loan A", 2000)], [{**LOANS[0], "balance": 0}, LOANS[1]])
    assert r["month_check"]["total_outgo"] == 5000 and not any("not matched" in n for n in r["notes"])


def test_emi_spending_is_everyday_only_when_it_is_for_an_untracked_loan():
    def daily(desc): return f.forecast_cashflow(TODAY, 1, [spend(700, 6, desc, "EMI")], [], LOANS)["avg_daily_spend"]
    assert (daily("Loan A EMI"), daily("EMI"), daily("Loan C EMI")) == (0, 0, 100)


@pytest.mark.parametrize("due,overdue,expected", [
    ("2026-11-10", 10_000, 5000),     # Nov and Dec missed, 10 Jan still expected
    ("2026-11-01", 10_000, 5000),     # third cycle is due today: expected, not overdue (was 15,000 "tomorrow")
    ("2026-12-31", 5000, 5000),
    ("2027-01-05", 0, 5000)])
def test_overdue_income_is_never_treated_as_received(due, overdue, expected):
    r = f.forecast_cashflow(TODAY, 0, [], [rec("Stipend", 5000, due, type="income")], [], confirmed_income=1234)
    m = r["month_check"]
    assert (m["overdue_income"], m["expected_income"], m["confirmed_income"]) == (overdue, expected, 1234)
    assert r["forecast"][-1]["balance"] == expected
    assert r["forecast"][0]["balance"] == (5000 if due.endswith("-01") else 0)
    assert any("overdue income is left out" in n for n in r["notes"]) == bool(overdue)
    assert sum(e["amount"] for e in r["upcoming"] if e["status"] == "overdue") == overdue


def test_overdue_bills_are_still_owed():
    r = f.forecast_cashflow(TODAY, 1000, [], [rec("Rent", 400, "2026-12-31")], [])
    assert r["forecast"][0]["balance"] == 600 and r["forecast"][-1]["balance"] == 200


def test_overdue_and_repeating_items():
    r = f.forecast_cashflow(TODAY, 0, [], [rec("Tiffin", 100, "2026-12-25", "weekly")], [])
    assert [e["due"] for e in r["upcoming"]] == ["2026-12-25", "2027-01-01", "2027-01-08", "2027-01-15", "2027-01-22", "2027-01-29"]
    assert [e["overdue"] for e in r["upcoming"]][:3] == [True, True, False]


@pytest.mark.parametrize("text,cat", [
    ("Zomato biryani", "Food"), ("ZOMATOONLINE", "Food"), ("chocolate cake", None), ("Ola to airport", "Travel"),
    ("business cards", None), ("gift for parents", None), ("PG Rent", "Rent"), ("gossip magazine", None),
    ("Groww SIP", "Investments"), ("Bike EMI", "EMI"), ("premium pen", None), ("College fees", "Education"),
    ("coaching class", "Education"), ("Vi recharge", "Bills"), ("bus tickets", "Travel"), ("", None)])
def test_categorize(text, cat):
    assert f.categorize(text) == cat


@pytest.mark.parametrize("n,text", [(0, "₹0"), (999, "₹999"), (1000, "₹1,000"), (99999.6, "₹1,00,000"),
                                    (150000, "₹1,50,000"), (12345678, "₹1,23,45,678"), (-4500, "-₹4,500")])
def test_rupees_uses_indian_commas(n, text):
    assert f.rupees(n) == text
