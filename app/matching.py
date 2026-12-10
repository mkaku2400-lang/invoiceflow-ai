"""Three-way match: purchase order vs goods receipt vs invoice, with tolerances."""
from __future__ import annotations

import difflib
import re
from decimal import Decimal

from .money import fmt, parse_money, parse_qty, q
from .parse import norm_vendor


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _similar(a: str, b: str) -> float:
    """Word overlap, or character similarity ignoring spaces/punctuation ('1 L' == '1L')."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    jaccard = len(ta & tb) / len(ta | tb)
    ca, cb = "".join(sorted(ta)), "".join(sorted(tb))
    compact = difflib.SequenceMatcher(None, re.sub(r"[^a-z0-9]", "", a.lower()),
                                      re.sub(r"[^a-z0-9]", "", b.lower())).ratio()
    return max(jaccard, compact if compact >= 0.85 else 0.0, 1.0 if ca == cb else 0.0)


def match_line(item: dict, po_lines: list[dict]) -> int | None:
    sku = (item.get("sku") or "").strip().upper()
    if sku:
        for i, pl in enumerate(po_lines):
            if (pl.get("sku") or "").strip().upper() == sku:
                return i
    scores = [(_similar(item.get("description", ""), pl.get("description", "")), i) for i, pl in enumerate(po_lines)]
    best = max(scores, default=(0, None))
    return best[1] if best[0] >= 0.5 else None


def billed_before(po: dict, earlier_invoices: list[dict]) -> dict[int, tuple[Decimal, list[str]]]:
    """Quantity per PO line already billed on earlier invoices for the same PO."""
    out: dict[int, tuple[Decimal, list[str]]] = {}
    for inv in earlier_invoices:
        for it in inv["items"]:
            idx = match_line(it, po["lines"])
            q_ = parse_qty(it.get("qty"))
            if idx is None or q_ is None:
                continue
            total, labels = out.get(idx, (Decimal("0"), []))
            out[idx] = (total + q_, labels + [inv["label"]])
    return out


def three_way_match(po_number: str | None, vendor: str | None, items: list[dict], po: dict | None,
                    receipts: list[dict], price_tol_pct: Decimal, qty_tol: Decimal = Decimal("0"),
                    earlier_invoices: list[dict] | None = None) -> dict:
    if not po_number:
        return {"status": "no_po", "summary": "No PO number on this invoice (non-PO spend). "
                "Three-way match does not apply; it goes through normal approval.", "lines": []}
    if po is None:
        return {"status": "po_not_found", "summary": f"{po_number} is printed on the invoice but does not exist in "
                "the purchase order list. Check with the buyer before paying.", "lines": []}
    issues = []
    if not items:
        issues.append(f"No line items were read from this invoice, so nothing could be matched to {po_number}.")
    if vendor and norm_vendor(vendor) != norm_vendor(po["vendor"]):
        issues.append(f"PO {po_number} was issued to {po['vendor']}, not {vendor}.")
    received: dict[int, Decimal] = {}
    for r in receipts:
        for rl in r["lines"]:
            idx = match_line(rl, po["lines"])
            if idx is not None:
                received[idx] = received.get(idx, Decimal("0")) + Decimal(str(rl["qty_received"]))
    before = billed_before(po, earlier_invoices or [])
    rows = []
    used = set()
    for line_no, it in enumerate(items):
        idx = match_line(it, po["lines"])
        inv_qty = parse_qty(it.get("qty"))
        inv_price = parse_money(it.get("unit_price"))
        row = {"description": it.get("description") or it.get("sku") or "", "invoice_qty": str(inv_qty) if inv_qty is not None else None,
               "invoice_price": fmt(inv_price) if inv_price is not None else None,
               "po_qty": None, "po_price": None, "received_qty": None, "price_diff_pct": None,
               "status": "ok", "notes": [], "ref": f"line:{line_no}"}
        if idx is None:
            row["status"] = "fail"
            row["notes"].append("This line is not on the purchase order.")
            rows.append(row)
            continue
        used.add(idx)
        pl = po["lines"][idx]
        po_price = Decimal(str(pl["unit_price"]))
        po_qty = Decimal(str(pl["qty"]))
        rec = received.get(idx, Decimal("0"))
        row.update(po_qty=str(po_qty), po_price=fmt(po_price), received_qty=str(rec))
        if inv_price is not None and po_price:
            diff = q((inv_price - po_price) / po_price * 100)
            row["price_diff_pct"] = str(diff)
            if abs(diff) > price_tol_pct:
                row["status"] = "fail"
                row["notes"].append(f"Price {fmt(inv_price)} vs PO {fmt(po_price)} ({diff:+}%), "
                                    f"over the {price_tol_pct}% tolerance.")
            elif diff:
                row["notes"].append(f"Price differs by {diff:+}% (within tolerance).")
        if inv_qty is None or inv_price is None:
            row["status"] = "fail"
            row["notes"].append("Quantity or price was not read, so this line cannot be checked yet.")
        if inv_qty is not None:
            prev_qty, prev_labels = before.get(idx, (Decimal("0"), []))
            row["billed_before"] = str(prev_qty)
            if inv_qty > rec + qty_tol:
                row["status"] = "fail"
                row["notes"].append(f"Billed for {inv_qty} but only {rec} received.")
            elif prev_qty and inv_qty + prev_qty > rec + qty_tol:
                row["status"] = "fail"
                row["notes"].append(f"{prev_qty} already billed on {', '.join(prev_labels)}; with this invoice "
                                    f"{prev_qty + inv_qty} billed but only {rec} received.")
            if inv_qty > po_qty + qty_tol:
                row["status"] = "fail"
                row["notes"].append(f"Billed for {inv_qty} but the PO was for {po_qty}.")
        rows.append(row)
    fails = [r for r in rows if r["status"] == "fail"]
    if issues or fails:
        details = [f"{r['description'] or 'Line ' + str(int(r['ref'].split(':')[1]) + 1)}: {' '.join(r['notes'])}"
                   for r in fails]
        summary = " ".join(issues + details)
        return {"status": "mismatch", "summary": summary, "lines": rows, "po": po_number,
                "receipts": [r["receipt_number"] for r in receipts]}
    if not receipts:
        return {"status": "not_received", "summary": f"No goods receipt recorded for {po_number} yet. "
                "Hold payment until the goods arrive.", "lines": rows, "po": po_number, "receipts": []}
    return {"status": "matched", "summary": f"Every line matches {po_number} and goods receipt "
            f"{', '.join(r['receipt_number'] for r in receipts)} within tolerance.",
            "lines": rows, "po": po_number, "receipts": [r["receipt_number"] for r in receipts]}
