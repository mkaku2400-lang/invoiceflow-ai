"""Business logic: process documents, evaluate status, edits, approvals, posting, demo seed."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

from . import db
from .approval import required_approvers, rule_text
from .config import PAGES_DIR, SAMPLES_DIR, UPLOAD_DIR
from .duplicates import find_duplicates
from .exports import quickbooks_payload, xero_payload
from .extract import OCRUnavailable, load_document
from .matching import three_way_match
from .money import fmt, parse_money, parse_qty, plain
from .parse import extract_fields, parse_date
from .validate import run_math_checks

FINAL = {"approved", "rejected", "posted"}
EDITABLE_FIELDS = {"vendor", "invoice_number", "invoice_date", "due_date", "po_number", "subtotal", "tax",
                   "tax_rate", "shipping", "discount", "total", "currency"}


class UserError(ValueError):
    pass


# --------------------------------------------------------------------------- master data

def vendor_master(c) -> list[dict]:
    return [dict(r) for r in c.execute("SELECT name, email, category, account_code FROM vendors")]


def categories(c) -> dict:
    return {r["name"]: (r["category"], r["account_code"]) for r in c.execute("SELECT * FROM vendors")}


def load_po(c, po_number):
    r = c.execute("SELECT * FROM purchase_orders WHERE upper(po_number)=upper(?)", (po_number or "",)).fetchone()
    if not r:
        return None
    return {"po_number": r["po_number"], "vendor": r["vendor"], "date": r["date"], "lines": json.loads(r["lines_json"])}


def load_receipts(c, po_number):
    return [{"receipt_number": r["receipt_number"], "date": r["date"], "lines": json.loads(r["lines_json"])}
            for r in c.execute("SELECT * FROM receipts WHERE upper(po_number)=upper(?) ORDER BY date",
                               (po_number or "",))]


# --------------------------------------------------------------------------- evaluation

def _fv(data, name):
    return (data["fields"].get(name) or {}).get("value")


def evaluate(c, inv: dict, s: dict) -> dict:
    """Recompute checks and status for one invoice (dict from db.row_to_invoice)."""
    data = inv["data"]
    threshold = float(s["review_threshold"])
    fields, items = data["fields"], data["line_items"]

    review = [{"ref": f"field:{k}", "label": k.replace("_", " "), "confidence": v["confidence"], "note": v["note"]}
              for k, v in fields.items()
              if v.get("source") != "user" and (v["confidence"] < threshold
                                                 or (k in ("vendor", "invoice_number", "invoice_date", "total")
                                                     and v["value"] is None))]
    review += [{"ref": f"line:{i}", "label": f"line {i + 1}", "confidence": it["confidence"], "note": it["note"]}
               for i, it in enumerate(items) if it.get("source") != "user" and it["confidence"] < threshold]
    if not items and not data.get("lines_confirmed"):
        review.append({"ref": "lines", "label": "line items", "confidence": 0.0,
                       "note": "No line item table could be read. Check the document: add the lines, or confirm "
                               "the invoice really has none."})

    math = run_math_checks(fields, items)
    others = [dict(id=r["id"], file_hash=r["file_hash"], vendor=r["vendor"], invoice_number=r["invoice_number"],
                   invoice_date=r["invoice_date"], total=r["total"], status=r["status"],
                   label=f"#{r['id']} {r['invoice_number'] or ''}".strip())
              for r in c.execute("SELECT * FROM invoices WHERE id < ? AND status != 'rejected'", (inv["id"],))]
    dups = find_duplicates({"id": inv["id"], "file_hash": inv["file_hash"], "vendor": _fv(data, "vendor"),
                            "invoice_number": _fv(data, "invoice_number"),
                            "invoice_date": _fv(data, "invoice_date"), "total": _fv(data, "total")}, others)
    po_number = _fv(data, "po_number")
    po = load_po(c, po_number) if po_number else None
    earlier = []
    if po:
        for r in c.execute("SELECT id, invoice_number, data_json FROM invoices WHERE id < ? AND status != 'rejected' "
                           "AND upper(po_number) = upper(?)", (inv["id"], po_number)):
            earlier.append({"label": f"#{r['id']} {r['invoice_number'] or ''}".strip(),
                            "items": json.loads(r["data_json"]).get("line_items", [])})
    match = three_way_match(po_number, _fv(data, "vendor"), items, po, load_receipts(c, po_number) if po else [],
                            Decimal(s["price_tolerance_pct"]), earlier_invoices=earlier)
    known = {v["name"] for v in vendor_master(c)}
    vendor = _fv(data, "vendor")
    risks = []
    if vendor and vendor not in known:
        risks.append("New vendor: not in the vendor list. Verify bank details before the first payment.")
    total = parse_money(_fv(data, "total"))
    approvers = required_approvers(total, s)

    exceptions = [m["detail"] for m in math if m["status"] == "fail"]
    exceptions += [f"Possible duplicate of {d['label']}: " + " ".join(d["reasons"]) for d in dups]
    if match["status"] in ("mismatch", "po_not_found", "not_received"):
        exceptions.append("Three-way match: " + match["summary"])

    checks = {"review": review, "math": math, "duplicates": dups, "match": match, "risks": risks,
              "exceptions": exceptions, "approvers": approvers, "rule": rule_text(total, s)}

    status = inv["status"]
    approvals = inv.get("approvals") or []
    if status not in FINAL:
        if review:
            status = "needs_review"
        elif exceptions and not inv.get("override"):
            status = "exception"
        elif not approvers and match["status"] == "matched" and not risks and not inv.get("override"):
            status = "approved"
            approvals = [{"by": "System", "role": "Auto-approval", "ts": db.now(),
                          "note": f"Under {fmt(Decimal(s['auto_approve_limit']))}, PO and goods receipt matched, "
                                  "every check passed."}]
            db.audit(c, "auto_approved", approvals[0]["note"], inv["id"], actor="System")
        else:
            if not approvers:  # small invoice that cannot be auto-approved
                approvers = [s["approver_1"]]
                checks["approvers"] = approvers
                checks["rule"] += " Not auto-approved (no PO match or a risk flag), so a manager approves."
            done = {a["role"] for a in approvals}
            status = "approved" if all(a in done for a in approvers) else "awaiting_approval"
    c.execute("""UPDATE invoices SET status=?, vendor=?, invoice_number=?, invoice_date=?, due_date=?, po_number=?,
                 total=?, currency=?, data_json=?, checks_json=?, approvals_json=?, updated_at=? WHERE id=?""",
              (status, vendor, _fv(data, "invoice_number"), _fv(data, "invoice_date"), _fv(data, "due_date"),
               po_number, _fv(data, "total"), _fv(data, "currency"), json.dumps(data), json.dumps(checks),
               json.dumps(approvals), db.now(), inv["id"]))
    return get(c, inv["id"])


def reevaluate_all(c, s=None):
    s = s or {r["key"]: r["value"] for r in c.execute("SELECT * FROM settings")}
    for r in c.execute("SELECT * FROM invoices WHERE status NOT IN ('approved','rejected','posted') ORDER BY id"
                       ).fetchall():
        evaluate(c, db.row_to_invoice(r), s)


def get(c, inv_id: int) -> dict:
    r = c.execute("SELECT * FROM invoices WHERE id=?", (inv_id,)).fetchone()
    if not r:
        raise UserError("Invoice not found.")
    return db.row_to_invoice(r)


# --------------------------------------------------------------------------- processing

def process_file(path: Path, original_name: str, actor="Demo user") -> dict:
    """Extract, store, evaluate. Returns the invoice."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    key = uuid.uuid4().hex[:12]
    stored = UPLOAD_DIR / f"{key}{path.suffix.lower()}"
    if path.resolve() != stored.resolve():
        shutil.copyfile(path, stored)
    with db.conn() as c:
        s = {r["key"]: r["value"] for r in c.execute("SELECT * FROM settings")}
        try:
            pages = load_document(stored, PAGES_DIR, key)
            data = extract_fields(pages, vendor_master(c))
            error = None
        except OCRUnavailable as e:
            data, error = {"fields": {}, "line_items": [], "pages": []}, str(e)
        if error:
            stored.unlink(missing_ok=True)
            raise UserError(error)
        cur = c.execute("""INSERT INTO invoices(file_name, file_path, file_hash, file_type, status, data_json,
                           checks_json, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                        (original_name, stored.name, digest, path.suffix.lower().lstrip("."), "new",
                         json.dumps(data), "{}", db.now(), db.now()))
        inv_id = cur.lastrowid
        src = data["pages"][0]["source"] if data["pages"] else "?"
        db.audit(c, "uploaded", f"{original_name} processed ({'text layer' if src == 'text-layer' else 'OCR'}, "
                                f"{len(data['line_items'])} line items).", inv_id, actor)
        return evaluate(c, get(c, inv_id), s)


# --------------------------------------------------------------------------- edits

def _clean_value(name: str, value: str | None) -> str | None:
    if value is None or str(value).strip() == "":
        return None
    v = str(value).strip()
    if name in ("invoice_date", "due_date"):
        r = parse_date(v)
        if not r:
            raise UserError("Use a date like 2026-12-03 or Dec 3, 2026.")
        return r[0]
    if name in ("subtotal", "tax", "shipping", "discount", "total", "unit_price", "amount"):
        m = parse_money(v)
        if m is None:
            raise UserError("Not a valid amount.")
        return plain(m)
    if name in ("tax_rate", "qty"):
        m = parse_qty(v.rstrip("%"))
        if m is None:
            raise UserError("Not a valid number.")
        return str(m)
    if name == "currency":
        if not re.fullmatch(r"[A-Za-z]{3}", v):
            raise UserError("Use a 3-letter currency code like USD.")
        return v.upper()
    return v[:120]


def _locked(inv):
    if inv["status"] in FINAL:
        raise UserError(f"This invoice is {inv['status']} and can no longer be edited.")


def edit_field(inv_id: int, name: str, value, actor="Demo user") -> dict:
    if name not in EDITABLE_FIELDS:
        raise UserError("Unknown field.")
    with db.conn() as c:
        inv = get(c, inv_id)
        _locked(inv)
        f = inv["data"]["fields"].setdefault(name, {"value": None, "confidence": 0, "page": None, "bbox": None})
        new = _clean_value(name, value)
        old = f.get("value")
        verb = "confirmed" if new == old else "corrected"
        f.update(value=new, confidence=1.0, source="user",
                 note=("Confirmed by reviewer." if new == old else f"Corrected by reviewer (was: {old or 'empty'})."))
        db.audit(c, f"field_{verb}", f"{name}: {old or 'empty'} -> {new or 'empty'}", inv_id, actor)
        evaluate(c, inv, db.settings_from(c))
        reevaluate_all(c)
        return get(c, inv_id)


def edit_line(inv_id: int, idx: int, changes: dict, actor="Demo user") -> dict:
    with db.conn() as c:
        inv = get(c, inv_id)
        _locked(inv)
        items = inv["data"]["line_items"]
        if not 0 <= idx < len(items):
            raise UserError("Unknown line.")
        it = items[idx]
        diffs = []
        for k in ("description", "qty", "unit_price", "amount", "sku"):
            if k in changes:
                new = _clean_value(k, changes[k]) if k not in ("description", "sku") else str(changes[k])[:200]
                if new != it.get(k):
                    diffs.append(f"{k}: {it.get(k)} -> {new}")
                it[k] = new
        it.update(confidence=1.0, source="user", note="Confirmed by reviewer." if not diffs else "Corrected by reviewer.")
        db.audit(c, "line_corrected" if diffs else "line_confirmed",
                 f"Line {idx + 1}: " + ("; ".join(diffs) if diffs else "confirmed as read"), inv_id, actor)
        evaluate(c, inv, db.settings_from(c))
        return get(c, inv_id)


def confirm_all(inv_id: int, actor="Demo user") -> dict:
    with db.conn() as c:
        inv = get(c, inv_id)
        _locked(inv)
        n = 0
        for f in inv["data"]["fields"].values():
            if f.get("source") != "user" and f.get("value") is not None:
                f.update(confidence=1.0, source="user", note="Confirmed by reviewer.")
                n += 1
        for it in inv["data"]["line_items"]:
            if it.get("source") != "user":
                it.update(confidence=1.0, source="user", note="Confirmed by reviewer.")
                n += 1
        if not inv["data"]["line_items"]:
            inv["data"]["lines_confirmed"] = True
        db.audit(c, "confirmed_all", f"Reviewer confirmed {n} values as read from the document.", inv_id, actor)
        evaluate(c, inv, db.settings_from(c))
        return get(c, inv_id)


def override(inv_id: int, reason: str, actor="Demo user") -> dict:
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise UserError("Write a short reason (at least 5 characters).")
    with db.conn() as c:
        inv = get(c, inv_id)
        _locked(inv)
        if inv["status"] != "exception":
            raise UserError("Only invoices with exceptions can be overridden.")
        ov = {"reason": reason[:500], "by": actor, "ts": db.now()}
        c.execute("UPDATE invoices SET override_json=? WHERE id=?", (json.dumps(ov), inv_id))
        db.audit(c, "exception_override", reason[:500], inv_id, actor)
        inv["override"] = ov
        return evaluate(c, inv, db.settings_from(c))


def approve(inv_id: int, role: str, note: str = "", actor="Demo user") -> dict:
    with db.conn() as c:
        inv = get(c, inv_id)
        if inv["status"] != "awaiting_approval":
            raise UserError("This invoice is not waiting for approval.")
        needed = inv["checks"].get("approvers", [])
        done = {a["role"] for a in inv["approvals"]}
        pending = [a for a in needed if a not in done]
        if not pending or role != pending[0]:
            raise UserError(f"Next approval must come from: {pending[0] if pending else 'nobody'}.")
        inv["approvals"].append({"by": actor, "role": role, "ts": db.now(), "note": (note or "")[:300]})
        c.execute("UPDATE invoices SET approvals_json=? WHERE id=?", (json.dumps(inv["approvals"]), inv_id))
        db.audit(c, "approved", f"Approved as {role}" + (f": {note}" if note else ""), inv_id, actor)
        return evaluate(c, inv, db.settings_from(c))


def reject(inv_id: int, reason: str, actor="Demo user") -> dict:
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise UserError("Please give a reason for rejecting.")
    with db.conn() as c:
        inv = get(c, inv_id)
        if inv["status"] in ("posted", "rejected"):
            raise UserError(f"This invoice is already {inv['status']}.")
        c.execute("UPDATE invoices SET status='rejected', rejected_reason=?, updated_at=? WHERE id=?",
                  (reason[:500], db.now(), inv_id))
        db.audit(c, "rejected", reason[:500], inv_id, actor)
        reevaluate_all(c)
        return get(c, inv_id)


def payload(inv_id: int, target: str) -> dict:
    with db.conn() as c:
        inv = get(c, inv_id)
        cats = categories(c)
    if target == "quickbooks":
        return quickbooks_payload(inv, cats)
    if target == "xero":
        return xero_payload(inv, cats)
    raise UserError("Unknown target.")


def post(inv_id: int, target: str, actor="Demo user") -> dict:
    p = payload(inv_id, target)
    with db.conn() as c:
        inv = get(c, inv_id)
        if inv["status"] != "approved":
            raise UserError("Only approved invoices can be posted.")
        c.execute("INSERT INTO sync_log(ts, invoice_id, target, payload_json, result) VALUES (?,?,?,?,?)",
                  (db.now(), inv_id, target, json.dumps(p), "SIMULATED: payload built and validated, not sent"))
        c.execute("UPDATE invoices SET status='posted', posted_to=?, updated_at=? WHERE id=?",
                  (target, db.now(), inv_id))
        db.audit(c, "posted_simulated", f"Bill payload built for {target.title()} (simulation, nothing sent).",
                 inv_id, actor)
        return get(c, inv_id)


# --------------------------------------------------------------------------- dashboard data

def summary() -> dict:
    with db.conn() as c:
        rows = [db.row_to_invoice(r) for r in c.execute("SELECT * FROM invoices ORDER BY id")]
    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    open_rows = [r for r in rows if r["status"] not in ("rejected",)]
    payable = sum((parse_money(r["total"]) or Decimal(0) for r in rows
                   if r["status"] in ("awaiting_approval", "approved", "posted")), Decimal(0))
    dup_caught = sum(1 for r in rows if r["checks"].get("duplicates"))
    errors = sum(1 for r in rows if any(m["status"] == "fail" for m in r["checks"].get("math", [])))
    at_risk = sum((parse_money(r["total"]) or Decimal(0) for r in rows
                   if r["checks"].get("duplicates") or r["status"] == "exception"), Decimal(0))
    spend: dict[str, Decimal] = {}
    for r in open_rows:
        if r["vendor"] and r["status"] in ("awaiting_approval", "approved", "posted"):
            spend[r["vendor"]] = spend.get(r["vendor"], Decimal(0)) + (parse_money(r["total"]) or Decimal(0))
    today = date.today()
    upcoming = []
    for r in rows:
        if r["status"] in ("approved", "posted", "awaiting_approval") and r["due_date"]:
            days = (date.fromisoformat(r["due_date"]) - today).days
            upcoming.append({"id": r["id"], "vendor": r["vendor"], "invoice_number": r["invoice_number"],
                             "due_date": r["due_date"], "days": days, "total": r["total"], "status": r["status"]})
    upcoming.sort(key=lambda x: x["due_date"])
    return {"counts": counts, "total": len(rows), "payable": plain(payable), "duplicates": dup_caught,
            "math_errors": errors, "at_risk": plain(at_risk),
            "spend": sorted(([k, plain(v)] for k, v in spend.items()), key=lambda x: -float(x[1])),
            "upcoming": upcoming[:8]}


def list_invoices() -> list[dict]:
    with db.conn() as c:
        rows = [db.row_to_invoice(r) for r in c.execute("SELECT * FROM invoices ORDER BY id DESC")]
    out = []
    for r in rows:
        confs = [f["confidence"] for f in r["data"].get("fields", {}).values() if f.get("value") is not None]
        out.append({"id": r["id"], "file_name": r["file_name"], "status": r["status"], "vendor": r["vendor"],
                    "invoice_number": r["invoice_number"], "invoice_date": r["invoice_date"],
                    "due_date": r["due_date"], "total": r["total"], "currency": r["currency"],
                    "po_number": r["po_number"], "min_conf": min(confs) if confs else 0,
                    "review": len(r["checks"].get("review", [])),
                    "exceptions": len(r["checks"].get("exceptions", [])),
                    "duplicate": bool(r["checks"].get("duplicates")),
                    "match": (r["checks"].get("match") or {}).get("status"),
                    "source": (r["data"].get("pages") or [{}])[0].get("source"),
                    "created_at": r["created_at"]})
    return out


# --------------------------------------------------------------------------- demo data

def load_master(c):
    m = json.loads((SAMPLES_DIR / "master_data.json").read_text(encoding="utf-8"))
    for v in m["vendors"]:
        c.execute("INSERT OR REPLACE INTO vendors(name, email, category, account_code) VALUES (?,?,?,?)",
                  (v["name"], v["email"], v.get("category"), v.get("account_code")))
    for p in m["purchase_orders"]:
        c.execute("INSERT OR REPLACE INTO purchase_orders VALUES (?,?,?,?)",
                  (p["po_number"], p["vendor"], p["date"], json.dumps(p["lines"])))
    for r in m["receipts"]:
        c.execute("INSERT OR REPLACE INTO receipts VALUES (?,?,?,?)",
                  (r["receipt_number"], r["po_number"], r["date"], json.dumps(r["lines"])))


def reset_demo(seed=True) -> dict:
    db.init()
    with db.conn() as c:
        for t in ("invoices", "vendors", "purchase_orders", "receipts", "audit_log", "sync_log"):
            c.execute(f"DELETE FROM {t}")
        c.execute("DELETE FROM sqlite_sequence")
        c.execute("DELETE FROM settings")
    for d in (UPLOAD_DIR, PAGES_DIR):
        shutil.rmtree(d, ignore_errors=True)
    db.init()
    with db.conn() as c:
        load_master(c)
        db.audit(c, "demo_reset", "Demo data cleared and master data (vendors, POs, receipts) loaded.", actor="System")
    skipped = []
    if seed:
        files = sorted(p for p in SAMPLES_DIR.iterdir() if p.suffix.lower() in (".pdf", ".png", ".jpg"))
        for p in files:
            try:
                process_file(p, p.name, actor="Demo seed")
            except UserError as e:
                skipped.append(f"{p.name}: {e}")
        _seed_actions()
    return {"ok": True, "skipped": skipped}


def _seed_actions():
    """Move a few invoices along the workflow so every screen has something to show."""
    with db.conn() as c:
        ids = {r["invoice_number"]: r["id"] for r in c.execute("SELECT id, invoice_number, status FROM invoices")}
        first = c.execute("SELECT id FROM invoices WHERE invoice_number='NOS-1001' AND status='approved' ORDER BY id"
                          ).fetchone()
    if "KP-2207" in ids:
        try:
            approve(ids["KP-2207"], "Manager", "Matches PO-5002, goods received.", actor="Demo seed (A. Manager)")
        except UserError:
            pass
    if first:
        try:
            post(first["id"], "quickbooks", actor="Demo seed")
        except UserError:
            pass


def ensure_seeded():
    db.init()
    with db.conn() as c:
        n = c.execute("SELECT count(*) FROM vendors").fetchone()[0]
    if n == 0:
        reset_demo(seed=True)
