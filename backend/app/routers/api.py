from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_db
from ..models import (
    ActionRecord,
    AgentSession,
    AuditLog,
    ConsentRecord,
    FeedbackEvent,
    HealthDailySummary,
    ModelRun,
    Participant,
    Recommendation,
    SafetyEvent,
    SymptomEvent,
    utcnow,
)
from ..schemas import (
    ActionRecordIn,
    AgentTurnIn,
    AnonymousParticipantIn,
    ConsentIn,
    FeedbackIn,
    HealthSummaryIn,
    ParticipantOut,
    SymptomEventIn,
)
from ..services import agent, doctor_summary, knowledge, state, weekly_report
from ..services.actions import get_action, load_actions
from ..services.llm import get_provider

router = APIRouter(prefix="/api/v1", tags=["api"])

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEMO_PATH = DATA_DIR / "demo.json"


def _source(settings: Settings) -> dict:
    return {
        "rule_version": settings.rule_version,
        "knowledge_version": settings.knowledge_version,
    }


def _ok(data, settings: Settings) -> dict:
    return {"data": data, "error": None, "source": _source(settings)}


def _ensure_participant(db: Session, participant_id: str) -> Participant:
    participant = db.get(Participant, participant_id)
    if participant is None:
        raise HTTPException(status_code=404, detail="participant_not_found")
    return participant


def _event_dict(ev: SymptomEvent) -> dict:
    return {
        "id": ev.id,
        "recorded_at": ev.recorded_at.isoformat() if ev.recorded_at else None,
        "source_type": ev.source_type,
        "source_name": ev.source_name,
        "payload": ev.payload,
        "missing_fields": ev.missing_fields,
        "quality_note": ev.quality_note,
        "raw_text": ev.raw_text,
        "confirmed": ev.confirmed,
    }


