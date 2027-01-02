"""NugVio's money maths: dates, tax, debt payoff, SIPs, cashflow forecast and categories.

Every function here is "pure": it only uses its arguments, never the database or the internet, so
the same input always gives the same answer and each rule is easy to test
(see tests/test_finance.py). server.py loads the user's data and passes it in.
"""
import calendar
import re
from datetime import date, datetime, timedelta, timezone
from typing import Optional

# ------------------ DATES (India time) ------------------
IST = timezone(timedelta(hours=5, minutes=30))
MIN_DATE, MAX_DATE = date(1990, 1, 1), date(2100, 12, 31)


def local_day(value) -> Optional[date]:
    """The India calendar day of a stored date, or None if it isn't a date.
    "2027-01-05" stays as it is; "2026-12-31T20:30:00+00:00" is already 1 Jan in India."""
    text = str(value or "")
    try:
        if len(text) == 10:
            return date.fromisoformat(text)
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (dt.astimezone(IST) if dt.tzinfo else dt).date()


def check_date(value: str) -> str:
    """Validate a date sent by the app (YYYY-MM-DD, or a full ISO timestamp) and return it."""
    day = local_day(value.strip()) if isinstance(value, str) else None
    if day is None:
        raise ValueError("Use a real date in the form YYYY-MM-DD")
    if not MIN_DATE <= day <= MAX_DATE:
        raise ValueError("Date must be between 1990 and 2100")
    return value.strip()


# How often a recurring item happens. Months between two dates, for the ones counted in months.
MONTHS_BETWEEN = {"monthly": 1, "quarterly": 3, "half_yearly": 6, "yearly": 12}
FREQUENCIES = ("daily", "weekly", *MONTHS_BETWEEN)
# What one payment means per month, for comparing items: a yearly fee of ₹12,000 is ₹1,000 a month.
PER_MONTH = {"daily": 30, "weekly": 52 / 12, "monthly": 1, "quarterly": 1 / 3, "half_yearly": 1 / 6, "yearly": 1 / 12}


def next_due(current: date, frequency: str, due_day: Optional[int] = None) -> date:
    """The next date of a recurring item. Items counted in months keep their day of the month and
    use the last day when a month is shorter: 31 Jan -> 28 Feb -> 31 Mar (with due_day=31)."""
    if frequency == "daily":
        return current + timedelta(days=1)
    if frequency == "weekly":
        return current + timedelta(days=7)
    months = current.month - 1 + MONTHS_BETWEEN[frequency]
    year, month = current.year + months // 12, months % 12 + 1
    return date(year, month, min(due_day or current.day, calendar.monthrange(year, month)[1]))


# ------------------ INCOME TAX ------------------
# Resident individual under 60 with salary income only. Checked against the Income Tax Department's
# own text in January 2027; see "Tax rules" in docs/ARCHITECTURE.md for the pages and section numbers.
#   FY 2025-26: Income-tax Act 1961, sections 115BAC, 87A, 16(ia), 80C
#   FY 2026-27: Income-tax Act 2025, sections 202, 156, 19, 123. Finance Act 2026 kept the same rates.
# Review every year after the Union Budget.
TAX_YEAR_LABEL = "FY 2025-26 and FY 2026-27"
TAX_ASSUMPTIONS = [
    "You live in India for tax purposes (resident) and are under 60. Non-residents get no rebate; older people have different old-regime slabs.",
    "All of this income is salary or pension. Capital gains, lottery winnings and crypto are taxed at special rates that are not included.",
    "The standard deduction is taken off for you: ₹75,000 in the new regime, ₹50,000 in the old one.",
    "Deductions count only in the old regime. 80C (section 123 from April 2026) is capped at ₹1,50,000. HRA and other deductions are used as you typed them, without checking their own limits.",
    "Includes the rebate (section 87A, now 156), surcharge with marginal relief, and 4% cess. Employer NPS and other rare items are not included.",
]
_INF = float("inf")
NEW_SLABS = [(400_000, 0), (800_000, .05), (1_200_000, .10), (1_600_000, .15), (2_000_000, .20),
             (2_400_000, .25), (_INF, .30)]
