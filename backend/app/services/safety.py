from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..config import Settings, get_settings

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RULES_PATH = DATA_DIR / "rules.json"

SEVERITY_RANK = {"crisis": 3, "emergency": 2, "urgent": 1}
SEVERITY_ORDER = ("crisis", "emergency", "urgent")


@dataclass
class SafetyResult:
    triggered: bool
    rule_id: str | None = None
    severity: str | None = None
    title: str | None = None
    message: str | None = None
    matched: str | None = None

    def to_dict(self) -> dict:
        return {
            "triggered": self.triggered,
            "rule_id": self.rule_id,
            "severity": self.severity,
            "title": self.title,
            "message": self.message,
            "matched": self.matched,
        }


@lru_cache
def load_rules() -> dict:
    return json.loads(RULES_PATH.read_text(encoding="utf-8"))


def check_safety(text: str, settings: Settings | None = None) -> SafetyResult:
    """确定性红线检查：必须在任何普通建议之前执行。"""
    if not text or not text.strip():
        return SafetyResult(triggered=False)

    settings = settings or get_settings()
    rules = load_rules().get("rules", [])
    best: tuple[int, dict, str] | None = None

    for rule in rules:
        for pattern in rule.get("patterns", []):
            try:
                match = re.search(pattern, text)
            except re.error:
                continue
            if not match:
                continue
            rank = SEVERITY_RANK.get(rule.get("severity", ""), 0)
            if best is None or rank > best[0]:
                best = (rank, rule, match.group(0))
            break

    if best is None:
        return SafetyResult(triggered=False)

    _, rule, matched = best
    message = rule.get("message", "").format(
        hotline=settings.crisis_hotline,
        emergency=settings.emergency_number,
        police=settings.police_number,
    )
    return SafetyResult(
        triggered=True,
        rule_id=rule.get("id"),
        severity=rule.get("severity"),
        title=rule.get("title"),
        message=message,
        matched=matched,
    )


def highest_severity(results: list[SafetyResult]) -> str | None:
    triggered = [r for r in results if r.triggered and r.severity]
    if not triggered:
        return None
    return max(triggered, key=lambda r: SEVERITY_RANK.get(r.severity or "", 0)).severity
