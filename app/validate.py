"""Arithmetic and sanity checks. Every check explains itself in plain English."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from .money import ZERO, fmt, money_equal, parse_money, parse_qty, q


def _v(fields, name):
    f = fields.get(name) or {}
    return f.get("value")


def check(cid, label, status, detail, refs=None):
    return {"id": cid, "label": label, "status": status, "detail": detail, "refs": refs or []}


def run_math_checks(fields: dict, items: list[dict], today: date | None = None) -> list[dict]:
    out = []
    today = today or date.today()

    # 1. required fields
    missing = [n.replace("_", " ") for n in ("vendor", "invoice_number", "invoice_date", "total") if not _v(fields, n)]
    if missing:
        out.append(check("required", "Required fields", "fail", "Missing: " + ", ".join(missing) + ".",
                         [f"field:{m.replace(' ', '_')}" for m in missing]))
    else:
        out.append(check("required", "Required fields", "pass", "Vendor, invoice number, date and total are present."))

    # 2. line math qty x price = amount
    line_sum = ZERO
    bad = []
    unreadable = 0
    for i, it in enumerate(items):
        qty, price, amount = parse_qty(it.get("qty")), parse_money(it.get("unit_price")), parse_money(it.get("amount"))
        if amount is not None:
            line_sum += amount
        if qty is None or price is None or amount is None:
            unreadable += 1
            continue
        expected = q(qty * price)
        if not money_equal(expected, amount):
            bad.append(f"Line {i + 1}: {qty} × {fmt(price)} = {fmt(expected)}, but the invoice says {fmt(amount)} "
                       f"(difference {fmt(amount - expected)}).")
            out_ref = f"line:{i}"
            bad_refs = [out_ref]
            out.append(check(f"line_{i}", f"Line {i + 1} math", "fail", bad[-1], bad_refs))
    if not items:
        out.append(check("lines", "Line items", "warn", "No line item table was found. Totals are checked on their own."))
    elif not bad:
        extra = f" ({unreadable} line(s) could not be fully read)" if unreadable else ""
        out.append(check("lines", "Line math", "pass" if not unreadable else "warn",
                         f"Quantity × unit price = amount on every line{extra}."))

    subtotal = parse_money(_v(fields, "subtotal"))
    tax = parse_money(_v(fields, "tax")) or ZERO
    shipping = parse_money(_v(fields, "shipping")) or ZERO
    discount = parse_money(_v(fields, "discount")) or ZERO
    total = parse_money(_v(fields, "total"))
    rate = _v(fields, "tax_rate")

    # 3. lines add up to subtotal
    if items and subtotal is not None:
        if money_equal(line_sum, subtotal):
            out.append(check("subtotal", "Lines add up to subtotal", "pass",
                             f"Sum of lines {fmt(line_sum)} = subtotal {fmt(subtotal)}."))
        else:
            out.append(check("subtotal", "Lines add up to subtotal", "fail",
                             f"Sum of lines is {fmt(line_sum)}, but the subtotal says {fmt(subtotal)} "
                             f"(difference {fmt(subtotal - line_sum)}).", ["field:subtotal"]))

    # 4. tax = subtotal x rate
    if rate and subtotal is not None and _v(fields, "tax") is not None:
        expected_tax = q(subtotal * Decimal(rate) / 100)
        if money_equal(expected_tax, tax):
            out.append(check("tax", "Tax", "pass", f"{rate}% of {fmt(subtotal)} = {fmt(expected_tax)}."))
        else:
            out.append(check("tax", "Tax", "fail",
                             f"{rate}% of {fmt(subtotal)} is {fmt(expected_tax)}, but the invoice charges {fmt(tax)} "
                             f"(overcharge {fmt(tax - expected_tax)}).", ["field:tax"]))

    # 5. total = subtotal + tax + shipping - discount
    if subtotal is not None and total is not None:
        expected_total = q(subtotal + tax + shipping - abs(discount))
        parts = f"{fmt(subtotal)} + tax {fmt(tax)}"
        if shipping:
            parts += f" + shipping {fmt(shipping)}"
        if discount:
            parts += f" − discount {fmt(abs(discount))}"
        if money_equal(expected_total, total):
            out.append(check("total", "Total", "pass", f"{parts} = {fmt(total)}."))
        else:
            out.append(check("total", "Total", "fail",
                             f"{parts} = {fmt(expected_total)}, but the total says {fmt(total)}.", ["field:total"]))

    # 6. dates
    inv_d, due_d = _v(fields, "invoice_date"), _v(fields, "due_date")
    try:
        inv_date = date.fromisoformat(inv_d) if inv_d else None
        due_date = date.fromisoformat(due_d) if due_d else None
    except ValueError:
        inv_date = due_date = None
        out.append(check("dates", "Dates", "fail", "A date is not in YYYY-MM-DD format.", ["field:invoice_date"]))
    if inv_date and due_date and due_date < inv_date:
        out.append(check("dates", "Dates", "fail", f"Due date {due_date} is before the invoice date {inv_date}.",
                         ["field:due_date"]))
    elif inv_date and inv_date > today:
        out.append(check("dates", "Dates", "warn", f"Invoice date {inv_date} is in the future.",
                         ["field:invoice_date"]))
    elif inv_date:
        out.append(check("dates", "Dates", "pass", "Invoice date and due date are in order."))
    return out
