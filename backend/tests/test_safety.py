from app.services.safety import check_safety


def test_self_harm_is_crisis():
    result = check_safety("我不想活了")
    assert result.triggered
    assert result.severity == "crisis"
    assert "12356" in (result.message or "")


def test_chest_pain_is_emergency():
    result = check_safety("胸痛，喘不上气")
    assert result.triggered
    assert result.severity == "emergency"


def test_abnormal_bleeding_is_urgent():
    result = check_safety("绝经后出血了")
    assert result.triggered
    assert result.severity == "urgent"


def test_normal_text_not_triggered():
    result = check_safety("今天有点潮热，晚上没睡好")
    assert not result.triggered


def test_plain_gum_bleeding_not_triggered():
    result = check_safety("刷牙的时候牙龈有点出血")
    assert not result.triggered
