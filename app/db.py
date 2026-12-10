"""SQLite storage (one file, no server)."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  file_name TEXT, file_path TEXT, file_hash TEXT, file_type TEXT,
  status TEXT, vendor TEXT, invoice_number TEXT, invoice_date TEXT, due_date TEXT,
  po_number TEXT, total TEXT, currency TEXT,
  data_json TEXT, checks_json TEXT, approvals_json TEXT DEFAULT '[]',
  override_json TEXT, rejected_reason TEXT, posted_to TEXT,
  created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS vendors (id INTEGER PRIMARY KEY, name TEXT UNIQUE, email TEXT, category TEXT,
  account_code TEXT);
CREATE TABLE IF NOT EXISTS purchase_orders (po_number TEXT PRIMARY KEY, vendor TEXT, date TEXT, lines_json TEXT);
CREATE TABLE IF NOT EXISTS receipts (receipt_number TEXT PRIMARY KEY, po_number TEXT, date TEXT, lines_json TEXT);
CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT,
  invoice_id INTEGER, action TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS sync_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, invoice_id INTEGER,
  target TEXT, payload_json TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
"""

DEFAULT_SETTINGS = {
    "review_threshold": "0.80",
    "price_tolerance_pct": "2",
    "auto_approve_limit": "1000",
    "two_level_limit": "10000",
    "approver_1": "Manager",
    "approver_2": "Finance Director",
}


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with conn() as c:
        c.executescript(SCHEMA)
        for k, v in DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, v))


def settings() -> dict:
    with conn() as c:
        return {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM settings")}


def settings_from(c) -> dict:
    return {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM settings")}


def audit(c, action: str, detail: str, invoice_id: int | None = None, actor: str = "Demo user"):
    c.execute("INSERT INTO audit_log(ts, actor, invoice_id, action, detail) VALUES (?,?,?,?,?)",
              (now(), actor, invoice_id, action, detail))


def row_to_invoice(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["data"] = json.loads(d.pop("data_json") or "{}")
    d["checks"] = json.loads(d.pop("checks_json") or "{}")
    d["approvals"] = json.loads(d.pop("approvals_json") or "[]")
    d["override"] = json.loads(d.pop("override_json") or "null")
    return d
