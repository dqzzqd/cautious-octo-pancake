from app.services.actions import select_options


def test_hot_flash_returns_options_with_evidence():
    options = select_options({"hot_flash"}, {}, [])
    assert 1 <= len(options) <= 3
    assert all(option["evidence_id"] for option in options)
    assert options[0]["id"] in {"A01", "A02"}


def test_no_symptoms_no_options():
    assert select_options(set(), {}, []) == []


def test_prefer_indoor_and_low_burden():
    options = select_options(
        {"fatigue", "mood"}, {"prefer_indoor": True, "prefer_low_burden": True}, []
    )
    assert options
    assert all(option["indoor"] for option in options[:2])


def test_excluded_are_removed():
    first = select_options({"hot_flash"}, {}, [])
    excluded = [o["id"] for o in first]
    second = select_options({"hot_flash"}, {}, excluded)
    assert all(o["id"] not in excluded for o in second)
