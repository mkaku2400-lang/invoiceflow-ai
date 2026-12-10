"""Duplicate and near-duplicate detection with a plain-English reason for every match."""
from __future__ import annotations

import re
from datetime import date

from .money import fmt, money_equal, parse_money
from .parse import norm_vendor

NEAR_DAYS = 14


def norm_number(num: str | None) -> str:
    """'SC-0042' and 'SC42' -> 'SC42' (punctuation and leading zeros removed)."""
    s = re.sub(r"[^A-Z0-9]", "", (num or "").upper())
    return re.sub(r"(?<![0-9])0+(?=[0-9])", "", s)


def find_duplicates(inv: dict, others: list[dict]) -> list[dict]:
    """inv/others: dicts with id, file_hash, vendor, invoice_number, invoice_date, total, label."""
    out = []
    v = norm_vendor(inv.get("vendor") or "")
    num = inv.get("invoice_number") or ""
    total = parse_money(inv.get("total"))
    try:
        d = date.fromisoformat(inv["invoice_date"]) if inv.get("invoice_date") else None
    except ValueError:
        d = None
    for o in others:
        if o["id"] == inv.get("id"):
            continue
        reasons = []
        kind = None
        if inv.get("file_hash") and inv["file_hash"] == o.get("file_hash"):
            reasons.append("The exact same file was already uploaded.")
            kind = "exact"
        same_vendor = v and v == norm_vendor(o.get("vendor") or "")
        if same_vendor and num:
            if num == (o.get("invoice_number") or ""):
                reasons.append(f"Same vendor and the same invoice number ({num}).")
                kind = "exact"
            elif norm_number(num) == norm_number(o.get("invoice_number")):
                reasons.append(f"Invoice numbers {num} and {o.get('invoice_number')} are the same once dashes and "
                               "leading zeros are removed.")
                kind = kind or "near"
        if same_vendor and total is not None and parse_money(o.get("total")) is not None \
                and money_equal(total, parse_money(o["total"])):
            try:
                od = date.fromisoformat(o["invoice_date"]) if o.get("invoice_date") else None
            except ValueError:
                od = None
            if d and od and abs((d - od).days) <= NEAR_DAYS:
                gap = abs((d - od).days)
                reasons.append(f"Same vendor and same amount ({fmt(total)}), invoice dates "
                               f"{'on the same day' if gap == 0 else f'{gap} day(s) apart'}.")
                kind = kind or "near"
        if reasons:
            out.append({"invoice_id": o["id"], "kind": kind, "label": o.get("label", f"#{o['id']}"),
                        "status": o.get("status"), "reasons": reasons})
    return out
