from __future__ import annotations

import re
from datetime import date, timedelta

from sqlalchemy.orm import Session

from ..config import Settings
from ..models import ActionRecord, SymptomEvent
from . import llm
from .state import compute_daily_summary

QUESTIONS = [
    "我最近的潮热、夜醒和情绪变化，是否与更年期有关？需要做哪些检查？",
    "目前的情况是否适合激素治疗或其他药物治疗？有哪些风险和替代方案？",
    "我需要多久复诊一次？出现哪些情况需要提前就医？",
]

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


def _material(stats: dict, trend: list[dict], symptoms: list[dict]) -> str:
    lines = [f"统计：{stats}"]
    daily = "；".join(
        f"{t['date']} 睡眠{t['sleep_hours']}h 夜醒{t['night_awakenings']} 潮热{t['hot_flash_count']}"
        for t in trend
        if t.get("has_data")
    )
    lines.append("每日：" + (daily or "无"))
    notes = "；".join(str(s.get("raw_text") or "") for s in symptoms[:10])
    lines.append("自述：" + (notes or "无"))
    return "\n".join(lines)


def build_doctor_summary(
    db: Session,
    participant_id: str,
    days: int = 14,
    settings: Settings | None = None,
) -> dict:
    days = max(1, min(days, 30))
    today = date.today()
    start_day = today - timedelta(days=days - 1)

    trend: list[dict] = []
    sleep_values: list[float] = []
    night_values: list[int] = []
    hot_total = 0
    data_days = 0

    for i in range(days - 1, -1, -1):
        day = (today - timedelta(days=i)).isoformat()
        summary = compute_daily_summary(db, participant_id, day)
        fields = summary["fields"]
        sleep = fields.get("sleep_hours")
        night = fields.get("night_awakenings")
        hot = fields.get("hot_flash_count")
        if summary["has_data"]:
            data_days += 1
        if isinstance(sleep, (int, float)):
            sleep_values.append(float(sleep))
        if isinstance(night, (int, float)):
            night_values.append(int(night))
        if isinstance(hot, (int, float)):
            hot_total += int(hot)
        trend.append(
            {
                "date": day,
                "sleep_hours": sleep,
                "night_awakenings": night,
                "hot_flash_count": hot,
                "fatigue": fields.get("fatigue"),
                "mood": fields.get("mood"),
                "has_data": summary["has_data"],
            }
        )

    symptom_rows = (
        db.query(SymptomEvent)
        .filter(
            SymptomEvent.participant_id == participant_id,
            SymptomEvent.confirmed.is_(True),
        )
        .order_by(SymptomEvent.recorded_at.asc())
        .all()
    )
    start_iso = start_day.isoformat()
    recent_symptoms = [
        {
            "recorded_at": r.recorded_at.isoformat() if r.recorded_at else None,
            "payload": r.payload,
            "raw_text": r.raw_text,
        }
        for r in symptom_rows
        if r.recorded_at and r.recorded_at.strftime("%Y-%m-%d") >= start_iso
    ]

    action_rows = (
        db.query(ActionRecord)
        .filter(ActionRecord.participant_id == participant_id)
        .order_by(ActionRecord.created_at.asc())
        .all()
    )
    recent_actions = [
        {
            "title": a.title,
            "status": a.status,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in action_rows
        if a.created_at and a.created_at.strftime("%Y-%m-%d") >= start_iso
    ]
    completed = sum(1 for a in recent_actions if a["status"] == "completed")
    selected = sum(
        1 for a in recent_actions if a["status"] in ("selected", "completed", "partial", "not_done")
    )

    stats = {
        "total_days": days,
        "data_days": data_days,
        "sleep_avg": round(sum(sleep_values) / len(sleep_values), 1) if sleep_values else None,
        "night_wake_avg": round(sum(night_values) / len(night_values), 1) if night_values else None,
        "hot_flash_total": hot_total,
        "actions_selected": selected,
        "actions_completed": completed,
        "completion_rate": round(completed / selected, 2) if selected else None,
    }

    result = {
        "period": {"start": start_day.isoformat(), "end": today.isoformat(), "days": days},
        "stats": stats,
        "trend": trend,
        "symptoms": recent_symptoms,
        "actions": recent_actions,
        "questions": list(QUESTIONS),
        "narrative": None,
        "disclaimer": "本摘要由你的记录自动整理，仅供就诊时参考，不能替代医生诊断或用药建议。",
    }

    if settings is not None:
        provider = llm.get_provider(settings)
        if not isinstance(provider, llm.MockLLMProvider):
            raw = provider.complete_text(
                "你是健康记录整理助手。根据给定记录写一段不超过 150 字的中文就诊前摘要，"
                "只复述记录中的客观事实，不诊断、不建议药物或剂量，不编造，不要使用 markdown 符号。",
                _material(stats, trend, recent_symptoms),
            )
            safe = _safe(raw)
            if safe:
                result["narrative"] = safe
    return result
