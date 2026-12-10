"""Dev helper: print the OCR lines/segments of a sample (run inside Docker)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.extract import load_document  # noqa: E402
from app.parse import build_lines  # noqa: E402

for name in sys.argv[1:]:
    pages = load_document(Path("samples") / name, Path("/tmp/pages"), "dbg")
    for ln in build_lines(pages[0].words)[:40]:
        print(" || ".join(f"{s.text} [{s.conf:.2f} h{s.height:.0f}]" for s in ln.segments))
