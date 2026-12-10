"""Exports (CSV for QuickBooks / Xero bill import, Excel) and SIMULATED API payloads.

Nothing in this file talks to QuickBooks or Xero. The payloads are built in the shape of
their public APIs so a real connection can be added later with OAuth credentials.
"""
from __future__ import annotations

import csv
import io
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from .money import parse_money, plain

DEFAULT_CATEGORY = ("Uncategorized Expense", "429")


def _f(inv, name):
    return ((inv["data"].get("fields") or {}).get(name) or {}).get("value")


def _us(iso: str | None) -> str:
    return date.fromisoformat(iso).strftime("%m/%d/%Y") if iso else ""


def _extra_lines(inv):
    """Tax and shipping as their own expense lines (amount only)."""
    out = []
    for name, label in (("tax", "Sales tax"), ("shipping", "Shipping / freight")):
        v = parse_money(_f(inv, name))
        if v:
            out.append((label, v))
    return out


def quickbooks_csv(invoices: list[dict], categories: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Bill No.", "Supplier", "Bill Date", "Due Date", "Terms", "Memo", "Account",
                "Line Description", "Line Amount", "Line Tax Code", "Line Tax Amount"])
    for inv in invoices:
        cat = categories.get(inv["vendor"], DEFAULT_CATEGORY)[0]
        head = [inv["invoice_number"], inv["vendor"], _us(inv["invoice_date"]), _us(inv["due_date"]), "",
                f"InvoiceFlow #{inv['id']}" + (f" PO {inv['po_number']}" if inv["po_number"] else "")]
        for it in inv["data"].get("line_items", []):
            w.writerow(head + [cat, it.get("description", ""), it.get("amount") or "", "", ""])
        for label, amount in _extra_lines(inv):
            w.writerow(head + [cat, label, plain(amount), "", ""])
    return buf.getvalue()


def xero_csv(invoices: list[dict], categories: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["*ContactName", "EmailAddress", "*InvoiceNumber", "Reference", "*InvoiceDate", "*DueDate",
                "*Description", "*Quantity", "*UnitAmount", "*AccountCode", "*TaxType", "TaxAmount", "Currency"])
    for inv in invoices:
        code = categories.get(inv["vendor"], DEFAULT_CATEGORY)[1]
        tax = parse_money(_f(inv, "tax"))
        items = inv["data"].get("line_items", [])
        sub = sum((parse_money(i.get("amount")) or 0 for i in items))
        head = [inv["vendor"], "", inv["invoice_number"], inv["po_number"] or "", _us(inv["invoice_date"]),
                _us(inv["due_date"])]
        for it in items:
            amount = parse_money(it.get("amount")) or 0
            share = plain(tax * amount / sub) if tax and sub else ""
            w.writerow(head + [it.get("description", ""), it.get("qty") or "1", it.get("unit_price") or "", code,
                               "Tax on Purchases" if tax else "Tax Exempt", share, inv["currency"] or "USD"])
        ship = parse_money(_f(inv, "shipping"))
        if ship:
            w.writerow(head + ["Shipping / freight", "1", plain(ship), code, "Tax Exempt", "", inv["currency"] or "USD"])
    return buf.getvalue()


