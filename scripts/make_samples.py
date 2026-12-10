"""Generate the fictional demo invoices (PDF + scanned images) and master data.

Every company, person and number here is invented for the demo.
Run:  python scripts/make_samples.py
"""
from __future__ import annotations

import json
import random
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "samples"
CENT = Decimal("0.01")

BUYER = ["Maple & Main Retail Group (demo)", "Accounts Payable", "400 Demo Avenue, Suite 12",
         "Springfield, ST 00000"]

VENDORS = {
    "northfield": {"name": "Northfield Office Supply LLC", "addr": ["18 Quarry Road", "Riverton, ST 00011"],
                   "email": "billing@northfield.example.com", "color": "#1f4e79"},
    "kestrel": {"name": "Kestrel Packaging Co.", "addr": ["2200 Mill Street", "Easton, ST 00022"],
                "email": "ar@kestrel.example.com", "color": "#0f766e"},
    "ironleaf": {"name": "Ironleaf Industrial Parts", "addr": ["77 Foundry Lane", "Hollis, ST 00033"],
                 "email": "invoices@ironleaf.example.com", "color": "#7c2d12"},
    "brightwave": {"name": "Brightwave IT Services", "addr": ["9 Signal Park", "Westbrook, ST 00044"],
                   "email": "accounts@brightwave.example.com", "color": "#4338ca"},
    "silverbirch": {"name": "Silverbirch Cleaning Services", "addr": ["310 Elm Court", "Fairview, ST 00055"],
                    "email": "billing@silverbirch.example.com", "color": "#0369a1"},
    "cedarsage": {"name": "Cedar & Sage Catering", "addr": ["5 Market Row", "Linden, ST 00066"],
                  "email": "hello@cedarsage.example.com", "color": "#3f6212"},
    "granitefield": {"name": "Granitefield Electrical", "addr": ["1450 Volt Avenue", "Kingsport, ST 00077"],
                     "email": "ar@granitefield.example.com", "color": "#a16207"},
    "lakemoor": {"name": "Lakemoor Print Studio", "addr": ["62 Harbor Walk", "Bayside, ST 00088"],
                 "email": "studio@lakemoor.example.com", "color": "#9d174d"},
    "orchard": {"name": "Orchard Lane Bakery Supply", "addr": ["8 Orchard Lane", "Millbrook, ST 00099"],
                "email": "orders@orchardlane.example.com", "color": "#b45309"},
}


def money(v) -> str:
    return f"{Decimal(v).quantize(CENT, ROUND_HALF_UP):,.2f}"


def d(v) -> Decimal:
    return Decimal(str(v))


