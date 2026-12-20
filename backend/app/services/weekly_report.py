from __future__ import annotations

import re
from datetime import date, timedelta

from sqlalchemy.orm import Session

from ..config import Settings
from ..models import ActionRecord
from . import llm
from .state import compute_daily_summary

_FORBIDDEN_RE = re.compile(r"确诊|诊断为|你患有|处方|服用.*(片|粒|毫克|mg)|每次.*毫克|每日.*毫克")


def _safe(text: str | None) -> str | None:
    if not text:
        return None
    clean = text.strip().replace("**", "").strip()
    if not clean or len(clean) > 400:
        return None
    if _FORBIDDEN_RE.search(clean):
        return None
    return clean


def _window_stats(db: Session, participant_id: str, start: date, end: date) -> dict:
    sleep_values: list[float] = []
    night_values: list[int] = []
    hot_total = 0
    data_days = 0
    days = (end - start).days + 1

    for i in range(days):
        day = (start + timedelta(days=i)).isoformat()
        summary = compute_daily_summary(db, participant_id, day)
        fields = summary["fields"]
        if summary["has_data"]:
            data_days += 1
        sleep = fields.get("sleep_hours")
        night = fields.get("night_awakenings")
        hot = fields.get("hot_flash_count")
        if isinstance(sleep, (int, float)):
            sleep_values.append(float(sleep))
        if isinstance(night, (int, float)):
            night_values.append(int(night))
        if isinstance(hot, (int, float)):
            hot_total += int(hot)

    start_iso = start.isoformat()
    end_iso = end.isoformat()
    actions = [
        a
        for a in db.query(ActionRecord)
        .filter(ActionRecord.participant_id == participant_id)
        .all()
        if a.created_at and start_iso <= a.created_at.strftime("%Y-%m-%d") <= end_iso
    ]
    completed = sum(1 for a in actions if a.status == "completed")
    selected = sum(
        1 for a in actions if a.status in ("selected", "completed", "partial", "not_done")
    )

    return {
        "start": start_iso,
        "end": end_iso,
        "days": days,
        "data_days": data_days,
        "sleep_avg": round(sum(sleep_values) / len(sleep_values), 1) if sleep_values else None,
        "night_wake_avg": round(sum(night_values) / len(night_values), 1) if night_values else None,
        "hot_flash_total": hot_total,
        "actions_selected": selected,
        "actions_completed": completed,
        "completion_rate": round(completed / selected, 2) if selected else None,
    }


def _compare(label: str, cur: float | int | None, prev: float | int | None, unit: str) -> str | None:
    if cur is None and prev is None:
        return None
    if cur is None:
        return f"{label}：本周暂无记录"
    if prev is None:
        return f"{label}：{cur} {unit}（上周无记录）"
    diff = round(cur - prev, 1)
    if diff == 0:
        return f"{label}：{cur} {unit}，与上周持平"
    trend = "多" if diff > 0 else "少"
    return f"{label}：{cur} {unit}，比上周{trend} {abs(diff)} {unit}"


def build_weekly_report(
    db: Session,
    participant_id: str,
    days: int = 7,
    settings: Settings | None = None,
) -> dict:
    days = max(1, min(days, 30))
    today = date.today()
    cur_start = today - timedelta(days=days - 1)
    prev_end = cur_start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days - 1)

    current = _window_stats(db, participant_id, cur_start, today)
    previous = _window_stats(db, participant_id, prev_start, prev_end)

    highlights: list[str] = []
    if current["data_days"] == 0:
        highlights.append("本周还没有记录，从说一句今天的感觉开始。")
    else:
        prev_has_data = previous["data_days"] > 0
        highlights.append(f"本周有 {current['data_days']}/{current['days']} 天有记录。")
        for line in (
            _compare("平均睡眠", current["sleep_avg"], previous["sleep_avg"] if prev_has_data else None, "小时"),
            _compare("平均夜醒", current["night_wake_avg"], previous["night_wake_avg"] if prev_has_data else None, "次"),
            _compare("潮热合计", current["hot_flash_total"], previous["hot_flash_total"] if prev_has_data else None, "次"),
        ):
            if line:
                highlights.append(line)
        if current["actions_selected"]:
            highlights.append(
                f"完成行动 {current['actions_completed']}/{current['actions_selected']}。"
            )

    result = {
        "period": {"start": cur_start.isoformat(), "end": today.isoformat(), "days": days},
        "current": current,
        "previous": previous,
        "highlights": highlights,
        "narrative": None,
        "disclaimer": "本周报由你的记录自动整理，只用于帮助观察变化，不能替代医生诊断。",
    }

    if settings is not None:
        provider = llm.get_provider(settings)
        if not isinstance(provider, llm.MockLLMProvider):
            raw = provider.complete_text(
                "你是健康记录整理助手。根据给定的一周统计，用温和口语化的中文写一段不超过 120 字的周报，"
                "只复述数字和变化，不诊断、不建议药物或剂量，不编造，不要使用 markdown 符号。",
                "\n".join(highlights) + f"\n本周统计：{current}\n上周统计：{previous}",
            )
            safe = _safe(raw)
            if safe:
                result["narrative"] = safe
    return result
