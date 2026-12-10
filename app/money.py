"""Money helpers. All money math uses Decimal, never float."""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
ZERO = Decimal("0")

_CURRENCY_NOISE = re.compile(r"(?i)\b(usd|eur|gbp|cad|aud)\b|[$€£\s]")


def parse_money(text) -> Decimal | None:
    """Parse '1,234.50', '$1,234.50', 'USD 99', '(12.00)' or '1.234,50'. Returns None if not money."""
    if text is None:
        return None
    if isinstance(text, Decimal):
        return text
    if isinstance(text, (int, float)):
        return Decimal(str(text))
    s = _CURRENCY_NOISE.sub("", str(text)).strip()
    if not s:
        return None
    negative = s.startswith("(") and s.endswith(")") or s.startswith("-")
    s = s.strip("()-")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+,\d{2}", s):  # European 1.234,56
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d+,\d{2}", s):  # 12,50
        s = s.replace(",", ".")
    else:
        if not re.fullmatch(r"\d{1,3}(,\d{3})*(\.\d+)?|\d+(\.\d+)?", s):
            return None
        s = s.replace(",", "")
    try:
        value = Decimal(s)
    except InvalidOperation:
        return None
    return -value if negative else value


def parse_qty(text) -> Decimal | None:
    if text is None:
        return None
    s = str(text).strip().replace(",", "")
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        return None
    return Decimal(s)


def q(value: Decimal) -> Decimal:
    """Round to cents, half up (the way invoices are usually printed)."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def money_equal(a: Decimal, b: Decimal, tolerance: Decimal = CENT) -> bool:
    return abs(q(a) - q(b)) <= tolerance


def fmt(value: Decimal | None) -> str:
    if value is None:
        return ""
    return f"{q(value):,.2f}"


def plain(value: Decimal | None) -> str:
    """Machine format for storage and CSV: 1234.50"""
    if value is None:
        return ""
    return f"{q(value):.2f}"