@router.post("/participants/anonymous")
def create_participant(
    body: AnonymousParticipantIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    participant = Participant(id=str(uuid.uuid4()), mode=body.mode, is_demo=body.is_demo)
    db.add(participant)
    db.commit()
    db.refresh(participant)
    return _ok(ParticipantOut.model_validate(participant).model_dump(), settings)


@router.get("/participants/{participant_id}")
def get_participant(
    participant_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    participant = _ensure_participant(db, participant_id)
    return _ok(ParticipantOut.model_validate(participant).model_dump(), settings)


@router.post("/participants/{participant_id}/health-summary")
def upsert_health_summary(
    participant_id: str,
    body: HealthSummaryIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    row = (
        db.query(HealthDailySummary)
        .filter_by(
            participant_id=participant_id,
            date=body.date,
            source_type=body.source_type,
            source_name=body.source_name,
        )
        .first()
    )
    if row is None:
        row = HealthDailySummary(
            participant_id=participant_id,
            date=body.date,
            source_type=body.source_type,
            source_name=body.source_name,
            payload=body.payload,
            time_range=body.time_range,
            missing_fields=body.missing_fields,
            quality_note=body.quality_note,
        )
        db.add(row)
    else:
        row.payload = body.payload
        row.time_range = body.time_range
        row.missing_fields = body.missing_fields
        row.quality_note = body.quality_note
        row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return _ok(
        {
            "id": row.id,
            "date": row.date,
            "source_type": row.source_type,
            "source_name": row.source_name,
            "payload": row.payload,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        },
        settings,
    )


@router.get("/participants/{participant_id}/health-summary")
def get_health_summary(
    participant_id: str,
    date: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    summary = state.compute_daily_summary(db, participant_id, date or state.local_today())
    return _ok(summary, settings)


@router.post("/participants/{participant_id}/symptoms")
def create_symptom(
    participant_id: str,
    body: SymptomEventIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    if not body.confirmed:
        raise HTTPException(status_code=400, detail="症状记录必须经用户确认后才能写入")
    event = SymptomEvent(
        participant_id=participant_id,
        recorded_at=body.recorded_at or utcnow(),
        source_type=body.source_type,
        source_name=body.source_name,
        payload=body.payload,
        raw_text=body.raw_text,
        confirmed=True,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return _ok(_event_dict(event), settings)


@router.get("/participants/{participant_id}/symptoms")
def list_symptoms(
    participant_id: str,
    date: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    rows = (
        db.query(SymptomEvent)
        .filter(SymptomEvent.participant_id == participant_id)
        .order_by(SymptomEvent.recorded_at.asc())
        .all()
    )
    if date:
        rows = [r for r in rows if r.recorded_at and r.recorded_at.strftime("%Y-%m-%d") == date]
    return _ok([_event_dict(r) for r in rows], settings)


@router.post("/participants/{participant_id}/agent/turn")
def agent_turn(
    participant_id: str,
    body: AgentTurnIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    try:
        result = agent.run_turn(db, settings, participant_id, body)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _ok(result, settings)


@router.post("/participants/{participant_id}/actions")
def record_action(
    participant_id: str,
    body: ActionRecordIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    if body.status not in ("selected", "completed", "partial", "not_done"):
        raise HTTPException(status_code=400, detail="invalid_action_status")

    rec = db.get(Recommendation, body.recommendation_id) if body.recommendation_id else None
    option = None
    if rec:
        option = next((o for o in rec.options if o["id"] == body.option_id), None)
    if option is None:
        action = get_action(body.option_id)
        if action:
            option = {
                "id": action["id"],
                "title": action["title"],
                "duration_min": action.get("duration_min"),
            }
    if option is None:
        raise HTTPException(status_code=404, detail="action_not_found")

    record = (
        db.query(ActionRecord)
        .filter_by(
            participant_id=participant_id,
            recommendation_id=rec.id if rec else None,
            option_id=option["id"],
            status="selected",
        )
        .order_by(ActionRecord.id.desc())
        .first()
    )
    if record is None:
        record = ActionRecord(
            participant_id=participant_id,
            recommendation_id=rec.id if rec else None,
            option_id=option["id"],
            title=option["title"],
            duration_min=option.get("duration_min"),
            status=body.status,
            started_at=body.started_at,
            completed_at=body.completed_at,
        )
        db.add(record)
    else:
        record.status = body.status
        record.started_at = body.started_at or record.started_at
        record.completed_at = body.completed_at
    if rec:
        rec.selected_option = option
        rec.status = body.status
    db.commit()
    db.refresh(record)
    return _ok(
        {
            "id": record.id,
            "recommendation_id": record.recommendation_id,
            "option_id": record.option_id,
            "title": record.title,
            "status": record.status,
            "created_at": record.created_at.isoformat() if record.created_at else None,
        },
        settings,
    )


@router.post("/participants/{participant_id}/feedback")
def record_feedback(
    participant_id: str,
    body: FeedbackIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    if body.feeling not in ("better", "same", "worse"):
        raise HTTPException(status_code=400, detail="invalid_feeling")
    event = FeedbackEvent(
        participant_id=participant_id,
        recommendation_id=body.recommendation_id,
        action_id=body.action_id,
        feeling=body.feeling,
        note=body.note,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return _ok(
        {
            "id": event.id,
            "feeling": event.feeling,
            "note": event.note,
            "created_at": event.created_at.isoformat() if event.created_at else None,
        },
        settings,
    )


@router.get("/participants/{participant_id}/pending-feedback")
def pending_feedback(
    participant_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    since = datetime.now() - timedelta(days=3)
    actions = (
        db.query(ActionRecord)
        .filter(
            ActionRecord.participant_id == participant_id,
            ActionRecord.status == "completed",
        )
        .order_by(ActionRecord.id.desc())
        .all()
    )
    responded = {
        f.action_id
        for f in db.query(FeedbackEvent)
        .filter(FeedbackEvent.participant_id == participant_id)
        .all()
        if f.action_id
    }
    for action in actions:
        if action.created_at and action.created_at < since:
            continue
        if action.id in responded:
            continue
        return _ok(
            {
                "action": {
                    "id": action.id,
                    "option_id": action.option_id,
                    "title": action.title,
                    "created_at": action.created_at.isoformat() if action.created_at else None,
                }
            },
            settings,
        )
    return _ok({"action": None}, settings)


@router.get("/participants/{participant_id}/timeline")
def timeline(
    participant_id: str,
    days: int = Query(default=7, ge=1, le=30),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    trend = state.weekly_trend(db, participant_id, days)
    symptoms = (
        db.query(SymptomEvent)
        .filter(SymptomEvent.participant_id == participant_id)
        .order_by(SymptomEvent.recorded_at.desc())
        .limit(50)
        .all()
    )
    actions = (
        db.query(ActionRecord)
        .filter(ActionRecord.participant_id == participant_id)
        .order_by(ActionRecord.created_at.desc())
        .limit(50)
        .all()
    )
    return _ok(
        {
            "days": days,
            "trend": trend,
            "symptoms": [_event_dict(s) for s in symptoms],
            "actions": [
                {
                    "id": a.id,
                    "option_id": a.option_id,
                    "title": a.title,
                    "status": a.status,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in actions
            ],
        },
        settings,
    )


@router.post("/participants/{participant_id}/consents")
def grant_consent(
    participant_id: str,
    body: ConsentIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    record = ConsentRecord(participant_id=participant_id, scope=body.scope)
    if not body.granted:
        record.revoked_at = utcnow()
    db.add(record)
    db.commit()
    db.refresh(record)
    return _ok(
        {
            "id": record.id,
            "scope": record.scope,
            "granted_at": record.granted_at.isoformat() if record.granted_at else None,
            "revoked_at": record.revoked_at.isoformat() if record.revoked_at else None,
        },
        settings,
    )


@router.get("/participants/{participant_id}/consents")
def list_consents(
    participant_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    rows = (
        db.query(ConsentRecord)
        .filter(ConsentRecord.participant_id == participant_id)
        .order_by(ConsentRecord.id.desc())
        .all()
    )
    return _ok(
        [
            {
                "id": r.id,
                "scope": r.scope,
                "granted_at": r.granted_at.isoformat() if r.granted_at else None,
                "revoked_at": r.revoked_at.isoformat() if r.revoked_at else None,
            }
            for r in rows
        ],
        settings,
    )


@router.get("/participants/{participant_id}/export")
def export_data(
    participant_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    participant = _ensure_participant(db, participant_id)
    payload = {
        "participant": ParticipantOut.model_validate(participant).model_dump(mode="json"),
        "health": [
            {
                "date": r.date,
                "source_type": r.source_type,
                "source_name": r.source_name,
                "payload": r.payload,
            }
            for r in db.query(HealthDailySummary)
            .filter(HealthDailySummary.participant_id == participant_id)
            .all()
        ],
        "symptoms": [
            _event_dict(s)
            for s in db.query(SymptomEvent)
            .filter(SymptomEvent.participant_id == participant_id)
            .all()
        ],
        "actions": [
            {"id": a.id, "option_id": a.option_id, "title": a.title, "status": a.status}
            for a in db.query(ActionRecord)
            .filter(ActionRecord.participant_id == participant_id)
            .all()
        ],
        "feedback": [
            {"feeling": f.feeling, "note": f.note}
            for f in db.query(FeedbackEvent)
            .filter(FeedbackEvent.participant_id == participant_id)
            .all()
        ],
    }
    return _ok(payload, settings)


@router.delete("/participants/{participant_id}/data")
def delete_data(
    participant_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    counts = {}
    for model in (
        ConsentRecord,
        HealthDailySummary,
        SymptomEvent,
        Recommendation,
        ActionRecord,
        FeedbackEvent,
        SafetyEvent,
        AuditLog,
        ModelRun,
        AgentSession,
    ):
        counts[model.__tablename__] = (
            db.query(model).filter(model.participant_id == participant_id).delete()
        )
    db.commit()
    return _ok({"deleted": counts}, settings)


@router.get("/participants/{participant_id}/doctor-summary")
def get_doctor_summary(
    participant_id: str,
    days: int = Query(default=14, ge=1, le=30),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    data = doctor_summary.build_doctor_summary(db, participant_id, days, settings)
    return _ok(data, settings)


@router.get("/participants/{participant_id}/weekly-report")
def get_weekly_report(
    participant_id: str,
    days: int = Query(default=7, ge=1, le=30),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    data = weekly_report.build_weekly_report(db, participant_id, days, settings)
    return _ok(data, settings)


@router.get("/admin/overview")
def admin_overview(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    counts = {
        "participants": db.query(Participant).count(),
        "health_daily_summary": db.query(HealthDailySummary).count(),
        "symptom_event": db.query(SymptomEvent).count(),
        "recommendation": db.query(Recommendation).count(),
        "user_action": db.query(ActionRecord).count(),
        "feedback_event": db.query(FeedbackEvent).count(),
        "safety_event": db.query(SafetyEvent).count(),
        "model_run": db.query(ModelRun).count(),
    }
    safety = db.query(SafetyEvent).order_by(SafetyEvent.id.desc()).limit(10).all()
    runs = db.query(ModelRun).order_by(ModelRun.id.desc()).limit(10).all()
    return _ok(
        {
            "counts": counts,
            "recent_safety": [
                {
                    "id": s.id,
                    "rule_id": s.rule_id,
                    "severity": s.severity,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                }
                for s in safety
            ],
            "recent_model_runs": [
                {
                    "id": r.id,
                    "provider": r.provider,
                    "model": r.model,
                    "phase": r.phase,
                    "latency_ms": r.latency_ms,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in runs
            ],
            "knowledge_entries": len(knowledge.load_entries()),
            "actions_total": len(load_actions()),
            "llm_provider": get_provider(settings).name,
        },
        settings,
    )


@router.get("/knowledge")
def search_knowledge(
    q: str = Query(default=""),
    k: int = Query(default=3, ge=1, le=10),
    settings: Settings = Depends(get_settings),
):
    entries = knowledge.retrieve(q, k=k)
    return _ok([e.to_dict() for e in entries], settings)


@router.get("/actions")
def list_actions(settings: Settings = Depends(get_settings)):
    return _ok(list(load_actions()), settings)


@router.post("/participants/{participant_id}/demo-seed")
def demo_seed(
    participant_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    _ensure_participant(db, participant_id)
    raw = json.loads(DEMO_PATH.read_text(encoding="utf-8"))
    today = datetime.now().date()
    created = 0
    for item in raw.get("days", []):
        day = (today - timedelta(days=int(item.get("offset", 0)))).isoformat()
        exists = (
            db.query(HealthDailySummary)
            .filter_by(
                participant_id=participant_id,
                date=day,
                source_type=item["source_type"],
                source_name=item["source_name"],
            )
            .first()
        )
        if exists is None:
            db.add(
                HealthDailySummary(
                    participant_id=participant_id,
                    date=day,
                    source_type=item["source_type"],
                    source_name=item["source_name"],
                    payload=item["payload"],
                    quality_note="模拟演示数据，非真实测量",
                )
            )
            created += 1
    db.commit()
    return _ok({"seeded": created, "today": today.isoformat()}, settings)
