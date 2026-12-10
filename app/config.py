from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("DATA_DIR", ROOT / "data"))
DB_PATH = DATA_DIR / "invoiceflow.db"
UPLOAD_DIR = DATA_DIR / "uploads"
PAGES_DIR = DATA_DIR / "pages"
SAMPLES_DIR = ROOT / "samples"
DEMO_MODE = os.environ.get("DEMO_MODE", "1") == "1"
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "15"))
MAX_DEMO_INVOICES = int(os.environ.get("MAX_DEMO_INVOICES", "150"))