# Each invoice: lines are (sku, description, qty, unit_price, printed_amount or None)
INVOICES = [
    dict(file="01_northfield_NOS-1001.pdf", tpl="classic", vendor="northfield", number="NOS-1001",
         date="Nov 20, 2026", due="Dec 20, 2026", po="PO-5001",
         lines=[("CP-A4-5", "Copy paper A4, box of 5 reams", 10, "42.50", None),
                ("TN-BLK", "Toner cartridge, black", 4, "68.75", None),
                ("DO-06", "Desk organizer, mesh", 6, "12.50", None)],
         tax_rate="8"),
    dict(file="02_kestrel_KP-2207.pdf", tpl="modern", vendor="kestrel", number="KP-2207",
         date="Nov 18, 2026", due="Dec 18, 2026", po="PO-5002",
         lines=[("", "Corrugated boxes 18x12x10", 500, "1.85", None),
                ("", "Stretch film roll 18in", 40, "24.90", None),
                ("", "Packing tape, 6-pack", 120, "9.75", None),
                ("", "Void fill paper roll", 30, "31.20", None)],
         tax_rate="8.25"),
    dict(file="03_ironleaf_IIP-88120.pdf", tpl="classic", vendor="ironleaf", number="IIP-88120",
         date="Nov 24, 2026", due="Dec 24, 2026", po="PO-5003",
         lines=[("HB-M10", "Hex bolts M10, box of 100", 200, "12.75", None),
                ("LW-M10", "Lock washers M10, box of 100", 200, "3.40", None)],
         tax_rate="8"),
    dict(file="04_brightwave_BW-3301.pdf", tpl="minimal", vendor="brightwave", number="BW-3301",
         date="Nov 26, 2026", due="Dec 26, 2026", po=None,
         lines=[("", "Network setup, on-site hours", 12, "95.00", None),
                ("", "Firewall license, annual", 3, "450.00", "1530.00")],
         tax_rate=None),
    dict(file="05_northfield_NOS-1001_resent.pdf", tpl="classic", vendor="northfield", number="NOS-1001",
         date="Nov 20, 2026", due="Dec 20, 2026", po="PO-5001",
         lines=[("CP-A4-5", "Copy paper A4, box of 5 reams", 10, "42.50", None),
                ("TN-BLK", "Toner cartridge, black", 4, "68.75", None),
                ("DO-06", "Desk organizer, mesh", 6, "12.50", None)],
         tax_rate="8"),
    dict(file="06_silverbirch_SC-0042.pdf", tpl="modern", vendor="silverbirch", number="SC-0042",
         date="Nov 10, 2026", due="Dec 10, 2026", po=None,
         lines=[("", "Office cleaning, November", 1, "1150.00", None),
                ("", "Window cleaning, exterior", 1, "90.00", None)],
         tax_rate=None),
    dict(file="07_silverbirch_SC42.pdf", tpl="classic", vendor="silverbirch", number="SC42",
         date="Nov 13, 2026", due="Dec 13, 2026", po=None,
         lines=[("", "Office cleaning, November", 1, "1150.00", None),
                ("", "Window cleaning, exterior", 1, "90.00", None)],
         tax_rate=None),
    dict(file="08_cedarsage_CS-771.pdf", tpl="minimal", vendor="cedarsage", number="CS-771",
         date="Dec 1, 2026", due="Dec 31, 2026", po=None,
         lines=[("", "Staff lunch catering, per person", 40, "18.50", None),
                ("", "Coffee service", 2, "115.00", None),
                ("", "Delivery and setup", 1, "230.00", None)],
         tax_rate="8", printed_tax="106.00"),
    dict(file="09_granitefield_GFE-5510.pdf", tpl="classic", vendor="granitefield", number="GFE-5510",
         date="Nov 28, 2026", due="Dec 28, 2026", po="PO-5004",
         lines=[("PNL-200", "Panel upgrade 200A, labor and materials", 1, "12400.00", None),
                ("LED-HB", "LED high-bay fixture", 40, "145.00", None)],
         tax_rate=None, shipping="750.00"),
    dict(file="10_lakemoor_LPS-118.pdf", tpl="minimal", vendor="lakemoor", number="LPS-118",
         date="12/03/2026", due="01/02/2027", po=None,
         lines=[("", "Tri-fold brochures, full color", 1000, "0.42", None),
                ("", "Business cards, box of 250", 4, "38.00", None)],
         tax_rate="8"),
    dict(file="11_orchard_OLB-2290_scan.png", tpl="modern", vendor="orchard", number="OLB-2290",
         date="Dec 2, 2026", due="Jan 1, 2027", po="PO-5005",
         lines=[("", "Flour, 25 kg bag", 20, "21.40", None),
                ("", "Butter block, 1 kg", 60, "7.85", None),
                ("", "Vanilla extract, 1 L", 4, "39.00", None)],
         tax_rate=None, scan="light"),
    dict(file="12_kestrel_KP-2215_scan.jpg", tpl="classic", vendor="kestrel", number="KP-2215",
         date="Dec 4, 2026", due="Jan 3, 2027", po="PO-5006",
         lines=[("CB-181210", "Corrugated boxes 18x12x10", 300, "1.85", None),
                ("PT-6", "Packing tape, 6-pack", 50, "9.75", None)],
         tax_rate="8.25", scan="heavy"),
    dict(file="13_northfield_NOS-1017.pdf", tpl="modern", vendor="northfield", number="NOS-1017",
         date="Dec 5, 2026", due="Jan 4, 2027", po="PO-5007",
         lines=[("", "Whiteboard markers, 12-pack", 15, "14.20", None),
                ("", "Notebook A5, ruled", 100, "2.35", None)],
         tax_rate="8"),
    dict(file="14_ironleaf_IIP-88145.pdf", tpl="modern", vendor="ironleaf", number="IIP-88145",
         date="Dec 6, 2026", due="Jan 5, 2027", po="PO-9999",
         lines=[("", "Ball bearing 6204", 50, "6.80", None),
                ("", "Grease cartridge 14 oz", 24, "8.15", None)],
         tax_rate="8"),
]

