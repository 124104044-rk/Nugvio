"""Turn pasted bank/UPI text messages into transactions the user can review.

The user pastes the text themselves: a website can't read a phone's SMS. Nothing is saved here and
the message text is never stored or logged. Only amount, date, direction, who it was with and the
bank's reference number come out; account and card numbers are ignored.
"""
import re
from datetime import date
from typing import Optional

from finance import categorize

MAX_TEXT = 20_000
MAX_MESSAGES = 100

_NUM = r"(\d[\d,]{0,14}(?:\.\d{1,2})?)"
_AMOUNT = re.compile(r"(?:\brs\b\.?|\binr\b|₹)\s{0,3}" + _NUM, re.I)
_AMOUNT_BARE = re.compile(r"\b(?:debited|credited)\s+(?:by|for|with)\s+" + _NUM, re.I)   # SBI leaves out "Rs"
_BALANCE_BEFORE = re.compile(r"(?:bal(?:ance)?|limit|lmt|avl|avbl|available)\b[^.;\n]{0,20}$", re.I)
_OUT = re.compile(r"\b(?:debited|spent|paid|sent|withdrawn|purchase|deducted)\b", re.I)
_IN = re.compile(r"\b(?:credited|received|deposited|refunded|refund)\b", re.I)
_IGNORE = re.compile(
    r"\b(?:otp|one[- ]time password|declined|failed|unsuccessful|reversed|has requested|requested money|"
    r"collect request|will be (?:debited|deducted|credited)|is due|due on|payment due|minimum due|"
    r"pre-?approved|apply now|eligible for)\b", re.I)
_REF = re.compile(r"\b(?:upi|ref(?:erence)?|refno|utr|imps|neft|rrn|txn)\b[^0-9\n]{0,15}([0-9]{9,22})\b", re.I)
_MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
_DATE_ISO = re.compile(r"(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d)")
_DATE_NUM = re.compile(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](20\d\d|\d\d)(?!\d)")
_DATE_MON = re.compile(r"(?<!\d)(\d{1,2})[- ]?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]{0,6}[- ,]{0,2}(20\d\d|\d\d)(?!\d)", re.I)
_WHO_END = r"(?=\s+(?:on|via|using|ref|refno|upi|thru|through|dated|avl|from|at)\b|\s*[(;,\n]|\.(?:\s|$|[A-Z])|\s*-\s|$)"
_WHO = r"([A-Za-z0-9][A-Za-z0-9 &'@._*-]{1,58}?)"
_PAYEE = [re.compile(p + _WHO + _WHO_END, re.I) for p in (
    r"\bto\s+vpa\s+", r"\btrf\s+to\s+", r"\bat\s+", r"\binfo:?\s+", r"\b(?:paid|sent|transferred)\b[^;\n]{0,80}?\bto\s+",
    r"\bto\s+(?!a/?c\b|acc|your\b)")] + [re.compile(r";\s*" + _WHO + r"\s+credited", re.I)]
_PAYER = [re.compile(p + _WHO + _WHO_END, re.I) for p in (r"\bfrom\s+vpa\s+", r"\bfrom\s+(?!a/?c\b|acc|your\b)", r"\bby\s+(?!neft|imps|upi|rs|inr)")]
_ACCOUNT_LIKE = re.compile(r"\b(?:a/?c|acct|account|card|bank)\b|[x*]{2,}\d+|^\W*\d+\W*$", re.I)


def _split(text: str) -> list:
    """One message per blank-line block; a block where several lines look complete is one per line."""
    out = []
    for block in re.split(r"\n\s*\n", text.replace("\r", "")):
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        complete = [ln for ln in lines if (_AMOUNT.search(ln) or _AMOUNT_BARE.search(ln)) and (_OUT.search(ln) or _IN.search(ln))]
        out.extend(lines if len(complete) > 1 else [" ".join(lines)] if lines else [])
    return [m[:1000] for m in out]


def _amount(msg: str) -> Optional[float]:
    for m in list(_AMOUNT.finditer(msg)) + list(_AMOUNT_BARE.finditer(msg)):
        if _BALANCE_BEFORE.search(msg[:m.start()]):
            continue      # "Avl Bal Rs 5,000" is a balance, not the payment
        value = float(m.group(1).replace(",", ""))
        if value > 0:
            return value
    return None


def _date(msg: str) -> Optional[date]:
    for pattern, order in ((_DATE_ISO, "ymd"), (_DATE_MON, "dmy"), (_DATE_NUM, "dmy")):
        for m in pattern.finditer(msg):
            a, b, c = m.groups()
            y, mth, d = (a, b, c) if order == "ymd" else (c, b, a)
            try:
                return date(int(y) + (2000 if len(y) == 2 else 0), _MONTHS.get(mth.lower()[:3]) or int(mth), int(d))
            except ValueError:
                continue
    return None


def _party(msg: str, income: bool) -> Optional[str]:
    for pattern in (_PAYER if income else _PAYEE):
        for m in pattern.finditer(msg):
            name = m.group(1).split("@")[0].strip(" .-_*")
            if len(name) >= 2 and not _ACCOUNT_LIKE.search(name):
                return " ".join(name.split())[:60]
    return None


def parse_messages(text: str, today: date) -> dict:
    """{"items": [...], "skipped": n}. Skipped = OTPs, failed/future payments, offers, unreadable text."""
    items, skipped = [], 0
    for msg in _split(text)[:MAX_MESSAGES]:
        out, inc, amount = _OUT.search(msg), _IN.search(msg), _amount(msg)
        if _IGNORE.search(msg) or not amount or not (out or inc):
            skipped += 1
            continue
        # "Acct debited for Rs 240; SWIGGY credited": the first verb is about the user's own account.
        income = bool(inc and (not out or inc.start() < out.start()))
        day, ref = _date(msg), _REF.search(msg)
        day_known = day is not None and day <= today and (today - day).days < 3660
        name = _party(msg, income)
        items.append({
            "type": "income" if income else "expense", "amount": amount,
            "description": name or ("Money received" if income else "Bank payment"),
            "category": "Income" if income else categorize(name or "") or "Other",
            "date": (day if day_known else today).isoformat(), "date_guessed": not day_known,
            "ref": ref.group(1) if ref else None,
        })
    return {"items": items, "skipped": skipped}
