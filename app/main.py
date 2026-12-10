"""InvoiceFlow AI - FastAPI app."""
from __future__ import annotations

import json
import re
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import db, service
from .config import DEMO_MODE, MAX_DEMO_INVOICES, MAX_UPLOAD_MB, PAGES_DIR, UPLOAD_DIR
from .exports import excel, quickbooks_csv, xero_csv
from .extract import ocr_available

STATIC = Path(__file__).parent / "static"
ALLOWED = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}

@asynccontextmanager
async def lifespan(_app):
    service.ensure_seeded()
    yield


app = FastAPI(title="InvoiceFlow AI", version="1.0", lifespan=lifespan)


@app.exception_handler(service.UserError)
def user_error(_, exc: service.UserError):
    return JSONResponse({"detail": str(exc)}, status_code=400)


def actor(role: str | None = None) -> str:
    return f"Demo user ({role})" if role else "Demo user"


@app.get("/api/health")
def health():
    return {"ok": True, "ocr": ocr_available(), "demo_mode": DEMO_MODE}


@app.get("/api/summary")
def summary():
    return service.summary()


@app.get("/api/invoices")
def invoices():
    return service.list_invoices()


@app.get("/api/invoices/{inv_id}")
def invoice(inv_id: int):
    with db.conn() as c:
        return service.get(c, inv_id)


@app.post("/api/invoices/upload")
async def upload(files: list[UploadFile] = File(...)):
    with db.conn() as c:
        count = c.execute("SELECT count(*) FROM invoices").fetchone()[0]
    if DEMO_MODE and count + len(files) > MAX_DEMO_INVOICES:
        raise service.UserError("The public demo is full. Press 'Reset demo' to start again.")
    results, errors = [], []
    for f in files[:10]:
        name = Path(f.filename or "upload").name
        ext = Path(name).suffix.lower()
        if ext not in ALLOWED:
            errors.append(f"{name}: only PDF, PNG and JPG files are accepted.")
            continue
        content = await f.read()
        if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
            errors.append(f"{name}: file is larger than {MAX_UPLOAD_MB} MB.")
            continue
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / ("upload" + ext)
            p.write_bytes(content)
            try:
                inv = service.process_file(p, name)
                results.append({"id": inv["id"], "status": inv["status"], "file_name": name})
            except service.UserError as e:
                errors.append(f"{name}: {e}")
            except Exception as e:  # unreadable/corrupt file
                errors.append(f"{name}: could not read this file ({type(e).__name__}).")
    return {"processed": results, "errors": errors}


@app.patch("/api/invoices/{inv_id}/fields")
def edit_field(inv_id: int, body: dict = Body(...)):
    return service.edit_field(inv_id, body.get("field", ""), body.get("value"), actor(body.get("role")))


@app.patch("/api/invoices/{inv_id}/lines/{idx}")
def edit_line(inv_id: int, idx: int, body: dict = Body(...)):
    return service.edit_line(inv_id, idx, body, actor(body.get("role")))


@app.post("/api/invoices/{inv_id}/confirm-all")
def confirm_all(inv_id: int, body: dict = Body(default={})):
    return service.confirm_all(inv_id, actor(body.get("role")))


@app.post("/api/invoices/{inv_id}/override")
def override(inv_id: int, body: dict = Body(...)):
    return service.override(inv_id, body.get("reason", ""), actor(body.get("role")))


@app.post("/api/invoices/{inv_id}/approve")
def approve(inv_id: int, body: dict = Body(...)):
    role = body.get("role", "")
    return service.approve(inv_id, role, body.get("note", ""), actor(role))


@app.post("/api/invoices/{inv_id}/reject")
def reject(inv_id: int, body: dict = Body(...)):
    return service.reject(inv_id, body.get("reason", ""), actor(body.get("role")))


@app.get("/api/invoices/{inv_id}/payload/{target}")
def payload(inv_id: int, target: str):
    return service.payload(inv_id, target)


@app.post("/api/invoices/{inv_id}/post/{target}")
def post(inv_id: int, target: str):
    return service.post(inv_id, target)