PURCHASE_ORDERS = [
    ("PO-5001", "northfield", "2026-11-12", [("CP-A4-5", "Copy paper A4, box of 5 reams", 10, "42.50"),
                                               ("TN-BLK", "Toner cartridge, black", 4, "68.75"),
                                               ("DO-06", "Desk organizer, mesh", 6, "12.50")]),
    ("PO-5002", "kestrel", "2026-11-05", [("", "Corrugated boxes 18x12x10", 500, "1.85"),
                                            ("", "Stretch film roll 18in", 40, "24.90"),
                                            ("", "Packing tape, 6-pack", 120, "9.75"),
                                            ("", "Void fill paper roll", 30, "31.20")]),
    ("PO-5003", "ironleaf", "2026-11-14", [("HB-M10", "Hex bolts M10, box of 100", 200, "12.00"),
                                             ("LW-M10", "Lock washers M10, box of 100", 200, "3.40")]),
    ("PO-5004", "granitefield", "2026-10-30", [("PNL-200", "Panel upgrade 200A, labor and materials", 1, "12400.00"),
                                                 ("LED-HB", "LED high-bay fixture", 40, "145.00")]),
    ("PO-5005", "orchard", "2026-11-25", [("", "Flour, 25 kg bag", 20, "21.40"),
                                            ("", "Butter block, 1 kg", 60, "7.85"),
                                            ("", "Vanilla extract, 1 L", 4, "39.00")]),
    ("PO-5006", "kestrel", "2026-11-27", [("CB-181210", "Corrugated boxes 18x12x10", 300, "1.85"),
                                            ("PT-6", "Packing tape, 6-pack", 50, "9.75")]),
    ("PO-5007", "northfield", "2026-11-29", [("", "Whiteboard markers, 12-pack", 15, "14.20"),
                                               ("", "Notebook A5, ruled", 100, "2.35")]),
    ("PO-5008", "granitefield", "2026-12-01", [("CND-34", "EMT conduit 3/4in, 10 ft", 120, "8.90"),
                                                 ("BRK-20", "Circuit breaker 20A", 36, "24.50"),
                                                 ("WR-12", "Copper wire 12 AWG, 500 ft", 3, "189.00")]),
]

# Not seeded: these are for trying the upload (live demo + video). Served from /static/try/.
TRY_FILES = [
    dict(file="granitefield_GFE-5531_scan.jpg", tpl="classic", vendor="granitefield", number="GFE-5531",
         date="Dec 8, 2026", due="Jan 7, 2027", po="PO-5008",
         lines=[("CND-34", "EMT conduit 3/4in, 10 ft", 120, "8.90", None),
                ("BRK-20", "Circuit breaker 20A", 36, "24.50", None),
                ("WR-12", "Copper wire 12 AWG, 500 ft", 3, "189.00", None)],
         tax_rate="8", scan="light"),
    dict(file="cedarsage_CS-790.pdf", tpl="minimal", vendor="cedarsage", number="CS-790",
         date="Dec 9, 2026", due="Jan 8, 2027", po=None,
         lines=[("", "Holiday lunch buffet, per person", 60, "22.00", None),
                ("", "Dessert platter", 4, "65.00", "620.00")],
         tax_rate="8"),
]

# Goods receipts: received qty per PO line (same order as the PO lines)
RECEIPTS = [
    ("GR-7001", "PO-5001", "2026-11-19", [10, 4, 6]),
    ("GR-7002", "PO-5002", "2026-11-17", [500, 40, 120, 30]),
    ("GR-7003", "PO-5003", "2026-11-22", [180, 200]),
    ("GR-7004", "PO-5004", "2026-11-27", [1, 40]),
    ("GR-7005", "PO-5005", "2026-12-01", [20, 60, 4]),
    ("GR-7006", "PO-5006", "2026-12-03", [300, 50]),
    ("GR-7007", "PO-5007", "2026-12-04", [15, 100]),
    ("GR-7008", "PO-5008", "2026-12-07", [120, 36, 3]),
]


