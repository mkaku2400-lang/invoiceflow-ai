"""End-to-end: generated sample PDFs -> extraction -> checks -> workflow, through the HTTP API."""
import importlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def client(tmp_path_factory, monkeypatch_module):
    data = tmp_path_factory.mktemp("data")
    monkeypatch_module.setenv("DATA_DIR", str(data))
    import app.config
    importlib.reload(app.config)
    import app.db, app.service, app.main  # noqa: E401
    for m in (app.db, app.service, app.main):
        importlib.reload(m)
    with TestClient(app.main.app) as c:
        yield c


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def by_number(client, number):
    rows = [r for r in client.get("/api/invoices").json() if r["invoice_number"] == number]
    return sorted(rows, key=lambda r: r["id"])


def test_seed_extracts_pdfs_exactly(client):
    inv = client.get(f"/api/invoices/{by_number(client, 'KP-2207')[0]['id']}").json()
    f = inv["data"]["fields"]
    assert f["vendor"]["value"] == "Kestrel Packaging Co."
    assert f["invoice_date"]["value"] == "2026-11-18"
    assert f["total"]["value"] == "4359.23" and f["tax_rate"]["value"] == "8.25"
    assert len(inv["data"]["line_items"]) == 4
    assert all(0 <= x for x in f["total"]["bbox"]) and f["total"]["page"] == 1


def test_expected_outcomes(client):
    st = {r["invoice_number"]: r["status"] for r in sorted(client.get("/api/invoices").json(), key=lambda r: -r["id"])}
    assert st["IIP-88120"] == "exception"      # price + quantity mismatch
    assert st["BW-3301"] == "exception"        # line math error
    assert st["CS-771"] == "exception"         # tax overcharge
    assert st["SC42"] == "exception"           # near duplicate of SC-0042
    assert st["IIP-88145"] == "exception"      # PO not found
    assert st["LPS-118"] == "needs_review"     # ambiguous dates
    assert st["NOS-1017"] == "approved"        # auto-approved, under limit and matched
    assert st["GFE-5510"] == "awaiting_approval"
    dup = by_number(client, "NOS-1001")
    assert dup[0]["status"] == "posted" and dup[1]["status"] == "exception" and dup[1]["duplicate"]


def test_review_confirm_then_approve_flow(client):
    inv_id = by_number(client, "LPS-118")[0]["id"]
    r = client.patch(f"/api/invoices/{inv_id}/fields", json={"field": "invoice_date", "value": "2026-12-03"})
    assert r.status_code == 200
    r = client.post(f"/api/invoices/{inv_id}/confirm-all", json={})
    inv = r.json()
    assert inv["status"] == "awaiting_approval"  # new vendor -> never auto-approved
    assert any("New vendor" in x for x in inv["checks"]["risks"])
    assert client.post(f"/api/invoices/{inv_id}/approve", json={"role": "Finance Director"}).status_code == 400
    inv = client.post(f"/api/invoices/{inv_id}/approve", json={"role": "Manager"}).json()
    assert inv["status"] == "approved"


def test_two_level_approval_order(client):
    inv_id = by_number(client, "GFE-5510")[0]["id"]
    assert client.post(f"/api/invoices/{inv_id}/approve", json={"role": "Finance Director"}).status_code == 400
    assert client.post(f"/api/invoices/{inv_id}/approve", json={"role": "Manager"}).json()["status"] == "awaiting_approval"
    assert client.post(f"/api/invoices/{inv_id}/approve", json={"role": "Finance Director"}).json()["status"] == "approved"


def test_correcting_a_value_reruns_checks_and_audits(client):
    inv_id = by_number(client, "BW-3301")[0]["id"]
    inv = client.patch(f"/api/invoices/{inv_id}/lines/1", json={"amount": "1350.00"}).json()
    fails = [c for c in inv["checks"]["math"] if c["status"] == "fail"]
    assert any(c["id"] == "subtotal" for c in fails)  # subtotal still says 2,670.00
    audit = client.get(f"/api/audit?invoice_id={inv_id}").json()
    assert any("1530.00 -> 1350.00" in a["detail"] for a in audit)


def test_override_requires_reason_and_goes_to_manual_approval(client):
    inv_id = by_number(client, "IIP-88145")[0]["id"]
    assert client.post(f"/api/invoices/{inv_id}/override", json={"reason": ""}).status_code == 400
    inv = client.post(f"/api/invoices/{inv_id}/override", json={"reason": "PO number typo, real PO is PO-5008"}).json()
    assert inv["status"] == "awaiting_approval"


def test_simulated_post_and_exports(client):
    inv_id = by_number(client, "NOS-1017")[0]["id"]
    p = client.get(f"/api/invoices/{inv_id}/payload/xero").json()
    assert p["mode"].startswith("SIMULATION") and p["body"]["Invoices"][0]["Type"] == "ACCPAY"
    assert client.post(f"/api/invoices/{inv_id}/post/xero").json()["status"] == "posted"
    log = client.get("/api/sync-log").json()
    assert log[0]["result"].startswith("SIMULATED")
    qb = client.get("/api/export/quickbooks.csv").text
    assert qb.splitlines()[0].startswith("Bill No.,Supplier,Bill Date") and "NOS-1017" in qb
    xe = client.get("/api/export/xero.csv").text
    assert xe.startswith("*ContactName") and "Tax on Purchases" in xe
    xl = client.get("/api/export/invoices.xlsx?scope=all")
    assert xl.status_code == 200 and xl.content[:2] == b"PK"


def test_upload_rejects_bad_types_and_flags_same_file(client):
    r = client.post("/api/invoices/upload", files={"files": ("x.exe", b"MZ", "application/octet-stream")}).json()
    assert r["errors"] and not r["processed"]
    pdf = (ROOT / "samples" / "13_northfield_NOS-1017.pdf").read_bytes()
    r = client.post("/api/invoices/upload", files={"files": ("again.pdf", pdf, "application/pdf")}).json()
    inv = client.get(f"/api/invoices/{r['processed'][0]['id']}").json()
    reasons = " ".join(x for d in inv["checks"]["duplicates"] for x in d["reasons"])
    assert "exact same file" in reasons and inv["status"] == "exception"


def test_scanned_images_are_read_with_ocr(client):
    from app.extract import ocr_available
    if not ocr_available():
        pytest.skip("Tesseract not installed here (it is in the Docker image)")
    row = by_number(client, "OLB-2290")[0]
    inv = client.get(f"/api/invoices/{row['id']}").json()
    assert inv["data"]["pages"][0]["source"] == "ocr"
    assert inv["data"]["fields"]["total"]["value"] == "1055.00"
    assert inv["checks"]["match"]["status"] == "matched"


def test_page_image_path_is_validated(client):
    assert client.get("/api/pages/..%2F..%2Fapp%2Fmain.py").status_code == 404
