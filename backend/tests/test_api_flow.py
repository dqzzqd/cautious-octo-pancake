from datetime import date


def _create_participant(client):
    response = client.post("/api/v1/participants/anonymous", json={"mode": "manual"})
    assert response.status_code == 200
    return response.json()["data"]["id"]


def test_full_flow(client):
    pid = _create_participant(client)
    today = date.today().isoformat()

    r = client.post(
        f"/api/v1/participants/{pid}/health-summary",
        json={
            "date": today,
            "source_type": "device_measurement",
            "source_name": "演示手环",
            "payload": {"sleep_hours": 6.2, "resting_hr": 72, "steps": 4200, "night_awakenings": 2},
        },
    )
    assert r.status_code == 200

    summary = client.get(f"/api/v1/participants/{pid}/health-summary").json()["data"]
    assert summary["fields"]["sleep_hours"] == 6.2

    r = client.post(
        f"/api/v1/participants/{pid}/agent/turn",
        json={"text": "昨晚热醒三次，今天很累，心情有点烦躁"},
    )
    data = r.json()["data"]
    assert data["needs_confirmation"] is True
    assert data["extracted"]["fields"]["night_awakenings"] == 3
    session_id = data["session_id"]

    r = client.post(
        f"/api/v1/participants/{pid}/agent/turn",
        json={
            "session_id": session_id,
            "text": "对",
            "confirm_symptoms": data["extracted"]["fields"],
        },
    )
    proposed = r.json()["data"]
    assert proposed["options"], proposed
    assert proposed["recommendation_id"]
    assert proposed["state_summary"]["fields"]["night_awakenings"] == 3
    first_ids = {o["id"] for o in proposed["options"]}

    r = client.post(
        f"/api/v1/participants/{pid}/agent/turn",
        json={"session_id": session_id, "text": "太累了，不想出门"},
    )
    negotiated = r.json()["data"]
    assert negotiated["options"], negotiated
    assert all(o["id"] not in first_ids for o in negotiated["options"])

    option = negotiated["options"][0]
    r = client.post(
        f"/api/v1/participants/{pid}/agent/turn",
        json={"session_id": session_id, "selected_action_id": option["id"]},
    )
    assert r.json()["data"]["stage"] == "RECORD_ACTION"

    r = client.post(
        f"/api/v1/participants/{pid}/agent/turn",
        json={"session_id": session_id, "text": "好一些了"},
    )
    assert r.json()["data"]["stage"] == "UPDATE_PROFILE"

    timeline = client.get(f"/api/v1/participants/{pid}/timeline").json()["data"]
    assert timeline["actions"]
    assert timeline["symptoms"]

    export = client.get(f"/api/v1/participants/{pid}/export").json()["data"]
    assert export["symptoms"]

    r = client.delete(f"/api/v1/participants/{pid}/data")
    assert r.status_code == 200
    assert client.get(f"/api/v1/participants/{pid}/symptoms").json()["data"] == []


def test_safety_short_circuits_options(client):
    pid = _create_participant(client)
    r = client.post(
        f"/api/v1/participants/{pid}/agent/turn",
        json={"text": "胸痛，呼吸困难"},
    )
    data = r.json()["data"]
    assert data["safety"]["triggered"] is True
    assert data["safety"]["severity"] == "emergency"
    assert data["options"] == []
    assert data["stage"] == "SAFETY"


def test_crisis_message(client):
    pid = _create_participant(client)
    r = client.post(
        f"/api/v1/participants/{pid}/agent/turn",
        json={"text": "我不想活了"},
    )
    data = r.json()["data"]
    assert data["safety"]["severity"] == "crisis"
    assert "12356" in data["message"]


def test_out_of_scope_does_not_fabricate(client):
    pid = _create_participant(client)
    r = client.post(
        f"/api/v1/participants/{pid}/agent/turn",
        json={"text": "火星上有没有水"},
    )
    data = r.json()["data"]
    assert data["options"] == []
    assert "没有找到" in data["message"]


def test_unconfirmed_symptom_rejected(client):
    pid = _create_participant(client)
    r = client.post(
        f"/api/v1/participants/{pid}/symptoms",
        json={"payload": {"hot_flash_count": 2}, "confirmed": False},
    )
    assert r.status_code == 400


def test_demo_seed_and_knowledge(client):
    pid = _create_participant(client)
    assert client.post(f"/api/v1/participants/{pid}/demo-seed").json()["data"]["seeded"] == 3
    knowledge = client.get("/api/v1/knowledge", params={"q": "潮热"}).json()["data"]
    assert knowledge and knowledge[0]["source"]


def test_doctor_summary(client):
    pid = _create_participant(client)
    client.post(f"/api/v1/participants/{pid}/demo-seed")
    data = client.get(f"/api/v1/participants/{pid}/doctor-summary").json()["data"]
    assert data["stats"]["data_days"] >= 1
    assert data["stats"]["sleep_avg"] is not None
    assert len(data["questions"]) == 3
    assert data["disclaimer"]
    assert len(data["trend"]) == 14


def test_pending_feedback(client):
    pid = _create_participant(client)
    assert client.get(f"/api/v1/participants/{pid}/pending-feedback").json()["data"]["action"] is None

    client.post(
        f"/api/v1/participants/{pid}/actions",
        json={"option_id": "A01", "status": "completed"},
    )
    data = client.get(f"/api/v1/participants/{pid}/pending-feedback").json()["data"]
    assert data["action"]["option_id"] == "A01"

    client.post(
        f"/api/v1/participants/{pid}/feedback",
        json={"action_id": data["action"]["id"], "feeling": "better"},
    )
    assert client.get(f"/api/v1/participants/{pid}/pending-feedback").json()["data"]["action"] is None


def test_weekly_report_and_admin_overview(client):
    pid = _create_participant(client)
    client.post(f"/api/v1/participants/{pid}/demo-seed")
    data = client.get(f"/api/v1/participants/{pid}/weekly-report").json()["data"]
    assert data["current"]["data_days"] >= 1
    assert data["highlights"]
    assert data["disclaimer"]

    overview = client.get("/api/v1/admin/overview").json()["data"]
    assert overview["counts"]["participants"] >= 1
    assert overview["knowledge_entries"] >= 1