def totals(inv):
    rows = []
    for sku, desc, qty, price, printed in inv["lines"]:
        amount = d(printed) if printed else (d(qty) * d(price)).quantize(CENT, ROUND_HALF_UP)
        rows.append((sku, desc, qty, d(price), amount))
    sub = sum((r[4] for r in rows), Decimal("0"))
    tax = Decimal("0")
    if inv.get("printed_tax"):
        tax = d(inv["printed_tax"])
    elif inv.get("tax_rate"):
        tax = (sub * d(inv["tax_rate"]) / 100).quantize(CENT, ROUND_HALF_UP)
    ship = d(inv.get("shipping", "0"))
    return rows, sub, tax, ship, sub + tax + ship


def draw_classic(c, inv, v):
    W, H = letter
    rows, sub, tax, ship, total = totals(inv)
    c.setFillColor(HexColor(v["color"]))
    c.setFont("Helvetica-Bold", 20)
    c.drawString(50, H - 70, v["name"])
    c.setFillColor(HexColor("#333333"))
    c.setFont("Helvetica", 9.5)
    for i, line in enumerate(v["addr"] + [v["email"]]):
        c.drawString(50, H - 88 - i * 13, line)
    c.setFont("Helvetica-Bold", 16)
    c.setFillColor(HexColor("#555555"))
    c.drawRightString(W - 50, H - 70, "INVOICE")
    c.setFont("Helvetica", 10)
    c.setFillColor(HexColor("#222222"))
    info = [("Invoice Number:", inv["number"]), ("Invoice Date:", inv["date"]), ("Due Date:", inv["due"])]
    if inv["po"]:
        info.append(("PO Number:", inv["po"]))
    for i, (k, val) in enumerate(info):
        c.drawString(360, H - 100 - i * 15, k)
        c.drawString(455, H - 100 - i * 15, val)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, H - 180, "Bill To")
    c.setFont("Helvetica", 9.5)
    for i, line in enumerate(BUYER):
        c.drawString(50, H - 195 - i * 13, line)
    y = H - 280
    c.setFillColor(HexColor("#eef2f7"))
    c.rect(45, y - 6, W - 90, 20, stroke=0, fill=1)
    c.setFillColor(HexColor("#222222"))
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(52, y, "Item")
    c.drawString(130, y, "Description")
    c.drawRightString(390, y, "Qty")
    c.drawRightString(470, y, "Unit Price")
    c.drawRightString(W - 52, y, "Amount")
    c.setFont("Helvetica", 9.5)
    for sku, desc, qty, price, amount in rows:
        y -= 22
        c.drawString(52, y, sku)
        c.drawString(130, y, desc)
        c.drawRightString(390, y, str(qty))
        c.drawRightString(470, y, money(price))
        c.drawRightString(W - 52, y, money(amount))
    y -= 16
    c.setStrokeColor(HexColor("#cccccc"))
    c.line(45, y, W - 45, y)
    tot = [("Subtotal", money(sub))]
    if inv.get("tax_rate"):
        tot.append((f"Tax ({inv['tax_rate']}%)", money(tax)))
    if ship:
        tot.append(("Shipping", money(ship)))
    for k, val in tot:
        y -= 18
        c.drawString(380, y, k)
        c.drawRightString(W - 52, y, val)
    y -= 24
    c.setFont("Helvetica-Bold", 11)
    c.drawString(380, y, "Total Due")
    c.drawRightString(W - 52, y, "$" + money(total))
    c.setFont("Helvetica", 8.5)
    c.setFillColor(HexColor("#666666"))
    c.drawString(50, 80, "Payment terms: Net 30. Please include the invoice number with your payment.")
    c.drawString(50, 66, "Fictional company created for a software demo. Not a real invoice.")