OLD_SLABS = [(250_000, 0), (500_000, .05), (1_000_000, .20), (_INF, .30)]
NEW_SURCHARGE = [(5_000_000, .10), (10_000_000, .15), (20_000_000, .25)]
OLD_SURCHARGE = NEW_SURCHARGE + [(50_000_000, .37)]
CESS = 1.04


def _slab_tax(taxable: float, slabs) -> float:
    tax, lower = 0.0, 0.0
    for upper, rate in slabs:
        if taxable <= lower:
            break
        tax += (min(taxable, upper) - lower) * rate
        lower = upper
    return tax


def _with_surcharge(taxable: float, slabs, surcharge) -> float:
    """Add the high-income surcharge. Marginal relief: crossing a threshold by ₹1 never costs more
    than the income earned above it."""
    tax = _slab_tax(taxable, slabs)
    rate, rate_below, threshold = 0.0, 0.0, None
    for limit, r in surcharge:
        if taxable > limit:
            rate_below, rate, threshold = rate, r, limit
    if threshold is None:
        return tax
    return min(tax * (1 + rate), _slab_tax(threshold, slabs) * (1 + rate_below) + taxable - threshold)


def tax_new_regime(income: float) -> float:
    taxable = max(0.0, income - 75_000)          # standard deduction
    if taxable <= 1_200_000:                     # section 87A rebate
        return 0.0
    tax = _with_surcharge(taxable, NEW_SLABS, NEW_SURCHARGE)
    return round(min(tax, taxable - 1_200_000) * CESS, 2)   # 87A marginal relief just above ₹12 lakh


def tax_old_regime(income: float, ded_80c: float, hra: float, other: float) -> float:
    taxable = max(0.0, income - 50_000 - min(ded_80c, 150_000) - hra - other)
    if taxable <= 500_000:                       # section 87A rebate
        return 0.0
    return round(_with_surcharge(taxable, OLD_SLABS, OLD_SURCHARGE) * CESS, 2)


# ------------------ DEBT PAYOFF ------------------
MAX_MONTHS = 600


def simulate_debts(debts: list, method: str = "avalanche", extra_payment: float = 0.0) -> dict:
    """Month-by-month payoff. Each month: add interest, pay every minimum, then put whatever is left
    of the monthly budget on the first debt in order (and the next, if that one is finished).
    payable=False means the payments never clear the debt; months and interest are then None."""
    work = [dict(d, balance=float(d["balance"])) for d in debts if d["balance"] > 0]
    if not work:
        return {"method": method, "months": 0, "total_interest": 0, "order": [], "schedule": [], "payable": True}
    work.sort(key=(lambda d: d["balance"]) if method == "snowball" else (lambda d: -d["apr"]))
    budget = sum(d["min_payment"] for d in work) + max(0.0, extra_payment)
    months, interest_total, schedule = 0, 0.0, []
    while any(d["balance"] > 0 for d in work) and months < MAX_MONTHS:
        months += 1
        for d in work:
            interest = d["balance"] * d["apr"] / 1200
            d["balance"] += interest
            interest_total += interest
        left = budget
        for d in work:
            pay = min(d["min_payment"], d["balance"])
            d["balance"] -= pay
            left -= pay
        for d in work:
            if left <= 0:
                break
            pay = min(left, d["balance"])
            d["balance"] -= pay
            left -= pay
        schedule.append({"month": months, "remaining_total": round(sum(d["balance"] for d in work), 2)})
    payable = not any(d["balance"] > 0 for d in work)
    return {"method": method, "months": months if payable else None,
            "total_interest": round(interest_total, 2) if payable else None,
            "order": [d["name"] for d in work], "schedule": schedule[:120], "payable": payable}


