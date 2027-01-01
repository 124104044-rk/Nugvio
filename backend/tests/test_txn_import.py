"""Bank/UPI message parsing. All messages are invented, in the usual bank formats."""
import os
import sys
import time
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from txn_import import parse_messages  # noqa: E402

TODAY = date(2027, 1, 10)


@pytest.mark.parametrize("msg,kind,amount,day,who,ref", [
    ("Rs.500.00 debited from a/c **1234 on 05-01-27 to VPA zomato@hdfcbank (UPI Ref No 412345678901). Not you? Call 18002586161",
     "expense", 500, "2027-01-05", "zomato", "412345678901"),
    ("ICICI Bank Acct XX123 debited for Rs 240.00 on 05-Jan-27; SWIGGY credited. UPI:412345678902.",
     "expense", 240, "2027-01-05", "SWIGGY", "412345678902"),
    ("Dear UPI user A/C X1234 debited by 120.0 on date 05Jan27 trf to RAMESH KUMAR Refno 412345678903",
     "expense", 120, "2027-01-05", "RAMESH KUMAR", "412345678903"),
    ("Sent Rs.100.00 from Kotak Bank AC X1234 to chaiwala@okaxis on 05-01-27.UPI Ref 412345678904",
     "expense", 100, "2027-01-05", "chaiwala", "412345678904"),
    ("Spent Rs.1,450.50 On HDFC Bank Card 1234 At AMAZON On 2027-01-05:20:11:09", "expense", 1450.5, "2027-01-05", "AMAZON", None),
    ("INR 25,000.00 credited to your A/c XX1234 on 01-01-27 by NEFT from ACME PVT LTD. Avl Bal INR 30,500.00",
     "income", 25000, "2027-01-01", "ACME PVT LTD", None),
    ("Avl Bal Rs 9,000. Rs 75 paid to Metro Card on 04/01/2027", "expense", 75, "2027-01-04", None, None),
])
def test_bank_formats(msg, kind, amount, day, who, ref):
    r = parse_messages(msg, TODAY)
    assert r["skipped"] == 0 and len(r["items"]) == 1, r
    i = r["items"][0]
    assert (i["type"], i["amount"], i["date"], i["ref"], i["date_guessed"]) == (kind, amount, day, ref, False)
    if who:
        assert i["description"] == who
    assert "1234" not in i["description"]


@pytest.mark.parametrize("msg", [
    "123456 is your OTP for a payment of Rs 500 to be debited", "Your payment of Rs 500 to X failed. Amount debited will be refunded",
    "Rs 999 will be debited on 08-01-27 for Netflix", "AMAN has requested Rs 300 on UPI. Paid?",
    "Your card bill Rs 5000 is due on 12-01-27. Amount paid: nil", "Pre-approved loan of Rs 5,00,000 credited in minutes! Apply now",
    "Avl Bal Rs 9,000 in a/c XX12, last debited yesterday", "hello there", "Rs 0 debited"])
def test_non_transactions_are_skipped(msg):
    assert parse_messages(msg, TODAY) == {"items": [], "skipped": 1}


def test_several_messages_and_guessed_dates():
    r = parse_messages("Rs 10 paid to A1 Stores\nRs 20 paid to Uber on 09-01-27\n\nRs 30 received\nfrom Asha on 20-02-27\n\njunk", TODAY)
    assert [(i["amount"], i["type"], i["date_guessed"]) for i in r["items"]] == [
        (10, "expense", True), (20, "expense", False), (30, "income", True)]   # a future date isn't trusted
    assert r["items"][1]["category"] == "Travel" and r["skipped"] == 1


def test_hostile_input_is_fast():
    start = time.monotonic()
    for s in ("Rs 1 paid to " + "a " * 9000, "1," * 10_000, "debited by " * 1800, "Rs" * 10_000, "sent " * 4000, "\n".join(["Rs 1 paid to a"] * 1300)):
        assert len(parse_messages(s[:20_000], TODAY)["items"]) <= 100
    assert time.monotonic() - start < 3