def draw_modern(c, inv, v):
    W, H = letter
    rows, sub, tax, ship, total = totals(inv)
    c.setFillColor(HexColor(v["color"]))
    c.rect(0, H - 110, W, 110, stroke=0, fill=1)
    c.setFillColor(white)
    c.setFont("Helvetica-Bold", 22)
    c.drawString(50, H - 60, v["name"])
    c.setFont("Helvetica", 9.5)
    c.drawString(50, H - 80, "  |  ".join(v["addr"]) + "  |  " + v["email"])
    c.setFillColor(HexColor("#222222"))
    c.setFont("Helvetica-Bold", 13)
    c.drawString(50, H - 145, "Tax Invoice")
    cols = [("Invoice #", inv["number"]), ("Date", inv["date"]), ("Due", inv["due"])]
    if inv["po"]:
        cols.append(("PO #", inv["po"]))
    for i, (k, val) in enumerate(cols):
        x = 50 + i * 130
        c.setFont("Helvetica", 8.5)
        c.setFillColor(HexColor("#6b7280"))
        c.drawString(x, H - 175, k)
        c.setFont("Helvetica-Bold", 10.5)
        c.setFillColor(HexColor("#111111"))
        c.drawString(x, H - 190, val)
    c.setFont("Helvetica", 8.5)
    c.setFillColor(HexColor("#6b7280"))
    c.drawString(50, H - 225, "Billed to")
    c.setFillColor(HexColor("#111111"))
    c.setFont("Helvetica", 9.5)
    c.drawString(50, H - 239, BUYER[0] + ", " + BUYER[2] + ", " + BUYER[3])
    y = H - 290
    c.setFont("Helvetica-Bold", 9.5)
    c.setFillColor(HexColor(v["color"]))
    c.drawString(50, y, "Description")
    c.drawRightString(380, y, "Quantity")
    c.drawRightString(470, y, "Rate")
    c.drawRightString(W - 50, y, "Line Total")
    c.setStrokeColor(HexColor(v["color"]))
    c.line(50, y - 6, W - 50, y - 6)
    c.setFillColor(HexColor("#111111"))
    c.setFont("Helvetica", 9.5)
    for _sku, desc, qty, price, amount in rows:
        y -= 24
        c.drawString(50, y, desc)
        c.drawRightString(380, y, str(qty))
        c.drawRightString(470, y, money(price))
        c.drawRightString(W - 50, y, money(amount))
    y -= 14
    c.setStrokeColor(HexColor("#d1d5db"))
    c.line(50, y, W - 50, y)
    tot = [("Subtotal", money(sub))]
    if inv.get("tax_rate"):
        tot.append((f"Sales Tax {inv['tax_rate']}%", money(tax)))
    if ship:
        tot.append(("Freight", money(ship)))
    for k, val in tot:
        y -= 18
        c.drawString(390, y, k)
        c.drawRightString(W - 50, y, val)
    y -= 26
    c.setFont("Helvetica-Bold", 12)
    c.drawString(390, y, "Amount Due")
    c.drawRightString(W - 50, y, "USD " + money(total))
    c.setFont("Helvetica", 8.5)
    c.setFillColor(HexColor("#6b7280"))
    c.drawString(50, 70, "Fictional company created for a software demo. Not a real invoice.")


def draw_minimal(c, inv, v):
    W, H = letter
    rows, sub, tax, ship, total = totals(inv)
    c.setFillColor(HexColor("#111111"))
    c.setFont("Helvetica-Bold", 18)
    c.drawString(60, H - 80, v["name"])
    c.setFont("Helvetica", 9)
    c.setFillColor(HexColor("#555555"))
    c.drawString(60, H - 96, ", ".join(v["addr"]))
    c.drawString(60, H - 109, v["email"])
    c.setFillColor(HexColor("#111111"))
    c.setFont("Helvetica", 10)
    info = [("Inv No.", inv["number"]), ("Issued", inv["date"]), ("Payment Due", inv["due"])]
    for i, (k, val) in enumerate(info):
        c.drawString(60, H - 150 - i * 15, k)
        c.drawString(150, H - 150 - i * 15, val)
    c.drawString(360, H - 150, "Client")
    c.drawString(360, H - 165, BUYER[0])
    y = H - 240
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(60, y, "Details")
    c.drawRightString(390, y, "Units")
    c.drawRightString(470, y, "Price")
    c.drawRightString(W - 60, y, "Total")
    c.setFont("Helvetica", 9.5)
    for _sku, desc, qty, price, amount in rows:
        y -= 21
        c.drawString(60, y, desc)
        c.drawRightString(390, y, str(qty))
        c.drawRightString(470, y, "$" + money(price))
        c.drawRightString(W - 60, y, "$" + money(amount))
    y -= 30
    tot = [("Sub-total", money(sub))]
    if inv.get("tax_rate"):
        tot.append((f"Tax {inv['tax_rate']}%", money(tax)))
    for k, val in tot:
        c.drawString(390, y, k)
        c.drawRightString(W - 60, y, "$" + val)
        y -= 17
    y -= 6
    c.setFont("Helvetica-Bold", 11)
    c.drawString(390, y, "Balance Due")
    c.drawRightString(W - 60, y, "$" + money(total))
    c.setFont("Helvetica", 8.5)
    c.setFillColor(HexColor("#777777"))
    c.drawString(60, 70, "Fictional company created for a software demo. Not a real invoice.")


