"""Layout-aware field extraction with a confidence score and source box for every value.

Rule: if a value cannot be found with reasonable certainty it is left empty or marked
for review. Nothing is invented, and the largest number on the page is never "assumed"
to be the total.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from datetime import date, datetime

from .extract import Page, Word
from .money import parse_money, parse_qty, plain

# --------------------------------------------------------------------------- layout

@dataclass
class Segment:
    words: list[Word]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def x0(self) -> float:
        return min(w.x0 for w in self.words)

    @property
    def x1(self) -> float:
        return max(w.x1 for w in self.words)

    @property
    def top(self) -> float:
        return min(w.top for w in self.words)

    @property
    def bottom(self) -> float:
        return max(w.bottom for w in self.words)

    @property
    def height(self) -> float:
        return sum(w.height for w in self.words) / len(self.words)

    @property
    def conf(self) -> float:
        return sum(w.conf for w in self.words) / len(self.words)


@dataclass
class Line:
    segments: list[Segment]

    @property
    def text(self) -> str:
        return "  ".join(s.text for s in self.segments)

    @property
    def top(self) -> float:
        return min(s.top for s in self.segments)

    @property
    def bottom(self) -> float:
        return max(s.bottom for s in self.segments)


def build_lines(words: list[Word]) -> list[Line]:
    if not words:
        return []
    heights = sorted(w.height for w in words)
    med_h = heights[len(heights) // 2] or 1.0
    rows: list[list[Word]] = []
    centers: list[float] = []
    for w in sorted(words, key=lambda w: ((w.top + w.bottom) / 2, w.x0)):
        cy = (w.top + w.bottom) / 2
        for idx in range(len(rows) - 1, max(-1, len(rows) - 4), -1):
            row_h = sum(x.height for x in rows[idx]) / len(rows[idx])
            if abs(cy - centers[idx]) <= max(1.5, 0.45 * med_h, 0.35 * min(w.height, row_h)):
                rows[idx].append(w)
                centers[idx] = sum((x.top + x.bottom) / 2 for x in rows[idx]) / len(rows[idx])
                break
        else:
            rows.append([w])
            centers.append(cy)
    lines = []
    for row in rows:
        row.sort(key=lambda w: w.x0)
        segs: list[list[Word]] = [[row[0]]]
        for prev, cur in zip(row, row[1:]):
            # a column gap is wider than a normal word space for that font size
            gap_limit = max(med_h * 1.1, 0.75 * (prev.height + cur.height) / 2, 1.0)
            if cur.x0 - prev.x1 > gap_limit:
                segs.append([cur])
            else:
                segs[-1].append(cur)
        lines.append(Line([Segment(s) for s in segs]))
    lines.sort(key=lambda ln: ln.top)
    return lines


def label_len(seg: Segment, pattern: str) -> int:
    """How many leading words of the segment form the label (longest match), 0 if none."""
    best = 0
    for k in range(1, min(6, len(seg.words)) + 1):
        if re.fullmatch(pattern, " ".join(w.text for w in seg.words[:k]), re.I):
            best = k
    return best


def bbox(words: list[Word], page: Page) -> list[float]:
    return [round(min(w.x0 for w in words) / page.width, 4), round(min(w.top for w in words) / page.height, 4),
            round(max(w.x1 for w in words) / page.width, 4), round(max(w.bottom for w in words) / page.height, 4)]


def overlap(a0, a1, b0, b1) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


# --------------------------------------------------------------------------- value parsers

MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec"


def parse_date(text: str) -> tuple[str, float, str] | None:
    """Return (iso_date, confidence_factor, note) or None."""
    t = text.strip().strip(":")
    m = re.match(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", t)
    if m:
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        try:
            if a > 12:
                return date(y, b, a).isoformat(), 1.0, ""
            if b > 12 or a == b:
                return date(y, a, b).isoformat(), 1.0, ""
            us = date(y, a, b)
            eu = date(y, b, a)
        except ValueError:
            return None
        return (us.isoformat(), 0.55,
                f"Ambiguous date '{m[0]}': it could be {us:%b %d, %Y} (US order) or {eu:%b %d, %Y} "
                f"(day first). US order is shown; please confirm.")
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3])).isoformat(), 1.0, ""
        except ValueError:
            return None
    clean = re.sub(r"[,.]", " ", t)
    clean = re.sub(r"\s+", " ", clean).strip()
    for pat, fmt in ((rf"^({MONTHS})[a-z]*\s+\d{{1,2}}\s+\d{{4}}", ("%b %d %Y", "%B %d %Y")),
                     (rf"^\d{{1,2}}\s+({MONTHS})[a-z]*\s+\d{{4}}", ("%d %b %Y", "%d %B %Y"))):
        m = re.match(pat, clean, re.I)
        if m:
            chunk = m[0].replace("Sept", "Sep").replace("sept", "sep")
            for f in fmt:
                try:
                    return datetime.strptime(chunk.title(), f).date().isoformat(), 1.0, ""
                except ValueError:
                    continue
    return None


def parse_ref(text: str) -> str | None:
    token = text.strip().lstrip(":#").strip().split(" ")[0].rstrip(".,;:")
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9\-/_.]{1,24}", token) and re.search(r"\d", token):
        return token
    return None


# --------------------------------------------------------------------------- labels

LBL = {
    "invoice_number": r"(invoice|inv|bill)\.?\s*(no\.?|number|num\.?|#)\s*[:#]?",
    "invoice_date": r"(invoice\s+date|date\s+of\s+issue|issue\s+date|issued(\s+on)?|bill\s+date|date)\s*:?",
    "due_date": r"(due\s+date|payment\s+due(\s+date)?|due\s+on|due\s+by|due)\s*:?",
    "po_number": r"(p\.?\s?o\.?\s*(no\.?|number|#)?|purchase\s+order(\s+(no\.?|number|#))?)\s*[:#]?",
    "subtotal": r"sub[\s\-]?total\s*:?",
    "tax": r"((sales\s+)?tax|vat|gst|hst)(\s*\(?\s*\d{1,2}(\.\d{1,3})?\s*%\s*\)?)?\s*:?",
    "shipping": r"(shipping|freight)(\s+(fee|charge|cost))?\s*:?",
    "discount": r"discount\s*:?",
    "total": r"((grand|invoice)\s+)?total(\s+(due|amount|payable|usd))?\s*:?|amount\s+(due|payable)\s*:?"
             r"|balance\s+due\s*:?",
}
TABLE_END = r"sub[\s\-]?total\s*:?|" + LBL["total"]

COLS = {
    "sku": r"item|sku|code|item\s+code|part\s+(no\.?|#)",
    "description": r"description|details|item\s+description|service|particulars|product",
    "qty": r"qty|quantity|units|hours|hrs",
    "unit_price": r"unit\s+price|price|rate|unit\s+cost",
    "amount": r"amount|line\s+total|total|ext\.?\s+price",
}

HEADER_FIELDS = ("invoice_number", "invoice_date", "due_date", "po_number")
MONEY_FIELDS = ("subtotal", "tax", "shipping", "discount", "total")
REQUIRED = ("vendor", "invoice_number", "invoice_date", "total")


def empty_field(note="Not found on the document. Left empty on purpose: nothing is guessed."):
    return {"value": None, "confidence": 0.0, "page": None, "bbox": None, "source": None, "note": note}


@dataclass
class Cand:
    value: str
    conf: float
    words: list[Word]
    page: Page
    note: str = ""
    raw_label: str = ""


def _value_from(words: list[Word], field: str):
    text = " ".join(w.text for w in words)
    if field in ("invoice_number", "po_number"):
        v = parse_ref(text)
        return (v, 1.0, "", words[:1]) if v else None
    if field in ("invoice_date", "due_date"):
        for n in range(min(4, len(words)), 0, -1):
            r = parse_date(" ".join(w.text for w in words[:n]))
            if r:
                return r[0], r[1], r[2], words[:n]
        return None
    v = parse_money(text)
    if v is None and len(words) > 1:
        v = parse_money(words[-1].text)
        words = words[-1:]
    return (plain(v), 1.0, "", words) if v is not None else None


def find_labeled(lines_by_page, field: str, start_line: dict | None = None) -> list[Cand]:
    out: list[Cand] = []
    pattern = LBL[field]
    for page, lines in lines_by_page:
        first = (start_line or {}).get(page.number, 0)
        for li in range(first, len(lines)):
            line = lines[li]
            for si, seg in enumerate(line.segments):
                k = label_len(seg, pattern)
                if not k:
                    continue
                label_words = seg.words[:k]
                options = []
                if seg.words[k:]:
                    options.append((seg.words[k:], 0.98, ""))
                if si + 1 < len(line.segments):
                    options.append((line.segments[si + 1].words, 0.96, ""))
                for lj in range(li + 1, min(li + 3, len(lines))):
                    for seg2 in lines[lj].segments:
                        if overlap(seg.x0 - 4, seg.x1 + 30, seg2.x0, seg2.x1) > 0:
                            options.append((seg2.words, 0.92, ""))
                            break
                for words, base, note in options:
                    r = _value_from(words, field)
                    if r:
                        value, factor, vnote, used = r
                        conf = base * factor * (sum(w.conf for w in used + label_words) / len(used + label_words))
                        out.append(Cand(value, conf, used, page, vnote or note,
                                        " ".join(w.text for w in label_words)))
                        break
    return out


def pick(cands: list[Cand], prefer_last=False) -> Cand | None:
    if not cands:
        return None
    chosen = cands[-1] if prefer_last else cands[0]
    distinct = {c.value for c in cands}
    if len(distinct) > 1:
        chosen.conf = min(chosen.conf, 0.6)
        chosen.note = (chosen.note + " " if chosen.note else "") + \
            f"The document shows different values for this field ({', '.join(sorted(distinct))}). Please confirm."
    elif len(cands) > 1:
        chosen.conf = min(0.99, chosen.conf + 0.01)
    return chosen


def as_field(c: Cand | None, low_note="") -> dict:
    if c is None:
        return empty_field()
    conf = round(c.conf, 3)
    note = c.note
    if c.page.source == "ocr" and conf < 0.8 and not note:
        note = "OCR is not sure about this text (scan quality). Please check it against the document."
    return {"value": c.value, "confidence": conf, "page": c.page.number, "bbox": bbox(c.words, c.page),
            "source": c.page.source, "note": note or low_note}


# --------------------------------------------------------------------------- vendor

def norm_vendor(name: str) -> str:
    n = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower().replace("&", " and "))
    n = re.sub(r"\b(inc|llc|ltd|limited|co|corp|corporation|company|gmbh|plc)\b", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def find_vendor(lines_by_page, vendor_master: list[dict]) -> dict:
    page, lines = lines_by_page[0]
    best: tuple[float, Segment] | None = None
    skip = re.compile(r"((tax\s+)?invoice|bill|receipt|statement|bill\s+to|billed\s+to|invoice\s+to)", re.I)
    for line in lines:
        if line.top > page.height * 0.3:
            break
        for seg in line.segments:
            txt = seg.text.strip()
            if skip.fullmatch(txt) or "@" in txt or not re.search(r"[A-Za-z]{3}", txt):
                continue
            if any(label_len(seg, LBL[f]) for f in HEADER_FIELDS):
                continue
            score = seg.height
            if best is None or score > best[0] * 1.05:
                best = (score, seg)
    master = {norm_vendor(v["name"]): v for v in vendor_master}
    if best:
        seg = best[1]
        name = seg.text.strip()
        conf = 0.9 * seg.conf
        match = difflib.get_close_matches(norm_vendor(name), list(master), n=1, cutoff=0.82)
        if match:
            canonical = master[match[0]]["name"]
            note = "Matched to the vendor list." if canonical == name else \
                f"Read as '{name}', matched to vendor list entry '{canonical}'."
            return {"value": canonical, "confidence": round(max(conf, 0.97 if seg.conf > 0.85 else conf), 3),
                    "page": page.number, "bbox": bbox(seg.words, page), "source": page.source, "note": note}
        return {"value": name, "confidence": round(conf, 3), "page": page.number, "bbox": bbox(seg.words, page),
                "source": page.source, "note": "Vendor is not in the vendor list yet."}
    # fallback: vendor e-mail domain or name printed anywhere on the document
    for pg, lns in lines_by_page:
        for line in lns:
            for seg in line.segments:
                for v in vendor_master:
                    if v.get("email") and v["email"].lower() in seg.text.lower():
                        return {"value": v["name"], "confidence": 0.85, "page": pg.number,
                                "bbox": bbox(seg.words, pg), "source": pg.source,
                                "note": f"Vendor name not readable; identified by the e-mail {v['email']} on the invoice."}
    return empty_field()


def find_currency(all_text: str) -> dict:
    m = re.search(r"\b(USD|EUR|GBP|CAD|AUD|PKR|INR|AED)\b", all_text)
    if m:
        return {"value": m[1], "confidence": 0.98, "page": None, "bbox": None, "source": None,
                "note": "Currency code printed on the invoice."}
    for sym, code in (("$", "USD"), ("€", "EUR"), ("£", "GBP")):
        if sym in all_text:
            note = "Dollar sign on the invoice; USD used." if code == "USD" else f"{sym} sign on the invoice."
            return {"value": code, "confidence": 0.9, "page": None, "bbox": None, "source": None, "note": note}
    return {"value": "USD", "confidence": 0.5, "page": None, "bbox": None, "source": None,
            "note": "No currency shown on the invoice. Company default (USD) used; please confirm."}


# --------------------------------------------------------------------------- line items

def _col_role(seg: Segment) -> str | None:
    for role, pat in COLS.items():
        if re.fullmatch(pat, seg.text.strip().rstrip(":"), re.I):
            return role
    return None


def find_table(lines_by_page):
    items = []
    end_lines: dict[int, int] = {}
    for page, lines in lines_by_page:
        header_idx = None
        cols = []
        for li, line in enumerate(lines):
            roles = [(_col_role(s), s) for s in line.segments]
            found = {r for r, _ in roles if r}
            if {"description", "qty"} <= found and found & {"amount", "unit_price"}:
                header_idx = li
                cols = [(r, s.x0, s.x1) for r, s in roles if r]
                # OCR sometimes drops a faint heading: give the missing money column the space to the right
                last = max(c[2] for c in cols)
                if "amount" not in found:
                    cols.append(("amount", last + 8, page.width))
                break
        if header_idx is None:
            continue
        li = header_idx + 1
        while li < len(lines):
            line = lines[li]
            if label_len(line.segments[0], TABLE_END) or any(label_len(s, TABLE_END) for s in line.segments[1:2]):
                break
            row: dict[str, Segment] = {}
            for seg in line.segments:
                best = max(cols, key=lambda c: (overlap(seg.x0, seg.x1, c[1], c[2]),
                                                 -abs((seg.x0 + seg.x1) / 2 - (c[1] + c[2]) / 2)))
                if best[0] in row:
                    row[best[0]] = Segment(row[best[0]].words + seg.words)
                else:
                    row[best[0]] = seg
            numbers = [r for r in ("qty", "unit_price", "amount") if r in row]
            if not numbers and "description" in row and items and items[-1]["page"] == page.number:
                items[-1]["description"] += " " + row["description"].text
                li += 1
                continue
            if not numbers:
                li += 1
                continue
            words = [w for s in row.values() for w in s.words]
            qty = parse_qty(row["qty"].text) if "qty" in row else None
            price = parse_money(row["unit_price"].text) if "unit_price" in row else None
            amount = parse_money(row["amount"].text) if "amount" in row else None
            conf = 0.97 * sum(w.conf for w in words) / len(words)
            note = ""
            unclear = [w.text for w in words if w.conf < 0.6]
            if unclear:
                conf = min(conf, 0.7)
                note = "OCR is unsure about: " + ", ".join(f"'{t}'" for t in unclear) + ". Check against the scan."
            elif page.source == "ocr" and conf < 0.8:
                note = "OCR is not fully sure about this line. Check against the scan."
            missing = [n for n, v in (("quantity", qty), ("unit price", price), ("amount", amount)) if v is None]
            if missing:
                conf = min(conf, 0.5)
                note = "Could not read: " + ", ".join(missing) + "."
            items.append({
                "sku": row["sku"].text if "sku" in row else "",
                "description": row["description"].text if "description" in row else "",
                "qty": str(qty) if qty is not None else None,
                "unit_price": plain(price) if price is not None else None,
                "amount": plain(amount) if amount is not None else None,
                "confidence": round(conf, 3), "page": page.number, "bbox": bbox(words, page),
                "source": page.source, "note": note,
            })
            li += 1
        end_lines[page.number] = li
    return items, end_lines


# --------------------------------------------------------------------------- main entry

def extract_fields(pages: list[Page], vendor_master: list[dict]) -> dict:
    lines_by_page = [(p, build_lines(p.words)) for p in pages]
    fields: dict[str, dict] = {}
    fields["vendor"] = find_vendor(lines_by_page, vendor_master)
    for f in HEADER_FIELDS:
        c = pick(find_labeled(lines_by_page, f))
        if f == "po_number" and c is None:
            fields[f] = {"value": None, "confidence": 1.0, "page": None, "bbox": None, "source": None,
                         "note": "No PO number printed on this invoice (non-PO spend)."}
            continue
        fields[f] = as_field(c)
    items, end_lines = find_table(lines_by_page)
    after_table = end_lines or None
    for f in MONEY_FIELDS:
        c = pick(find_labeled(lines_by_page, f, after_table), prefer_last=True)
        if f in ("shipping", "discount") and c is None:
            fields[f] = {"value": None, "confidence": 1.0, "page": None, "bbox": None, "source": None,
                         "note": f"No {f} line on the invoice."}
            continue
        fields[f] = as_field(c)
        if f == "tax":
            if c:
                m = re.search(r"(\d{1,2}(?:\.\d{1,3})?)\s*%", c.raw_label)
                fields["tax_rate"] = {"value": m[1] if m else None, "confidence": c.conf if m else 1.0,
                                      "page": c.page.number, "bbox": None, "source": c.page.source,
                                      "note": "" if m else "No tax rate printed."}
            else:
                fields["tax"] = {"value": None, "confidence": 1.0, "page": None, "bbox": None, "source": None,
                                 "note": "No tax line on the invoice."}
                fields["tax_rate"] = {"value": None, "confidence": 1.0, "page": None, "bbox": None,
                                      "source": None, "note": "No tax line on the invoice."}
    all_text = " ".join(w.text for p in pages for w in p.words)
    fields["currency"] = find_currency(all_text)
    for f in REQUIRED:
        if fields[f]["value"] is None:
            fields[f]["note"] = "Required field not found. Left empty on purpose: please type it from the document."
    return {"fields": fields, "line_items": items,
            "pages": [{"number": p.number, "image": p.image_path, "source": p.source,
                       "words": len(p.words), "deskew": round(p.deskew, 2)} for p in pages]}
