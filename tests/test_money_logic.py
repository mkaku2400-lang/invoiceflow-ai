from datetime import date
from decimal import Decimal

from app.approval import required_approvers
from app.duplicates import find_duplicates, norm_number
from app.matching import three_way_match
from app.money import money_equal, parse_money, q
from app.parse import parse_date
from app.validate import run_math_checks

S = {"auto_approve_limit": "1000", "two_level_limit": "10000", "approver_1": "Manager", "approver_2": "Finance Director"}


def fld(v):
    return {"value": v, "confidence": 1.0}


def fields(**kw):
    base = dict(vendor="Acme", invoice_number="A-1", invoice_date="2026-11-01", due_date="2026-12-01",
                subtotal=None, tax=None, tax_rate=None, shipping=None, discount=None, total=None)
    base.update(kw)
    return {k: fld(v) for k, v in base.items()}


def status(checks, cid):
    return next(c["status"] for c in checks if c["id"] == cid)


# ---------------------------------------------------------------- money parsing

def test_parse_money_formats():
    assert parse_money("$1,234.50") == Decimal("1234.50")
    assert parse_money("USD 4,359.23") == Decimal("4359.23")
    assert parse_money("1.234,56") == Decimal("1234.56")
    assert parse_money("(12.00)") == Decimal("-12.00")
    assert parse_money("12,50") == Decimal("12.50")
    assert parse_money("abc") is None
    assert parse_money("1,23,4") is None


def test_rounding_is_half_up_not_bankers():
    assert q(Decimal("0.125")) == Decimal("0.13")
    assert q(Decimal("4027") * Decimal("8.25") / 100) == Decimal("332.23")


def test_no_float_drift():
    assert money_equal(Decimal("0.1") + Decimal("0.2"), Decimal("0.3"))


# ---------------------------------------------------------------- math checks

def test_clean_invoice_passes_every_check():
    items = [{"qty": "10", "unit_price": "42.50", "amount": "425.00"}, {"qty": "4", "unit_price": "68.75", "amount": "275.00"}]
    c = run_math_checks(fields(subtotal="700.00", tax="56.00", tax_rate="8", total="756.00"), items, date(2026, 12, 10))
    assert all(x["status"] == "pass" for x in c), c


def test_line_math_error_is_explained():
    items = [{"qty": "3", "unit_price": "450.00", "amount": "1530.00"}]
    c = run_math_checks(fields(subtotal="1530.00", total="1530.00"), items, date(2026, 12, 10))
    bad = [x for x in c if x["status"] == "fail"]
    assert len(bad) == 1
    assert "1,350.00" in bad[0]["detail"] and "1,530.00" in bad[0]["detail"] and "180.00" in bad[0]["detail"]
    assert bad[0]["refs"] == ["line:0"]


def test_tax_overcharge_detected():
    items = [{"qty": "1", "unit_price": "1200.00", "amount": "1200.00"}]
    c = run_math_checks(fields(subtotal="1200.00", tax="106.00", tax_rate="8", total="1306.00"), items, date(2026, 12, 10))
    assert status(c, "tax") == "fail"
    assert status(c, "total") == "pass"  # the total is consistent with the (wrong) tax


def test_total_mismatch_detected():
    c = run_math_checks(fields(subtotal="100.00", tax="8.00", total="110.00"), [], date(2026, 12, 10))
    assert status(c, "total") == "fail"


def test_shipping_and_discount_in_total():
    c = run_math_checks(fields(subtotal="100.00", shipping="20.00", discount="10.00", total="110.00"), [],
                        date(2026, 12, 10))
    assert status(c, "total") == "pass"


def test_lines_must_add_up_to_subtotal():
    items = [{"qty": "1", "unit_price": "10.00", "amount": "10.00"}, {"qty": "1", "unit_price": "5.00", "amount": "5.00"}]
    c = run_math_checks(fields(subtotal="16.00", total="16.00"), items, date(2026, 12, 10))
    assert status(c, "subtotal") == "fail"


def test_missing_required_field_fails():
    f = fields(total=None)
    c = run_math_checks(f, [], date(2026, 12, 10))
    assert status(c, "required") == "fail"


def test_due_before_invoice_date():
    c = run_math_checks(fields(invoice_date="2026-12-05", due_date="2026-11-05", total="1.00"), [], date(2026, 12, 10))
    assert status(c, "dates") == "fail"


# ---------------------------------------------------------------- dates

def test_ambiguous_date_is_flagged_not_silently_chosen():
    iso, conf, note = parse_date("12/03/2026")
    assert iso == "2026-12-03" and conf < 0.8 and "Mar 12" in note


def test_unambiguous_dates():
    assert parse_date("25/12/2026")[:2] == ("2026-12-25", 1.0)
    assert parse_date("Nov 3, 2026")[0] == "2026-11-03"
    assert parse_date("3 November 2026")[0] == "2026-11-03"
    assert parse_date("2026-02-30") is None


# ---------------------------------------------------------------- duplicates

def test_norm_number():
    assert norm_number("SC-0042") == norm_number("SC42") == "SC42"
    assert norm_number("INV 1001") == "INV1001"


def test_exact_and_near_duplicates_with_reasons():
    base = {"id": 9, "file_hash": "x", "vendor": "Silverbirch Cleaning Services", "invoice_number": "SC42",
            "invoice_date": "2026-11-13", "total": "1240.00"}
    others = [{"id": 1, "file_hash": "y", "vendor": "Silverbirch Cleaning Services LLC", "invoice_number": "SC-0042",
               "invoice_date": "2026-11-10", "total": "1240.00", "label": "#1 SC-0042"},
              {"id": 2, "file_hash": "z", "vendor": "Other Co", "invoice_number": "SC42",
               "invoice_date": "2026-11-13", "total": "1240.00"}]
    d = find_duplicates(base, others)
    assert len(d) == 1 and d[0]["invoice_id"] == 1 and d[0]["kind"] == "near"
    text = " ".join(d[0]["reasons"])
    assert "leading zeros" in text and "3 day(s) apart" in text


