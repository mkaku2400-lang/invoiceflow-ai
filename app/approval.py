"""Approval rules by amount."""
from __future__ import annotations

from decimal import Decimal

from .money import fmt


def required_approvers(total: Decimal | None, s: dict) -> list[str]:
    if total is None:
        return [s["approver_1"]]
    if total <= Decimal(s["auto_approve_limit"]):
        return []
    if total <= Decimal(s["two_level_limit"]):
        return [s["approver_1"]]
    return [s["approver_1"], s["approver_2"]]


def rule_text(total: Decimal | None, s: dict) -> str:
    a, b = Decimal(s["auto_approve_limit"]), Decimal(s["two_level_limit"])
    if total is None:
        return "Total unknown: manual approval required."
    if total <= a:
        return f"Up to {fmt(a)}: auto-approved when the PO matches and every check passes."
    if total <= b:
        return f"{fmt(a)} to {fmt(b)}: {s['approver_1']} approval."
    return f"Over {fmt(b)}: {s['approver_1']} and then {s['approver_2']}."
