from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.orm import Session

from ..models import HealthDailySummary, SymptomEvent

SOURCE_PRIORITY = {
    "device_measurement": 0,
    "phone_estimate": 1,
    "user_report": 2,
    "simulated_demo": 3,
    "rule_engine": 4,
    "llm_generated": 5,
}

METRIC_KEYS = [
    "sleep_hours",
    "sleep_start",
    "sleep_end",
    "night_awakenings",
    "resting_hr",
    "steps",
    "active_minutes",
    "active_kcal",
    "hot_flash_count",
    "hot_flash_severity",
    "night_sweats",
    "insomnia",
    "fatigue",
    "mood",
    "energy",
]


def local_today() -> str:
    return date.today().isoformat()


def _row_priority(row: HealthDailySummary) -> int:
    return SOURCE_PRIORITY.get(row.source_type, 9)


def compute_daily_summary(db: Session, participant_id: str, day: str | None = None) -> dict:
    day = day or local_today()
    health_rows = (
        db.query(HealthDailySummary)
        .filter(
            HealthDailySummary.participant_id == participant_id,
            HealthDailySummary.date == day,
        )
        .all()
    )
    health_rows.sort(key=_row_priority)

    merged: dict = {}
    metric_source: dict = {}
    for key in METRIC_KEYS:
        for row in health_rows:
            value = (row.payload or {}).get(key)
            if value is not None and value != "":
                merged[key] = value
                metric_source[key] = {
                    "source_type": row.source_type,
                    "source_name": row.source_name,
                }
                break

    symptom_rows = (
        db.query(SymptomEvent)
        .filter(
            SymptomEvent.participant_id == participant_id,
            SymptomEvent.confirmed.is_(True),
        )
        .order_by(SymptomEvent.recorded_at.asc())
        .all()
    )
    day_rows = [
        r for r in symptom_rows if r.recorded_at and r.recorded_at.strftime("%Y-%m-%d") == day
    ]

    hot_counts: list[int] = []
    night_wakes: list[int] = []
    night_sweats = None
    insomnia = None
    fatigue = None
    mood = None
    energy = None
    hot_severity = None
    for ev in day_rows:
        payload = ev.payload or {}
        if isinstance(payload.get("hot_flash_count"), (int, float)):
            hot_counts.append(int(payload["hot_flash_count"]))
        if isinstance(payload.get("night_awakenings"), (int, float)):
            night_wakes.append(int(payload["night_awakenings"]))
        if payload.get("night_sweats") is True:
            night_sweats = True
        if payload.get("insomnia") is True:
            insomnia = True
        if payload.get("fatigue"):
            fatigue = payload["fatigue"]
        if payload.get("mood"):
            mood = payload["mood"]
        if payload.get("energy"):
            energy = payload["energy"]
        if payload.get("hot_flash_severity"):
            hot_severity = payload["hot_flash_severity"]

    user_source = {"source_type": "user_report", "source_name": "用户自报"}
    if hot_counts:
        merged["hot_flash_count"] = sum(hot_counts)
        metric_source["hot_flash_count"] = user_source
    if night_wakes:
        merged["night_awakenings"] = max(night_wakes)
        metric_source["night_awakenings"] = user_source
    if night_sweats is not None:
        merged["night_sweats"] = night_sweats
        metric_source["night_sweats"] = user_source
    if insomnia is not None:
        merged["insomnia"] = insomnia
    if fatigue is not None:
        merged["fatigue"] = fatigue
        metric_source["fatigue"] = user_source
    if mood is not None:
        merged["mood"] = mood
        metric_source["mood"] = user_source
    if energy is not None:
        merged["energy"] = energy
    if hot_severity is not None:
        merged["hot_flash_severity"] = hot_severity

    sources = [
        {
            "source_type": row.source_type,
            "source_name": row.source_name,
            "time_range": row.time_range,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            "missing_fields": row.missing_fields or [],
            "quality_note": row.quality_note,
        }
        for row in health_rows
    ]
    if day_rows:
        sources.append(
            {
                "source_type": "user_report",
                "source_name": "用户自报",
                "time_range": None,
                "updated_at": day_rows[-1].created_at.isoformat() if day_rows[-1].created_at else None,
                "missing_fields": [],
                "quality_note": f"共 {len(day_rows)} 条已确认记录",
            }
        )

    missing = [key for key in METRIC_KEYS if merged.get(key) is None]

    observations: list[str] = []
    if merged.get("sleep_hours") is not None:
        observations.append(f"昨晚睡眠约 {merged['sleep_hours']} 小时")
    if merged.get("night_awakenings") is not None:
        observations.append(f"记录到夜醒 {merged['night_awakenings']} 次")
    if merged.get("hot_flash_count") is not None:
        observations.append(f"今天记录到潮热 {merged['hot_flash_count']} 次")
    if merged.get("fatigue"):
        mapping = {"low": "轻微", "moderate": "中等", "high": "明显"}
        observations.append(f"疲劳程度：{mapping.get(merged['fatigue'], merged['fatigue'])}")
    if merged.get("mood"):
        observations.append(f"心情：{merged['mood']}")
    if not observations:
        observations.append("今天还没有记录，先说说现在最不舒服的一点")

    if not health_rows and not day_rows:
        quality = "missing"
    elif len(missing) > len(METRIC_KEYS) // 2:
        quality = "partial"
    else:
        quality = "ok"

    return {
        "date": day,
        "fields": merged,
        "metric_source": metric_source,
        "sources": sources,
        "missing_fields": missing,
        "observations": observations[:3],
        "quality": quality,
        "has_data": bool(health_rows or day_rows),
    }


def summary_tags(summary: dict) -> set[str]:
    fields = summary.get("fields", {}) or {}
    tags: set[str] = set()
    if fields.get("hot_flash_count") is not None or fields.get("hot_flash_severity"):
        tags.add("hot_flash")
    if fields.get("night_sweats"):
        tags.add("night_sweats")
    night_wakes = fields.get("night_awakenings")
    if fields.get("insomnia") or (isinstance(night_wakes, (int, float)) and night_wakes >= 1):
        tags.add("insomnia")
        tags.add("night_awakenings")
    if fields.get("fatigue") in ("moderate", "high"):
        tags.add("fatigue")
    if fields.get("mood") in ("烦躁", "焦虑", "低落", "紧张"):
        tags.add("mood")
    if fields.get("mood") in ("焦虑", "紧张"):
        tags.add("anxiety")
    if fields.get("energy") in ("差", "不好"):
        tags.add("fatigue")
    return tags


def weekly_trend(db: Session, participant_id: str, days: int = 7) -> list[dict]:
    today = date.today()
    out: list[dict] = []
    for i in range(days - 1, -1, -1):
        day = (today - timedelta(days=i)).isoformat()
        summary = compute_daily_summary(db, participant_id, day)
        fields = summary["fields"]
        out.append(
            {
                "date": day,
                "sleep_hours": fields.get("sleep_hours"),
                "night_awakenings": fields.get("night_awakenings"),
                "hot_flash_count": fields.get("hot_flash_count"),
                "fatigue": fields.get("fatigue"),
                "mood": fields.get("mood"),
                "steps": fields.get("steps"),
                "resting_hr": fields.get("resting_hr"),
                "has_data": summary["has_data"],
            }
        )
    return out
