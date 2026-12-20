from datetime import date

from app.db import configure, get_db
from app.models import HealthDailySummary, SymptomEvent
from app.services.state import compute_daily_summary


def _session(tmp_path):
    configure(f"sqlite:///{tmp_path / 'state.db'}")
    return next(get_db())


def test_device_preferred_over_phone(tmp_path):
    db = _session(tmp_path)
    today = date.today().isoformat()
    db.add(
        HealthDailySummary(
            participant_id="p1",
            date=today,
            source_type="phone_estimate",
            source_name="手机计步",
            payload={"steps": 3000, "sleep_hours": 7.0},
        )
    )
    db.add(
        HealthDailySummary(
            participant_id="p1",
            date=today,
            source_type="device_measurement",
            source_name="手环",
            payload={"steps": 5000, "resting_hr": 70},
        )
    )
    db.commit()
    summary = compute_daily_summary(db, "p1", today)
    assert summary["fields"]["steps"] == 5000
    assert summary["fields"]["sleep_hours"] == 7.0
    assert summary["fields"]["resting_hr"] == 70
    assert "hot_flash_count" in summary["missing_fields"]
    db.close()


def test_symptom_events_merge(tmp_path):
    db = _session(tmp_path)
    today = date.today().isoformat()
    db.add(SymptomEvent(participant_id="p1", payload={"hot_flash_count": 2}, raw_text="a"))
    db.add(SymptomEvent(participant_id="p1", payload={"hot_flash_count": 3, "night_awakenings": 2}, raw_text="b"))
    db.commit()
    summary = compute_daily_summary(db, "p1", today)
    assert summary["fields"]["hot_flash_count"] == 5
    assert summary["fields"]["night_awakenings"] == 2
    assert summary["has_data"] is True
    db.close()
