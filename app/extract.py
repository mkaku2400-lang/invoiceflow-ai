"""Turn an uploaded file into pages of positioned words.

PDF with a text layer -> words come straight from the PDF (exact, confidence 1.0).
Scanned PDF, PNG or JPG -> Tesseract OCR (word-level confidence from Tesseract).
Every page is also rendered to a PNG so the review screen can show it.
"""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps

MAX_PAGES = 5
RENDER_SCALE = 2.0
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}


class OCRUnavailable(RuntimeError):
    pass


@dataclass
class Word:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    conf: float = 1.0  # 0..1

    @property
    def height(self) -> float:
        return self.bottom - self.top


@dataclass
class Page:
    number: int  # 1-based
    width: float
    height: float
    source: str  # "text-layer" or "ocr"
    image_path: str
    words: list[Word] = field(default_factory=list)
    deskew: float = 0.0  # degrees the scan was straightened by


def tesseract_cmd() -> str | None:
    return os.environ.get("TESSERACT_CMD") or shutil.which("tesseract")


def ocr_available() -> bool:
    return tesseract_cmd() is not None


def estimate_skew(img: Image.Image, max_deg: float = 3.0, step: float = 0.2) -> float:
    """Find the small rotation that makes text lines most horizontal (projection profile)."""
    small = ImageOps.grayscale(img)
    small = small.resize((700, max(1, int(small.height * 700 / small.width))))
    small = small.point(lambda p: 0 if p < 160 else 255)
    best, best_score = 0.0, -1.0
    n = int(max_deg / step)
    for i in range(-n, n + 1):
        angle = i * step
        rot = small.rotate(angle, resample=Image.BILINEAR, fillcolor=255)
        rows = list(rot.resize((1, rot.height), Image.BOX).getdata())
        mean = sum(rows) / len(rows)
        score = sum((r - mean) ** 2 for r in rows)
        if score > best_score:
            best, best_score = angle, score
    return best


def deskew(img: Image.Image) -> tuple[Image.Image, float]:
    angle = estimate_skew(img)
    if abs(angle) < 0.15:
        return img, 0.0
    return img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=(255, 255, 255)), angle


def ocr_image(img: Image.Image) -> list[Word]:
    cmd = tesseract_cmd()
    if not cmd:
        raise OCRUnavailable("Tesseract OCR is not installed on this server, so images cannot be read.")
    import pytesseract

    pytesseract.pytesseract.tesseract_cmd = cmd
    gray = ImageOps.grayscale(img)
    scale = 1.0
    if gray.width < 1800:
        scale = 1800 / gray.width
        gray = gray.resize((int(gray.width * scale), int(gray.height * scale)), Image.LANCZOS)
    data = pytesseract.image_to_data(gray, output_type=pytesseract.Output.DICT, config="--psm 11")
    words: list[Word] = []
    for i, text in enumerate(data["text"]):
        text = (text or "").strip()
        conf = float(data["conf"][i])
        if not text or conf < 0:
            continue
        x, y, w, h = (data[k][i] / scale for k in ("left", "top", "width", "height"))
        words.append(Word(text=text, x0=x, x1=x + w, top=y, bottom=y + h, conf=max(0.0, min(1.0, conf / 100))))
    return words


def load_document(path: Path, pages_dir: Path, doc_key: str) -> list[Page]:
    pages_dir.mkdir(parents=True, exist_ok=True)
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _load_pdf(path, pages_dir, doc_key)
    if ext in IMAGE_TYPES:
        img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        if not ocr_available():
            raise OCRUnavailable("Tesseract OCR is not installed on this server, so images cannot be read.")
        img, angle = deskew(img)
        out = pages_dir / f"{doc_key}_p1.png"
        img.save(out)
        page = Page(1, img.width, img.height, "ocr", out.name, ocr_image(img))
        page.deskew = angle
        return [page]
    raise ValueError(f"Unsupported file type: {ext}. Use PDF, PNG or JPG.")


def _load_pdf(path: Path, pages_dir: Path, doc_key: str) -> list[Page]:
    import pdfplumber
    import pypdfium2 as pdfium

    pages: list[Page] = []
    rendered = pdfium.PdfDocument(str(path))
    try:
        with pdfplumber.open(path) as pdf:
            for i, p in enumerate(pdf.pages[:MAX_PAGES]):
                img = rendered[i].render(scale=RENDER_SCALE).to_pil().convert("RGB")
                out = pages_dir / f"{doc_key}_p{i + 1}.png"
                img.save(out)
                raw = p.extract_words(x_tolerance=1.5, y_tolerance=2, keep_blank_chars=False)
                if len(raw) >= 5:
                    words = [Word(w["text"], w["x0"], w["x1"], w["top"], w["bottom"], 1.0) for w in raw]
                    pages.append(Page(i + 1, float(p.width), float(p.height), "text-layer", out.name, words))
                else:  # scanned PDF: no usable text layer
                    img, angle = deskew(img)
                    img.save(out)
                    page = Page(i + 1, img.width, img.height, "ocr", out.name, ocr_image(img))
                    page.deskew = angle
                    pages.append(page)
    finally:
        rendered.close()
    return pages
