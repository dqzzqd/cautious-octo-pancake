from app.services.extraction import extract_symptoms, is_confirmation, parse_feedback, parse_negotiation


def test_extract_hot_flash_night_wake():
    result = extract_symptoms("昨晚热醒三次，今天很累，心情有点烦躁")
    fields = result["fields"]
    assert result["has_symptoms"]
    assert fields["night_awakenings"] == 3
    assert fields["night_sweats"] is True
    assert fields["fatigue"] == "high"
    assert fields["mood"] == "烦躁"


def test_extract_empty_has_no_symptoms():
    result = extract_symptoms("")
    assert not result["has_symptoms"]
    assert result["fields"] == {}


def test_parse_negotiation_tired_outdoor():
    result = parse_negotiation("太累了，不想出门")
    assert result["is_negotiation"]
    assert result["reason"] == "tired"
    assert result["prefer_low_burden"]
    assert result["prefer_indoor"]


def test_confirmation_and_feedback():
    assert is_confirmation("对，确认一下")
    assert parse_feedback("好一些了") == "better"
    assert parse_feedback("没变化") == "same"
    assert parse_feedback("更不舒服") == "worse"
