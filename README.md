# InvoiceFlow AI: invoice processing you can check

Upload invoices (PDF, PNG, JPG). InvoiceFlow reads every field and line item and shows a **confidence score
for each value**. Click any value to see **where it was read on the document**. Anything uncertain goes to a
person: nothing is guessed. Before anyone approves, it checks the math and tax, looks for duplicates
(with plain-English reasons) and runs a **three-way match** (purchase order, goods receipt, invoice).
Approval rules depend on the amount. Approved bills export to QuickBooks or Xero import files.

> Portfolio demo by Khan Automation. All companies, invoices, POs and amounts are fictional.

**Live demo:** https://invoiceflow-ai-vtt6.onrender.com (free hosting: the first visit after a quiet period can take
about a minute to wake up). Please upload only sample or fictional invoices.

![Review screen: every value shows where it was read and how sure the system is](assets/02_review_fields.png)

| Three-way match | Near-duplicate caught | Two-level approval |
|---|---|---|
| ![Three-way match](assets/04_three_way_match.png) | ![Duplicate](assets/03_duplicate.png) | ![Approval](assets/05_approval.png) |

Demo video (79 s): `demo_recording/demo_invoiceflow.mp4` in the portfolio folder.

## What it does (all of this really runs and is tested)

| Area | What happens |
|---|---|
| Reading | PDF text layer read directly (exact). Scans, photos and image-only PDFs: auto-straightened (deskew) and read with Tesseract OCR. |
| Fields | Vendor, invoice no., dates, PO no., currency, subtotal, tax rate, tax, shipping, total, line items (SKU, description, qty, unit price, amount). |
| Confidence | Every value has a score and a source box on the page. Below the threshold (default 80%) the value must be confirmed by a person. |
| Honest gaps | A missing field stays empty with a note. Ambiguous dates like `12/03/2026` are flagged with both readings. OCR words it is unsure about are named. |
| Validation | qty Ã— price = amount on every line, lines = subtotal, tax = rate Ã— subtotal, subtotal + tax + shipping âˆ’ discount = total, due date after invoice date. All money math in `Decimal`. |
| Duplicates | Same file, same vendor + number, number equal after removing dashes and leading zeros (`SC-0042` = `SC42`), same vendor + amount within 14 days. Each match says why. |
| Three-way match | Lines matched to the PO by SKU or description, price tolerance (default 2%), billed qty vs received qty and PO qty, vendor vs PO vendor, PO not found, goods not received. |
| Approvals | â‰¤ $1,000 auto-approved only if PO matched and every check passed; up to $10,000 Manager; above that Manager then Finance Director. New vendors never auto-approve. Exceptions can be overridden only with a written reason. |
| Export | QuickBooks Online bill import CSV, Xero bill import CSV, Excel report (invoices + line items). |
| Accounting sync | **SIMULATION.** The QuickBooks Bill / Xero ACCPAY API payload is built, shown and logged. Nothing is sent. |
| Audit log | Every upload, correction (old â†’ new value), approval, override, export and simulated post, with who and when. |
| Dashboard | Pipeline by status, spend by vendor, upcoming payments by due date, dark / light theme, works on mobile. |

## What is simulated or limited (please read)

- **QuickBooks and Xero are not connected.** Payloads follow their public API shapes, but posting needs the
  client's own OAuth app and is a separate step. CSV columns follow the bill import templates; check them
  against the client's QuickBooks / Xero region before the first import.
- **Extraction is layout-aware rules plus OCR, not a large language model.** It handles common invoice
  layouts (label next to or under the value, standard line-item tables). Very unusual layouts need extra
  rules, or an LLM extractor (for example Claude) plugged in behind the same confidence and review screen.
- OCR quality depends on the scan. Handwriting is not supported.
- The demo is single-user (the "Acting as" menu switches roles). Real logins, roles and email notifications
  are not built.
- Demo master data (vendors, POs, goods receipts) comes from `samples/master_data.json`. In a real project
  it comes from the client's ERP or accounting system.
- One currency per invoice; no currency conversion.

## Run it

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # Windows (Linux/macOS: .venv/bin/pip)
python scripts/make_samples.py                     # (re)creates the 14 fictional sample invoices
uvicorn app.main:app --port 8011                   # open http://localhost:8011
```

On first start the demo processes all samples in `samples/`. **Reset demo** (top right) clears everything and
processes them again. Scans need Tesseract (`apt install tesseract-ocr`, or use Docker).

```bash
docker build -t invoiceflow-ai .
docker run -p 7860:7860 invoiceflow-ai             # open http://localhost:7860
```

The Docker image is ready for Hugging Face Spaces (Docker SDK, port 7860).

## Tests

```bash
python -m pytest -q          # 36 tests: money parsing and rounding, every check, duplicates,
                             # three-way match, approval levels, full API flow, OCR (inside Docker)
```

## The demo invoices

| File | What it shows |
|---|---|
| 01 Northfield NOS-1001 | Clean, matched, under $1,000: auto-approved, then posted to QuickBooks (simulation) |
| 02 Kestrel KP-2207 | Clean, approved by Manager |
| 03 Ironleaf IIP-88120 | Three-way mismatch: price +6.25% over PO, billed 200 but 180 received |
| 04 Brightwave BW-3301 | Line math error: 3 Ã— 450.00 printed as 1,530.00 |
| 05 Northfield NOS-1001 (resent) | Exact duplicate of 01 |
| 06 / 07 Silverbirch SC-0042 / SC42 | Near duplicate: same number once punctuation is removed, same amount, 3 days apart |
| 08 Cedar & Sage CS-771 | Tax overcharge: 8% of 1,200.00 is 96.00, invoice says 106.00 |
| 09 Granitefield GFE-5510 | $18,950: needs Manager and Finance Director |
| 10 Lakemoor LPS-118 | Ambiguous dates + new vendor: needs a person |
| 11 Orchard Lane OLB-2290 | Scanned PNG, read with OCR, matched to PO |
| 12 Kestrel KP-2215 | Heavily degraded, tilted JPG scan: straightened and read; the unclear item code is sent to a person |
| 13 Northfield NOS-1017 | Auto-approved |
| 14 Ironleaf IIP-88145 | PO number that does not exist |

## Project layout

```
app/extract.py      PDF text layer / OCR -> positioned words, page images, deskew
app/parse.py        fields + line items with confidence and source boxes
app/validate.py     math, tax, totals, dates
app/duplicates.py   duplicate and near-duplicate detection with reasons
app/matching.py     three-way match with tolerances
app/approval.py     approval levels by amount
app/exports.py      QuickBooks / Xero CSV, Excel, simulated API payloads
app/service.py      workflow: status, edits, approvals, posting, demo seed
app/main.py         FastAPI routes
app/static/         dashboard (vanilla HTML/CSS/JS)
scripts/make_samples.py   generates the fictional invoices, POs and receipts
tests/              pytest
```