def excel(invoices: list[dict]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Invoices"
    head = ["ID", "Status", "Vendor", "Invoice No.", "Invoice Date", "Due Date", "PO", "Subtotal", "Tax", "Total",
            "Currency", "Three-way match", "Issues"]
    ws.append(head)
    li = wb.create_sheet("Line items")
    li.append(["Invoice ID", "Invoice No.", "SKU", "Description", "Qty", "Unit Price", "Amount", "Confidence"])
    for inv in invoices:
        checks = inv["checks"]
        issues = [c["detail"] for c in checks.get("math", []) if c["status"] == "fail"]
        issues += ["Possible duplicate of " + d["label"] for d in checks.get("duplicates", [])]
        row = [inv["id"], inv["status"], inv["vendor"], inv["invoice_number"], inv["invoice_date"], inv["due_date"],
               inv["po_number"], parse_money(_f(inv, "subtotal")), parse_money(_f(inv, "tax")),
               parse_money(inv["total"]), inv["currency"], (checks.get("match") or {}).get("status", ""),
               " | ".join(issues)]
        ws.append([float(v) if hasattr(v, "as_tuple") else v for v in row])
        for it in inv["data"].get("line_items", []):
            li.append([inv["id"], inv["invoice_number"], it.get("sku"), it.get("description"),
                       float(it["qty"]) if it.get("qty") else None,
                       float(it["unit_price"]) if it.get("unit_price") else None,
                       float(it["amount"]) if it.get("amount") else None, it.get("confidence")])
    for sheet in (ws, li):
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F3A5F")
        for col in sheet.columns:
            width = max(len(str(c.value or "")) for c in col)
            sheet.column_dimensions[col[0].column_letter].width = min(60, max(10, width + 2))
        sheet.freeze_panes = "A2"
    for row in ws.iter_rows(min_row=2, min_col=8, max_col=10):
        for c in row:
            c.number_format = "#,##0.00"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def quickbooks_payload(inv: dict, categories: dict) -> dict:
    cat = categories.get(inv["vendor"], DEFAULT_CATEGORY)[0]
    lines = [{"DetailType": "AccountBasedExpenseLineDetail", "Amount": float(it["amount"] or 0),
              "Description": it.get("description"),
              "AccountBasedExpenseLineDetail": {"AccountRef": {"name": cat}}}
             for it in inv["data"].get("line_items", [])]
    lines += [{"DetailType": "AccountBasedExpenseLineDetail", "Amount": float(a), "Description": label,
               "AccountBasedExpenseLineDetail": {"AccountRef": {"name": cat}}} for label, a in _extra_lines(inv)]
    return {
        "mode": "SIMULATION - nothing was sent to QuickBooks",
        "would_call": "POST https://quickbooks.api.intuit.com/v3/company/{realmId}/bill",
        "body": {"VendorRef": {"name": inv["vendor"]}, "DocNumber": inv["invoice_number"],
                 "TxnDate": inv["invoice_date"], "DueDate": inv["due_date"],
                 "CurrencyRef": {"value": inv["currency"] or "USD"},
                 "PrivateNote": f"InvoiceFlow #{inv['id']}" + (f", PO {inv['po_number']}" if inv["po_number"] else ""),
                 "Line": lines, "TotalAmt": float(parse_money(inv["total"]) or 0)},
    }


def xero_payload(inv: dict, categories: dict) -> dict:
    code = categories.get(inv["vendor"], DEFAULT_CATEGORY)[1]
    tax = parse_money(_f(inv, "tax"))
    items = [{"Description": it.get("description"), "Quantity": float(it["qty"] or 1),
              "UnitAmount": float(it["unit_price"] or 0), "AccountCode": code,
              "TaxType": "INPUT" if tax else "NONE"} for it in inv["data"].get("line_items", [])]
    ship = parse_money(_f(inv, "shipping"))
    if ship:
        items.append({"Description": "Shipping / freight", "Quantity": 1.0, "UnitAmount": float(ship),
                      "AccountCode": code, "TaxType": "NONE"})
    return {
        "mode": "SIMULATION - nothing was sent to Xero",
        "would_call": "POST https://api.xero.com/api.xro/2.0/Invoices",
        "body": {"Invoices": [{"Type": "ACCPAY", "Contact": {"Name": inv["vendor"]},
                               "InvoiceNumber": inv["invoice_number"], "Reference": inv["po_number"] or "",
                               "Date": inv["invoice_date"], "DueDate": inv["due_date"],
                               "CurrencyCode": inv["currency"] or "USD", "LineAmountTypes": "Exclusive",
                               "Status": "AUTHORISED", "LineItems": items}]},
    }