def test_same_file_is_exact_duplicate():
    a = {"id": 2, "file_hash": "h", "vendor": "A", "invoice_number": "1", "invoice_date": None, "total": "5"}
    d = find_duplicates(a, [{"id": 1, "file_hash": "h", "vendor": "B", "invoice_number": "2", "total": "9"}])
    assert d[0]["kind"] == "exact"


def test_different_amount_far_apart_is_not_duplicate():
    a = {"id": 2, "file_hash": "a", "vendor": "A", "invoice_number": "100", "invoice_date": "2026-11-01", "total": "50"}
    b = {"id": 1, "file_hash": "b", "vendor": "A", "invoice_number": "200", "invoice_date": "2026-11-02", "total": "51"}
    assert find_duplicates(a, [b]) == []


# ---------------------------------------------------------------- three-way match

PO = {"po_number": "PO-1", "vendor": "Ironleaf Industrial Parts",
      "lines": [{"sku": "HB", "description": "Hex bolts M10", "qty": 200, "unit_price": "12.00"},
                {"sku": "LW", "description": "Lock washers M10", "qty": 200, "unit_price": "3.40"}]}
REC = [{"receipt_number": "GR-1", "lines": [{"sku": "HB", "description": "Hex bolts M10", "qty_received": 180},
                                            {"sku": "LW", "description": "Lock washers M10", "qty_received": 200}]}]


def test_three_way_mismatch_price_and_quantity():
    items = [{"sku": "HB", "description": "Hex bolts M10", "qty": "200", "unit_price": "12.75"},
             {"sku": "LW", "description": "Lock washers M10", "qty": "200", "unit_price": "3.40"}]
    r = three_way_match("PO-1", "Ironleaf Industrial Parts", items, PO, REC, Decimal("2"))
    assert r["status"] == "mismatch"
    notes = " ".join(r["lines"][0]["notes"])
    assert "+6.25%" in notes and "only 180 received" in notes
    assert r["lines"][1]["status"] == "ok"


def test_three_way_within_tolerance_matches():
    rec = [{"receipt_number": "GR-1", "lines": [{"sku": "HB", "qty_received": 200}, {"sku": "LW", "qty_received": 200}]}]
    items = [{"sku": "HB", "description": "Hex bolts", "qty": "200", "unit_price": "12.20"}]
    r = three_way_match("PO-1", "Ironleaf Industrial Parts", items, PO, rec, Decimal("2"))
    assert r["status"] == "matched"


def test_over_billing_across_invoices_is_caught():
    rec = [{"receipt_number": "GR-1", "lines": [{"sku": "HB", "qty_received": 200}, {"sku": "LW", "qty_received": 200}]}]
    items = [{"sku": "LW", "description": "Lock washers", "qty": "150", "unit_price": "3.40"}]
    earlier = [{"label": "#4 A-100", "items": [{"sku": "LW", "description": "Lock washers", "qty": "100"}]}]
    r = three_way_match("PO-1", "Ironleaf Industrial Parts", items, PO, rec, Decimal("2"), earlier_invoices=earlier)
    assert r["status"] == "mismatch"
    assert "100 already billed on #4 A-100" in r["lines"][0]["notes"][0]
    r = three_way_match("PO-1", "Ironleaf Industrial Parts", items, PO, rec, Decimal("2"))
    assert r["status"] == "matched"


def test_ocr_spacing_difference_still_matches_po_line():
    from app.matching import match_line
    po_lines = [{"sku": "", "description": "Flour, 25 kg bag"}, {"sku": "", "description": "Vanilla extract, 1 L"}]
    assert match_line({"description": "Vanilla extract, 1L"}, po_lines) == 1
    assert match_line({"description": "Copper wire"}, po_lines) is None


def test_no_lines_read_never_counts_as_matched():
    r = three_way_match("PO-1", "Ironleaf Industrial Parts", [], PO, REC, Decimal("2"))
    assert r["status"] == "mismatch" and "No line items" in r["summary"]


def test_unread_quantity_blocks_match():
    items = [{"sku": "LW", "description": "Lock washers M10", "qty": None, "unit_price": "3.40"}]
    r = three_way_match("PO-1", "Ironleaf Industrial Parts", items, PO, REC, Decimal("2"))
    assert r["status"] == "mismatch"


def test_po_not_found_and_no_po():
    assert three_way_match("PO-9", "x", [], None, [], Decimal("2"))["status"] == "po_not_found"
    assert three_way_match(None, "x", [], None, [], Decimal("2"))["status"] == "no_po"


def test_vendor_must_match_po():
    items = [{"sku": "LW", "description": "Lock washers", "qty": "10", "unit_price": "3.40"}]
    r = three_way_match("PO-1", "Somebody Else Ltd", items, PO, REC, Decimal("2"))
    assert r["status"] == "mismatch" and "not Somebody Else Ltd" in r["summary"]


# ---------------------------------------------------------------- approvals

def test_approval_levels():
    assert required_approvers(Decimal("837.00"), S) == []
    assert required_approvers(Decimal("1000.00"), S) == []
    assert required_approvers(Decimal("1000.01"), S) == ["Manager"]
    assert required_approvers(Decimal("18950.00"), S) == ["Manager", "Finance Director"]
    assert required_approvers(None, S) == ["Manager"]