@app.get("/api/pages/{name}")
def page_image(name: str):
    if not re.fullmatch(r"[a-f0-9]{12}_p\d\.png", name):
        raise HTTPException(404)
    p = PAGES_DIR / name
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "max-age=3600"})


@app.get("/api/invoices/{inv_id}/file")
def original_file(inv_id: int):
    with db.conn() as c:
        inv = service.get(c, inv_id)
    p = UPLOAD_DIR / inv["file_path"]
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, filename=inv["file_name"])


@app.get("/api/audit")
def audit(invoice_id: int | None = None, limit: int = 200):
    with db.conn() as c:
        if invoice_id:
            rows = c.execute("SELECT * FROM audit_log WHERE invoice_id=? ORDER BY id DESC LIMIT ?", (invoice_id, limit))
        else:
            rows = c.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (min(limit, 1000),))
        return [dict(r) for r in rows]


@app.get("/api/sync-log")
def sync_log():
    with db.conn() as c:
        out = []
        for r in c.execute("""SELECT s.*, i.vendor, i.invoice_number FROM sync_log s
                              LEFT JOIN invoices i ON i.id = s.invoice_id ORDER BY s.id DESC"""):
            d = dict(r)
            d["payload"] = json.loads(d.pop("payload_json"))
            out.append(d)
        return out


@app.get("/api/settings")
def get_settings():
    return db.settings()


@app.put("/api/settings")
def put_settings(body: dict = Body(...)):
    from decimal import Decimal, InvalidOperation

    allowed = set(db.DEFAULT_SETTINGS)
    with db.conn() as c:
        changes = []
        for k, v in body.items():
            if k not in allowed:
                continue
            v = str(v).strip()[:60]
            if k not in ("approver_1", "approver_2"):
                try:
                    if Decimal(v) < 0:
                        raise InvalidOperation
                except InvalidOperation:
                    raise service.UserError(f"{k} must be a positive number.")
                if k == "review_threshold" and not (Decimal("0.5") <= Decimal(v) <= Decimal("0.99")):
                    raise service.UserError("Review threshold must be between 0.50 and 0.99.")
            old = c.execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone()["value"]
            if old != v:
                c.execute("UPDATE settings SET value=? WHERE key=?", (v, k))
                changes.append(f"{k}: {old} -> {v}")
        if changes:
            db.audit(c, "settings_changed", "; ".join(changes))
            service.reevaluate_all(c)
    return db.settings()


@app.get("/api/master")
def master():
    with db.conn() as c:
        return {"vendors": service.vendor_master(c),
                "purchase_orders": [dict(r) | {"lines": json.loads(r["lines_json"])}
                                    for r in c.execute("SELECT * FROM purchase_orders")],
                "receipts": [dict(r) | {"lines": json.loads(r["lines_json"])}
                             for r in c.execute("SELECT * FROM receipts")]}


@app.get("/api/export/{kind}")
def export(kind: str, scope: str = "approved"):
    statuses = ("approved", "posted") if scope == "approved" else \
        ("approved", "posted", "awaiting_approval", "needs_review", "exception")
    with db.conn() as c:
        q = f"SELECT * FROM invoices WHERE status IN ({','.join('?' * len(statuses))}) ORDER BY id"
        rows = [db.row_to_invoice(r) for r in c.execute(q, statuses)]
        cats = service.categories(c)
        db.audit(c, "exported", f"{kind} export of {len(rows)} invoice(s) ({scope}).")
    if kind == "quickbooks.csv":
        return Response(quickbooks_csv(rows, cats), media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=quickbooks_bills.csv"})
    if kind == "xero.csv":
        return Response(xero_csv(rows, cats), media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=xero_bills.csv"})
    if kind == "invoices.xlsx":
        return Response(excel(rows), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": "attachment; filename=invoices.xlsx"})
    raise HTTPException(404)


@app.post("/api/demo/reset")
def demo_reset():
    if not DEMO_MODE:
        raise service.UserError("Reset is only available in demo mode.")
    return service.reset_demo(seed=True)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
