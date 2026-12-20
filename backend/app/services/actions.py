from __future__ import annotations

import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from . import knowledge

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ACTIONS_PATH = DATA_DIR / "actions.json"

SYMPTOM_LABELS = {
    "hot_flash": "潮热",
    "night_sweats": "盗汗",
    "insomnia": "睡眠",
    "night_awakenings": "夜醒",
    "fatigue": "疲劳",
    "mood": "情绪",
    "anxiety": "焦虑",
    "bone": "骨骼",
    "communication": "沟通",
}


@lru_cache
def load_actions() -> tuple[dict, ...]:
    raw = json.loads(ACTIONS_PATH.read_text(encoding="utf-8"))
    return tuple(raw.get("actions", []))


def get_action(action_id: str) -> dict | None:
    for action in load_actions():
        if action["id"] == action_id:
            return action
    return None


def time_bucket(now: datetime | None = None) -> str:
    hour = (now or datetime.now()).hour
    if 5 <= hour < 11:
        return "morning"
    if 11 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 21:
        return "evening"
    return "bedtime"


def select_options(
    symptoms: set[str],
    prefs: dict | None = None,
    excluded: list[str] | None = None,
    now: datetime | None = None,
    limit: int = 3,
    fatigue_high: bool = False,
) -> list[dict]:
    """按症状匹配、时段、负担和偏好排序，返回 2–3 个选项。没有匹配就不给建议。"""
    if not symptoms:
        return []

    prefs = prefs or {}
    excluded_set = set(excluded or [])
    bucket = time_bucket(now)
    liked = set(prefs.get("liked_categories") or [])
    scored: list[tuple[float, dict]] = []

    for action in load_actions():
        if action["id"] in excluded_set:
            continue
        action_symptoms = set(action.get("symptoms") or [])
        if not (action_symptoms & symptoms):
            continue
        blocked = set(action.get("not_suitable_if") or [])
        if blocked & symptoms:
            continue
        if fatigue_high and "fatigue_high" in blocked:
            continue

        score = len(action_symptoms & symptoms) * 3.0
        if "any" in action.get("time_of_day", []) or bucket in action.get("time_of_day", []):
            score += 1.0
        if action.get("burden") == "low":
            score += 1.0
        elif action.get("burden") == "medium" and prefs.get("prefer_low_burden"):
            score -= 1.0
        if prefs.get("prefer_low_burden") and action.get("burden") == "low":
            score += 2.0
        if prefs.get("prefer_indoor") and action.get("indoor"):
            score += 2.0
        if action.get("category") in liked:
            score += 1.0

        matched = sorted(action_symptoms & symptoms)
        label = SYMPTOM_LABELS.get(matched[0], "当前状态") if matched else "当前状态"
        minutes = action.get("duration_min") or 2
        where = "室内" if action.get("indoor", True) else "户外"
        entry = knowledge.get(action.get("evidence_id", ""))
        scored.append(
            (
                score,
                {
                    "id": action["id"],
                    "title": action["title"],
                    "summary": action.get("summary", ""),
                    "instructions": action.get("instructions", []),
                    "duration_min": minutes,
                    "category": action.get("category", ""),
                    "burden": action.get("burden", "low"),
                    "indoor": bool(action.get("indoor", True)),
                    "evidence_id": action.get("evidence_id", ""),
                    "evidence_title": entry.title if entry else None,
                    "evidence_source": entry.source if entry else None,
                    "why": f"你记录了{label}，这个方法约 {minutes} 分钟，{where}就能做。",
                },
            )
        )

    scored.sort(key=lambda item: (-item[0], item[1]["id"]))
    return [option for _, option in scored[:limit]]