# ------------------ SIPs ------------------
def sip_instalments(start: Optional[date], today: date) -> int:
    """Monthly instalments paid so far, counting the first one on the start date itself."""
    if start is None or start > today:
        return 0
    this_month_day = min(start.day, calendar.monthrange(today.year, today.month)[1])
    return (today.year - start.year) * 12 + today.month - start.month + (1 if today.day >= this_month_day else 0)


# ------------------ CASHFLOW FORECAST ------------------
LOW_BALANCE = 2000
FORECAST_DAYS = 30


def is_recurring_spend(row: dict, recurring_names: set) -> bool:
    """True for spending already covered by a recurring item, so it isn't counted twice."""
    desc = str(row.get("description") or "").strip().lower()
    return bool(row.get("recurring_id")) or desc.endswith("(recurring)") or desc in recurring_names


# ---------- which recurring EMI pays which debt ----------
# Words that say "this is a loan payment" but not which loan.
_LOAN_WORDS = {"emi", "emis", "loan", "card", "credit", "bill", "payment", "repayment", "instalment", "installment",
               "monthly", "minimum", "min", "due", "bank", "my", "the", "for", "of", "recurring"}


def _name(value) -> str:
    return " ".join(str(value or "").lower().split())


def _loan_id_words(name) -> set:
    """The words that tell one loan from another: "Bike EMI" -> {"bike"}, "Loan A" -> {"a"}."""
    return set(re.findall(r"\w+", _name(name))) - _LOAN_WORDS


def _names_agree(a, b) -> bool:
    """True when both names could mean the same loan: "Bike EMI" and "Bike loan", or a name as general
    as "EMI". False for "Loan A EMI" and "Loan B"."""
    x, y = _loan_id_words(a), _loan_id_words(b)
    return x <= y or y <= x


def match_emis(recurring: list, debts: list) -> tuple:
    """Pair each recurring payment with the one debt it pays, so a payment is never counted twice and
    never hides a different debt. Returns ({debt index: amount paid per month}, [unpaired EMI items]).

    Strongest evidence first: the debt chosen by the user (debt_id), then the same name, then an EMI
    whose name fits and whose amount equals the debt's minimum (within 5%). Anything less certain
    stays unpaired and both are counted: overstating bills is safer than hiding one."""
    open_debts = [i for i, d in enumerate(debts) if d["balance"] > 0 and (d.get("min_payment") or 0) > 0]
    items = [r for r in recurring if r.get("type") != "income"]
    covered, left = {}, []

    def pay(i, r):
        covered[i] = covered.get(i, 0) + r["amount"] * PER_MONTH.get(r.get("frequency"), 1)

    known = {d["id"]: i for i, d in enumerate(debts) if d.get("id")}
    for r in items:
        if r.get("debt_id") in known:
            pay(known[r["debt_id"]], r)
        else:
            left.append(r)
    unnamed = []
    for r in left:
        # open debts first; a paid-off one with this name still explains the item
        i = next((i for i in open_debts + list(range(len(debts)))
                  if i not in covered and _name(debts[i].get("name")) == _name(r.get("name"))), None)
        if i is None:
            unnamed.append(r)
        else:
            pay(i, r)
    unpaired, pairs = [r for r in unnamed if r.get("category") == "EMI"], []
    for n, r in enumerate(unpaired):
        monthly = r["amount"] * PER_MONTH.get(r.get("frequency"), 1)
        for i in open_debts:
            gap = abs(monthly - debts[i]["min_payment"])
            if i not in covered and gap <= 0.05 * debts[i]["min_payment"] and _names_agree(r.get("name"), debts[i].get("name")):
                exact = _loan_id_words(r.get("name")) == _loan_id_words(debts[i].get("name"))
                pairs.append((not exact, gap, n, i))
    used = set()
    for _, _, n, i in sorted(pairs):          # best pair first; each item and each debt is used once
        if n not in used and i not in covered:
            used.add(n)
            pay(i, unpaired[n])
    return covered, [r for n, r in enumerate(unpaired) if n not in used]


