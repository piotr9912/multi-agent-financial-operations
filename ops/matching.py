"""One case per business key. All arithmetic uses integer minor units."""

import csv
import io
import re
from datetime import date
from decimal import Decimal

KEY = ["account", "reference", "currency"]
HEADER = KEY + ["date", "amount"]


def money(cents):
    return f"{Decimal(int(cents)) / 100:.2f}"


def parse(text, side):
    if len(text.encode()) > 1_000_000:
        raise ValueError(f"{side}: 1 MB limit")
    rows = []
    reader = csv.reader(io.StringIO(text.removeprefix("\ufeff")), strict=True)
    try:
        if next(reader, None) != HEADER:
            raise ValueError(f"{side}: expected {','.join(HEADER)}")
        for fields in reader:
            error = f"{side}, line {reader.line_num}"
            if len(rows) >= 1000:
                raise ValueError(f"{side}: max 1000 rows")
            if len(fields) != 5:
                raise ValueError(error + " — expected 5 columns")
            account, ref, ccy, day, amount = fields
            if not all(
                re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,47}", x)
                for x in (account, ref)
            ):
                raise ValueError(error + " — invalid account or reference")
            if ccy not in {"USD", "EUR", "GBP", "PLN", "CHF"}:
                raise ValueError(error + " — unsupported currency")
            try:
                if date.fromisoformat(day).isoformat() != day:
                    raise ValueError
            except ValueError:
                raise ValueError(error + " — expected YYYY-MM-DD") from None
            if not re.fullmatch(r"-?[0-9]{1,12}(?:\.[0-9]{1,2})?", amount):
                raise ValueError(error + " — invalid amount")
            rows.append(
                [account, ref, ccy, day, int(Decimal(amount) * 100), reader.line_num]
            )
    except csv.Error:
        raise ValueError(f"{side}: malformed CSV near line {reader.line_num}") from None
    if not rows:
        raise ValueError(f"{side}: no entries")
    return [dict(zip(HEADER + ["line"], row)) for row in rows]


def classify(bank, ledger):
    if max(len(bank), len(ledger)) > 1:
        return "Repeated key"
    if not bank:
        return "Ledger only"
    if not ledger:
        return "Bank only"
    amount = bank[0]["amount"] != ledger[0]["amount"]
    day = bank[0]["date"] != ledger[0]["date"]
    if amount:
        return "Amount + date" if day else "Amount"
    return "Date" if day else "Matched"


def group(frame):
    groups = {}
    for entry in frame:
        row = entry.copy()
        key = tuple(row.pop(field) for field in KEY)
        row["amount"] = money(row["amount"])
        groups.setdefault(key, []).append(row)
    return groups


def total(rows):
    return sum(int(Decimal(row["amount"]) * 100) for row in rows)


def reconcile(bank, ledger):
    left, right = group(bank), group(ledger)
    cases = []
    checks = {}
    for key in sorted(left.keys() | right.keys()):
        b, l = left.get(key, []), right.get(key, [])
        reason = classify(b, l)
        diff = total(b) - total(l)
        cases.append(
            dict(
                zip(KEY, key),
                bank=b,
                ledger=l,
                delta=money(diff),
                reason=reason,
            )
        )
        checks[key[2]] = checks.get(key[2], 0) + diff
    controls = []
    for currency, diff in sorted(checks.items()):
        a, b = [
            sum(r["amount"] for r in frame if r["currency"] == currency)
            for frame in (bank, ledger)
        ]
        if a - b != diff:
            raise RuntimeError("Control total failed")
        controls.append(
            {
                "currency": currency,
                "bank": money(a),
                "ledger": money(b),
                "delta": money(diff),
            }
        )

    return {
        "cases": cases,
        "controls": controls,
        "bank_rows": len(bank),
        "ledger_rows": len(ledger),
    }