TEMPLATES = {"classic": draw_classic, "modern": draw_modern, "minimal": draw_minimal}


def make_pdf(inv, path: Path):
    v = VENDORS[inv["vendor"]]
    c = canvas.Canvas(str(path), pagesize=letter)
    c.setTitle(f"Invoice {inv['number']} (demo)")
    c.setAuthor(v["name"] + " (fictional)")
    TEMPLATES[inv["tpl"]](c, inv, v)
    c.showPage()
    c.save()


def make_scan(inv, path: Path):
    import pypdfium2 as pdfium

    tmp = path.with_suffix(".tmp.pdf")
    make_pdf(inv, tmp)
    pdf = pdfium.PdfDocument(str(tmp))
    heavy = inv["scan"] == "heavy"
    img = pdf[0].render(scale=2.2 if not heavy else 1.9).to_pil().convert("L")
    pdf.close()
    tmp.unlink()
    rnd = random.Random(42 if heavy else 7)
    img = img.rotate(0.8 if heavy else -0.5, resample=Image.BICUBIC, expand=True, fillcolor=255)
    # paper tone + noise
    px = img.load()
    w, h = img.size
    noise = 38 if heavy else 14
    for _ in range(int(w * h * (0.02 if heavy else 0.006))):
        x, y = rnd.randrange(w), rnd.randrange(h)
        px[x, y] = max(0, min(255, px[x, y] - rnd.randint(0, noise * 3)))
    img = img.filter(ImageFilter.GaussianBlur(1.1 if heavy else 0.5))
    img = ImageOps.autocontrast(img, cutoff=1)
    img = Image.eval(img, lambda p: int(p * (0.80 if heavy else 0.92) + (30 if heavy else 14)))
    rgb = Image.merge("RGB", (img, img.point(lambda p: int(p * 0.985)), img.point(lambda p: int(p * 0.94))))
    if path.suffix == ".jpg":
        rgb.save(path, quality=48 if heavy else 80)
    else:
        rgb.save(path)


def master_data():
    accounts = {"northfield": ("Office Supplies", "461"), "kestrel": ("Packaging Materials", "310"),
                "ironleaf": ("Repairs and Maintenance", "473"), "brightwave": ("IT Services", "485"),
                "silverbirch": ("Cleaning", "445"), "cedarsage": ("Meals and Entertainment", "420"),
                "granitefield": ("Building Improvements", "720"), "orchard": ("Cost of Goods Sold", "300")}
    vendors = [{"key": k, "name": v["name"], "email": v["email"], "category": accounts[k][0],
                "account_code": accounts[k][1]} for k, v in VENDORS.items() if k != "lakemoor"]
    pos = []
    for num, vk, date, lines in PURCHASE_ORDERS:
        pos.append({"po_number": num, "vendor": VENDORS[vk]["name"], "date": date,
                    "lines": [{"sku": s, "description": dsc, "qty": q, "unit_price": p} for s, dsc, q, p in lines]})
    receipts = []
    po_lines = {p[0]: p[3] for p in PURCHASE_ORDERS}
    for gr, po, date, qtys in RECEIPTS:
        receipts.append({"receipt_number": gr, "po_number": po, "date": date,
                         "lines": [{"sku": ln[0], "description": ln[1], "qty_received": q}
                                   for ln, q in zip(po_lines[po], qtys)]})
    return {"vendors": vendors, "purchase_orders": pos, "receipts": receipts}


def main():
    OUT.mkdir(exist_ok=True)
    for inv in INVOICES:
        path = OUT / inv["file"]
        if inv.get("scan"):
            make_scan(inv, path)
        else:
            make_pdf(inv, path)
        print("wrote", path.name)
    (OUT / "master_data.json").write_text(json.dumps(master_data(), indent=2), encoding="utf-8")
    print("wrote master_data.json")
    try_dir = ROOT / "app" / "static" / "try"
    try_dir.mkdir(parents=True, exist_ok=True)
    for inv in TRY_FILES:
        path = try_dir / inv["file"]
        make_scan(inv, path) if inv.get("scan") else make_pdf(inv, path)
        print("wrote try/", path.name)


if __name__ == "__main__":
    main()