def emis_not_covered(recurring: list, debts: list) -> tuple:
    """(minimum debt payments per month that no recurring item pays, EMI items matched to no debt)."""
    covered, unpaired = match_emis(recurring, debts)
    open_debts = [(i, d) for i, d in enumerate(debts) if d["balance"] > 0 and (d.get("min_payment") or 0) > 0]
    return sum(max(0.0, d["min_payment"] - covered.get(i, 0)) for i, d in open_debts), unpaired


def everyday_spending(today: date, spending: list, recurring: list, debts: list, days: int = 30) -> tuple:
    """(average per day, days of history, number of entries) for spending that isn't a recurring item or a
    debt payment. Averaged over the days since the first entry (7 to 30), including days with no spending."""
    names = {str(r.get("name") or "").strip().lower() for r in recurring if r.get("type") != "income"}
    open_debts = [d for d in debts if d["balance"] > 0 and (d.get("min_payment") or 0) > 0]
    rows = [e for e in spending if e["day"] <= today and not is_recurring_spend(e, names)
            and not (e.get("category") == "EMI"          # a payment of a debt that is counted separately
                     and any(_names_agree(e.get("description"), d.get("name")) for d in open_debts))]
    history = min(days, max(7, (today - min(e["day"] for e in rows)).days + 1)) if rows else 0
    return sum(e["amount"] for e in rows) / history if history else 0.0, history, len(rows)


def coming_up(today: date, end: date, recurring: list) -> list:
    """Every date on which a recurring item falls due up to `end`, oldest unpaid one first. Something
    already due is placed on tomorrow, the first day of the forecast."""
    events = []
    for r in recurring:
        due = local_day(r.get("next_due"))
        guard = 0
        while due and due <= end and guard < 400:
            guard += 1
            events.append({"date": max(due, today + timedelta(days=1)), "due": due, "name": r["name"],
                           "amount": r["amount"], "type": "income" if r.get("type") == "income" else "expense",
                           "category": r.get("category"), "overdue": due <= today,
                           "status": "overdue" if due < today else "due_today" if due == today else "expected"})
            due = next_due(due, r["frequency"], r.get("due_day"))
    return sorted(events, key=lambda e: (e["date"], e["name"]))


