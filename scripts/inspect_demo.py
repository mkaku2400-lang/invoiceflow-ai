"""Dev helper: reset the demo and print what happened to every sample."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db, service  # noqa: E402

if "--no-reset" not in sys.argv:
    print(service.reset_demo())
with db.conn() as c:
    for row in service.list_invoices()[::-1]:
        inv = service.get(c, row["id"])
        ch = inv["checks"]
        print(f"#{inv['id']:<3}{inv['status']:<18}{inv['vendor'] or '-':<32}{inv['invoice_number'] or '-':<11}"
              f"{inv['total'] or '-':>10}  match={ch['match']['status']}")
        for r in ch["review"]:
            print("      REVIEW", r["label"], r["confidence"], r["note"])
        for e in ch["exceptions"]:
            print("      EXC   ", e)
        for r in ch["risks"]:
            print("      RISK  ", r)