def forecast_cashflow(today: date, balance: Optional[float], spending: list, recurring: list, debts: list,
                      days: int = FORECAST_DAYS, confirmed_income: float = 0.0) -> dict:
    """Project the next `days` days from the user's own records.

    balance:   money in bank/cash now, or None if none is recorded
    spending:  the last 30 days of expenses, each with a "day" (date)
    recurring: active recurring items (type "income" or "expense")
    debts:     debts with a minimum monthly payment (they have no due date, so it is spread evenly)
    confirmed_income: income transactions recorded in the last 30 days (shown, not projected)

    Income comes in three kinds and only "expected" is projected. Confirmed income is already part of
    the recorded balance. Overdue income (due before today, never posted) may not have arrived and may
    never arrive, so it is reported separately and never added to the balance or the month check.
    Nothing is invented: unknown income or balance is reported as unknown."""
    emis, unpaired = emis_not_covered(recurring, debts)
    daily, history, entries = everyday_spending(today, spending, recurring, debts, days)
    end = today + timedelta(days=days)
    events = coming_up(today, end, recurring)
    counted = [e for e in events if not (e["type"] == "income" and e["status"] == "overdue")]
    income = sum(e["amount"] for e in counted if e["type"] == "income")
    overdue_income = sum(e["amount"] for e in events if e["type"] == "income") - income
    bills = sum(e["amount"] for e in events if e["type"] == "expense")
    outgo = bills + emis + daily * days
    has_income = any(r.get("type") == "income" for r in recurring)
    # A monthly salary paid on the 1st comes 31 days later in a long month, one day after a 30-day window.
    # Comparing a month of bills with no salary at all would be a false alarm, so that one is counted.
    just_after = [e for e in coming_up(today, end + timedelta(days=1), [
        r for r in recurring if r.get("type") == "income" and r["frequency"] == "monthly"
        and not any(e["name"] == r["name"] and e["type"] == "income" and e["status"] != "overdue" for e in events)])
        if e["status"] != "overdue" and e["due"] > end]
    income += sum(e["amount"] for e in just_after)

    forecast, warnings, bal = [], [], balance
    if balance is not None:
        for i in range(1, days + 1):
            day = today + timedelta(days=i)
            bal += sum(e["amount"] if e["type"] == "income" else -e["amount"] for e in counted if e["date"] == day)
            bal -= daily + emis / days
            forecast.append({"day": i, "date": day.isoformat(), "balance": round(bal, 2)})
            if bal < LOW_BALANCE and not warnings:
                warnings.append({"day": i, "date": day.isoformat(),
                                 "message": f"Balance may fall below ₹2,000 around {day.day} {day:%b}"})

    notes = []
    if balance is None:
        notes.append("Add your bank balance in Net Worth to see a balance forecast.")
    if not has_income:
        notes.append("No expected income is set, so none is included. Add your salary or allowance as recurring income.")
    for e in just_after:
        notes.append(f"{e['name']} is expected on {e['due'].day} {e['due']:%b}, a day after these {days} days. It counts as income for the month.")
    if entries:
        notes.append(f"Everyday spending is your average over the last {history} days, leaving out recurring items.")
    else:
        notes.append("No everyday spending is recorded in the last 30 days, so it is counted as ₹0.")
    if overdue_income:
        notes.append(f"{rupees(overdue_income)} of overdue income is left out, because it hasn't been confirmed. "
                     "If it arrived, post it in Recurring.")
    if unpaired and emis > 0:
        which = ", ".join(str(r["name"]) for r in unpaired[:3])
        notes.append(f"{which}: not matched to one of your debts, so both are counted. "
                     "If it pays one of them, choose that debt in Recurring.")
    if emis:
        notes.append("Minimum debt payments have no due date in NugVio, so they are spread evenly over the month.")
    return {
        "avg_daily_spend": round(daily, 2), "forecast": forecast, "warnings": warnings,
        "starting_balance": None if balance is None else round(balance, 2),
        "upcoming": [{**e, "date": e["date"].isoformat(), "due": e["due"].isoformat()} for e in events][:60],
        "month_check": {
            "expected_income": round(income, 2) if has_income else None,
            "overdue_income": round(overdue_income, 2),            # not counted
            "confirmed_income": round(confirmed_income, 2),        # last 30 days, already in the balance
            "bills": round(bills, 2), "debt_payments": round(emis, 2), "everyday": round(daily * days, 2),
            "total_outgo": round(outgo, 2),
            "left_over": round(income - outgo, 2) if has_income else None,
            "status": "unknown" if not has_income else "enough" if income >= outgo else "short",
        },
        "confidence": "low" if history < 14 or entries < 5 else "good",
        "notes": notes,
    }


# ------------------ UNTIL PAYDAY ------------------
ESSENTIAL_CATEGORIES = {"Rent", "Bills", "Food", "Healthcare", "EMI", "Education"}
TIGHT = 1000            # less than this left on payday is called "tight"


def payday_outlook(today: date, balance: Optional[float], spending: list, recurring: list, debts: list) -> dict:
    """"Will my money last until my next payday?", from the user's own records only.

    Payday is the next date of the largest recurring income. Only money already recorded in accounts is
    counted: not the salary itself, not other income that may arrive before it. Bills due on payday are left
    out, because the salary can pay them. Minimum debt payments have no date, so each one is assumed to fall
    due before payday. Anything unknown is listed in `needs`, and never replaced by a guess."""
    incomes = [r for r in recurring if r.get("type") == "income" and local_day(r.get("next_due"))]
    payday, job = None, None
    if incomes:
        job = max(incomes, key=lambda r: (r["amount"], -local_day(r["next_due"]).toordinal()))
        payday = local_day(job["next_due"])
        while payday <= today:                # due today or late: it isn't here yet, so look at the one after
            payday = next_due(payday, job["frequency"], job.get("due_day"))
    needs = [k for k, missing in (("balance", balance is None), ("payday", payday is None)) if missing]
    late = bool(job) and local_day(job["next_due"]) <= today
    out = {"status": "unknown", "needs": needs, "payday": payday.isoformat() if payday else None,
           "income_name": job["name"] if job else None, "income_amount": job["amount"] if job else None,
           "income_late": late, "balance": None if balance is None else round(balance, 2)}
    if payday is None:
        return {**out, "days": None, "actions": []}

    days = (payday - today).days
    bills = [e for e in coming_up(today, payday - timedelta(days=1), recurring) if e["type"] == "expense"]
    bills_total = sum(e["amount"] for e in bills)
    debt_total = emis_not_covered(recurring, debts)[0] * -(-days // 31)       # once per month started
    daily, history, _ = everyday_spending(today, spending, recurring, debts)
    out.update({"days": days, "bills": round(bills_total, 2), "debt_payments": round(debt_total, 2),
                "everyday": round(daily * days, 2) if history else None, "daily_average": round(daily, 2) if history else None,
                "upcoming": [{**e, "date": e["date"].isoformat(), "due": e["due"].isoformat()} for e in bills][:20], "actions": []})
    if balance is None:
        return out

    after_bills = balance - bills_total - debt_total
    left = after_bills - daily * days
    per_day = max(0.0, after_bills) / days
    out.update({"after_bills": round(after_bills, 2), "left": round(left, 2) if history else None, "per_day": round(per_day, 2)})
    out["status"] = ("short" if after_bills < 0 or (history and left < 0) else
                     "bills_covered" if not history else "tight" if left < TIGHT else "enough")
    # The day the money runs out, if it does before payday.
    bal = balance
    for i in range(1, days + 1):
        day = today + timedelta(days=i)
        bal -= sum(e["amount"] for e in bills if e["date"] == day) + daily + debt_total / days
        if bal < -0.005:
            out["runs_out"] = day.isoformat()
            break

    act = out["actions"]
    overdue = [e for e in bills if e["status"] == "overdue"]
    if overdue:
        act.append({"text": f"Check {overdue[0]['name']}" + (f" and {len(overdue) - 1} more" if len(overdue) > 1 else "")
                    + ": the due date has passed. If it's paid, mark it in Recurring.", "route": "/app/recurring", "label": "Check bills"})
    if after_bills < 0:
        act.append({"text": f"Bills and debt payments before payday are {rupees(-after_bills)} more than you have. Ask now, before "
                            "the due date, if one can be paid later or in parts.", "route": "/app/recurring", "label": "See bills"})
    elif history and left < 0:
        act.append({"text": f"Keep everyday spending to about {rupees(per_day)} a day. You usually spend {rupees(daily)}.",
                    "route": "/app/budgets", "label": "Set a budget"})
    if out["status"] in ("short", "tight"):
        later = [e for e in bills if e["category"] not in ESSENTIAL_CATEGORIES and e["status"] != "overdue"]
        if later:
            names = ", ".join(dict.fromkeys(e["name"] for e in later[:3]))
            act.append({"text": f"Pausing {names} until payday would keep {rupees(sum(e['amount'] for e in later))} free.",
                        "route": "/app/recurring", "label": "Review"})
    if out["status"] in ("enough", "bills_covered"):
        act.append({"text": f"After bills, {rupees(per_day)} a day lasts until payday.", "route": "/app/expenses", "label": "Add spending"})
    return out


def monthly_room(today: date, spending: list, recurring: list, debts: list) -> Optional[float]:
    """Estimated money left in a usual month: expected income minus recurring items, minimum debt payments and
    average everyday spending. None when no income is set, because then it can't be known."""
    incomes = [r for r in recurring if r.get("type") == "income"]
    if not incomes:
        return None
    per_month = lambda rows: sum(r["amount"] * PER_MONTH.get(r["frequency"], 1) for r in rows)   # noqa: E731
    return (per_month(incomes) - per_month([r for r in recurring if r.get("type") != "income"])
            - emis_not_covered(recurring, debts)[0] - everyday_spending(today, spending, recurring, debts)[0] * 30)


_EMERGENCY = re.compile(r"\bemergency (?:fund|savings?|corpus|money|reserve|cushion)\b|^emergency$", re.I)


def is_emergency_goal(goal: dict) -> bool:
    """Chosen by the user, or named like one. "Emergency laptop repair" is an ordinary goal."""
    return bool(goal.get("emergency")) or bool(_EMERGENCY.search(" ".join(str(goal.get("title") or "").split())))


# ------------------ FORMATTING ------------------
def rupees(amount: float) -> str:
    """Whole rupees with Indian commas: 150000 -> "₹1,50,000"."""
    n = int(round(amount))
    head, tail = str(abs(n))[:-3], str(abs(n))[-3:]
    head = re.sub(r"(?<=\d)(?=(?:\d\d)+$)", ",", head)
    return ("-" if n < 0 else "") + "₹" + (f"{head},{tail}" if head else tail)


# ------------------ CATEGORIES ------------------
CATEGORIES = ["Food", "Travel", "Shopping", "Bills", "Healthcare", "Entertainment", "Rent", "EMI", "Education",
              "Investments", "Other"]
KEYWORD_MAP = {
    "EMI": ["emi", "loan repayment", "loan instalment", "loan installment"],
    "Education": ["tuition", "college fee", "school fee", "semester fee", "exam fee", "course fee", "udemy",
                  "coursera", "textbook", "coaching"],
    "Food": ["zomato", "swiggy", "restaurant", "cafe", "coffee", "food", "dominos", "pizza", "meal", "lunch", "dinner",
             "breakfast", "starbucks", "mcdonald", "kfc", "chai", "biryani", "grocery", "groceries", "blinkit",
             "zepto", "bigbasket"],
    "Travel": ["uber", "ola", "rapido", "flight", "irctc", "train", "bus", "petrol", "fuel", "metro", "auto", "taxi",
               "indigo", "airasia", "makemytrip"],
    "Shopping": ["amazon", "flipkart", "myntra", "ajio", "nykaa", "meesho", "shirt", "clothes", "shopping", "shoes",
                 "dress"],
    "Bills": ["electricity", "water", "gas", "airtel", "jio", "vi", "vodafone", "bill", "recharge", "wifi",
              "broadband", "dth"],
    "Healthcare": ["pharmacy", "doctor", "hospital", "medicine", "medical", "apollo", "1mg", "pharmeasy", "clinic",
                   "checkup"],
    "Entertainment": ["netflix", "prime", "hotstar", "spotify", "youtube", "movie", "bookmyshow", "pvr", "inox",
                      "game", "concert"],
    "Rent": ["rent", "landlord", "pg fee", "hostel"],
    "Investments": ["mutual fund", "sip", "stock", "zerodha", "groww", "kuvera", "invest", "fd", "rd", "bond", "gold"],
}


def _keyword_pattern(words) -> "re.Pattern":
    # Keywords must start a word, so "chocolate" isn't an Ola ride. Longer ones may continue
    # ("zomatoonline", "restaurants"); short ones must be the whole word, or "rent" would match "rental".
    return re.compile(r"\b(?:" + "|".join(
        re.escape(w) + ("" if len(w) >= 6 else r"s?\b") for w in words) + ")", re.I)


_PATTERNS = {cat: _keyword_pattern(words) for cat, words in KEYWORD_MAP.items()}


def categorize(description: str) -> Optional[str]:
    return next((cat for cat, pattern in _PATTERNS.items() if pattern.search(description)), None)
