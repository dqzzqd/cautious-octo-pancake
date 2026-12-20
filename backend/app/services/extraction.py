from __future__ import annotations

import re

CN_DIGITS = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}

_NUM = r"[0-9一二两三四五六七八九十]+"

NIGHT_WAKE_RE = re.compile(rf"(?:夜醒|热醒|醒来|醒了|醒|起夜)(?:了)?({_NUM})\s*[次回]")
HOT_FLASH_COUNT_RE = re.compile(rf"(?:潮热|发热|燥热|一阵阵热|轰热)(?:了)?({_NUM})\s*[次回]")
ENERGY_RE = re.compile(r"精力(?:很|比较|有点|特别|非常)?(好|不错|一般|差|不好|还行)")
HOT_FLASH_RE = re.compile(r"潮热|发热|燥热|一阵阵热|轰热")
NIGHT_SWEAT_RE = re.compile(r"盗汗|出汗|热醒|湿透")
INSOMNIA_RE = re.compile(r"失眠|睡不着|入睡困难|睡不好|没睡好|睡不踏实|翻来覆去|整夜没睡|一夜没睡|睡得.{0,3}不好")
FATIGUE_RE = re.compile(r"很累|好累|特别累|非常累|太累|累得不行|疲惫|没力气|没劲|提不起劲|使不上劲|乏|疲劳|累")
FATIGUE_HIGH_RE = re.compile(r"很累|好累|特别累|非常累|太累|累得不行|特别疲惫|非常疲惫|浑身没劲")
MOOD_MAP = (
    ("烦躁", re.compile(r"烦躁|烦|不耐烦|发火|脾气.{0,2}(大|急|不好)|火气大")),
    ("焦虑", re.compile(r"焦虑|心慌|心里发慌|发慌|紧张|担心")),
    ("低落", re.compile(r"难过|想哭|心情不好|心情差|低落|委屈|没意思")),
)
SEVERITY_HIGH_RE = re.compile(r"严重|厉害|特别|非常|很|太")
SEVERITY_LOW_RE = re.compile(r"有点|轻微|稍微|一点点")

KNOWN_SYMPTOMS = ["hot_flash", "night_sweats", "insomnia", "night_awakenings", "fatigue", "mood", "energy"]


def cn_to_int(text: str) -> int | None:
    text = text.strip()
    if not text:
        return None
    if text.isdigit():
        return int(text)
    if text == "十":
        return 10
    if "十" in text:
        left, _, right = text.partition("十")
        tens = CN_DIGITS.get(left, 1) if left else 1
        ones = CN_DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    if len(text) == 1 and text in CN_DIGITS:
        return CN_DIGITS[text]
    # 口语区间，如“四五回”“两三回”，取下界
    if all(ch in CN_DIGITS for ch in text):
        return CN_DIGITS[text[0]]
    return None


def extract_symptoms(text: str) -> dict:
    """把一句中文口语抽成结构化症状字段。未出现的字段不猜测。"""
    fields: dict = {}
    confidence: dict[str, float] = {}
    text = (text or "").strip()

    if not text:
        return {
            "fields": {},
            "missing_fields": list(KNOWN_SYMPTOMS),
            "confidence": {},
            "raw_text": text,
            "has_symptoms": False,
        }

    match = NIGHT_WAKE_RE.search(text)
    if match:
        value = cn_to_int(match.group(1))
        if value is not None:
            fields["night_awakenings"] = value
            confidence["night_awakenings"] = 0.85

    match = HOT_FLASH_COUNT_RE.search(text)
    if match:
        value = cn_to_int(match.group(1))
        if value is not None:
            fields["hot_flash_count"] = value
            confidence["hot_flash_count"] = 0.85

    if HOT_FLASH_RE.search(text):
        fields.setdefault("hot_flash", True)
        confidence.setdefault("hot_flash", 0.75)

    if NIGHT_SWEAT_RE.search(text):
        fields["night_sweats"] = True
        confidence["night_sweats"] = 0.75

    if INSOMNIA_RE.search(text):
        fields["insomnia"] = True
        confidence["insomnia"] = 0.8

    if FATIGUE_RE.search(text):
        fields["fatigue"] = "high" if FATIGUE_HIGH_RE.search(text) else "moderate"
        confidence["fatigue"] = 0.75

    for label, pattern in MOOD_MAP:
        if pattern.search(text):
            fields["mood"] = label
            confidence["mood"] = 0.75
            break

    match = ENERGY_RE.search(text)
    if match:
        fields["energy"] = match.group(1)
        confidence["energy"] = 0.8
    elif re.search(r"没劲|没力气|提不起劲|浑身没劲|精力差", text):
        fields["energy"] = "差"
        confidence["energy"] = 0.7

    if "hot_flash" in fields or "hot_flash_count" in fields:
        if SEVERITY_HIGH_RE.search(text):
            fields["hot_flash_severity"] = "high"
        elif SEVERITY_LOW_RE.search(text):
            fields["hot_flash_severity"] = "low"
        else:
            fields["hot_flash_severity"] = "moderate"
        confidence["hot_flash_severity"] = 0.6

    present = set()
    if "hot_flash_count" in fields or "hot_flash" in fields:
        present.add("hot_flash")
    if "night_sweats" in fields:
        present.add("night_sweats")
    if "insomnia" in fields:
        present.add("insomnia")
    if "night_awakenings" in fields:
        present.add("night_awakenings")
    if "fatigue" in fields:
        present.add("fatigue")
    if "mood" in fields:
        present.add("mood")
    if "energy" in fields:
        present.add("energy")

    missing = [s for s in KNOWN_SYMPTOMS if s not in present]
    has_symptoms = bool(present)

    return {
        "fields": fields,
        "missing_fields": missing,
        "confidence": confidence,
        "raw_text": text,
        "has_symptoms": has_symptoms,
    }


def symptom_tags(payload: dict) -> set[str]:
    """把结构化症状字段转换成动作库/知识库使用的标签。"""
    tags: set[str] = set()
    if not payload:
        return tags
    if payload.get("hot_flash") or payload.get("hot_flash_count") or payload.get("hot_flash_severity"):
        tags.add("hot_flash")
    if payload.get("night_sweats"):
        tags.add("night_sweats")
    if payload.get("insomnia") or payload.get("night_awakenings"):
        tags.add("insomnia")
    if payload.get("night_awakenings"):
        tags.add("night_awakenings")
    if payload.get("fatigue") in ("high", "moderate"):
        tags.add("fatigue")
    if payload.get("mood") in ("烦躁", "焦虑", "低落", "紧张"):
        tags.add("mood")
        if payload.get("mood") in ("焦虑", "紧张"):
            tags.add("anxiety")
    if payload.get("energy") in ("差", "不好"):
        tags.add("fatigue")
    return tags


NEGOTIATION_RE = re.compile(r"不适合|太累|不想|没时间|太忙|太热|没空|换一个|不要这个|出不去|不想出门")
NEGOTIATION_TIRED_RE = re.compile(r"太累|很累|没力气|不想动")
NEGOTIATION_TIME_RE = re.compile(r"没时间|太忙|来不及|没空")
NEGOTIATION_HOT_RE = re.compile(r"太热|热死|天气热")
NEGOTIATION_OUTDOOR_RE = re.compile(r"不想出门|不想出去|出不去|不想动")
NEGOTIATION_DISLIKE_RE = re.compile(r"不适合|不喜欢|换一个|不要这个|不想")


def parse_negotiation(text: str) -> dict:
    text = (text or "").strip()
    is_neg = bool(NEGOTIATION_RE.search(text))
    reason = None
    if NEGOTIATION_TIRED_RE.search(text):
        reason = "tired"
    elif NEGOTIATION_TIME_RE.search(text):
        reason = "no_time"
    elif NEGOTIATION_HOT_RE.search(text):
        reason = "too_hot"
    elif NEGOTIATION_OUTDOOR_RE.search(text):
        reason = "outdoor"
    elif NEGOTIATION_DISLIKE_RE.search(text):
        reason = "dislike"
    return {
        "is_negotiation": is_neg,
        "reason": reason,
        "prefer_indoor": bool(NEGOTIATION_OUTDOOR_RE.search(text) or NEGOTIATION_HOT_RE.search(text)),
        "prefer_low_burden": bool(NEGOTIATION_TIRED_RE.search(text)),
    }


CONFIRM_RE = re.compile(r"^(对|是的|确认|没错|好|好的|可以|嗯|正确|记下|就这样)")
FEEDBACK_BETTER_RE = re.compile(r"好一些|好多了|好点了|轻松了|缓过来了|舒服点")
FEEDBACK_WORSE_RE = re.compile(r"更不舒服|更难受|更差了|加重了")
FEEDBACK_SAME_RE = re.compile(r"没变化|差不多|一样|没感觉")


def is_confirmation(text: str) -> bool:
    return bool(CONFIRM_RE.search((text or "").strip()))


def parse_feedback(text: str) -> str | None:
    text = (text or "").strip()
    if FEEDBACK_BETTER_RE.search(text):
        return "better"
    if FEEDBACK_WORSE_RE.search(text):
        return "worse"
    if FEEDBACK_SAME_RE.search(text):
        return "same"
    return None


SELECT_RE = re.compile(r"就这个|选这个|第一个|第二个|第三个|试试这个|就它")


def is_selection(text: str) -> bool:
    return bool(SELECT_RE.search((text or "").strip()))


QUESTION_RE = re.compile(r"怎么办|怎么|如何|为什么|能不能|可不可以|可以吗|该不该|吗[？?]?$|？|\?|吃什么|注意什么")


def is_question(text: str) -> bool:
    return bool(QUESTION_RE.search((text or "").strip()))


MOOD_VALUES = {"平静", "还好", "烦躁", "焦虑", "低落"}
SEVERITY_VALUES = {"low", "moderate", "high"}
ENERGY_VALUES = {"好", "一般", "差"}


def sanitize_fields(raw: dict | None) -> dict:
    """校验 LLM 返回的字段：只允许已知键，类型与枚举不合法的直接丢弃。"""
    out: dict = {}
    if not isinstance(raw, dict):
        return out
    for key in ("night_awakenings", "hot_flash_count"):
        value = raw.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)) and 0 <= value <= 100:
            out[key] = int(value)
    for key in ("hot_flash", "night_sweats", "insomnia"):
        if isinstance(raw.get(key), bool):
            out[key] = bool(raw[key])
    if raw.get("hot_flash_severity") in SEVERITY_VALUES:
        out["hot_flash_severity"] = raw["hot_flash_severity"]
    if raw.get("fatigue") in SEVERITY_VALUES:
        out["fatigue"] = raw["fatigue"]
    if raw.get("mood") in MOOD_VALUES:
        out["mood"] = raw["mood"]
    if raw.get("energy") in ENERGY_VALUES:
        out["energy"] = raw["energy"]
    return out


def _present_symptoms(fields: dict) -> set[str]:
    present = set()
    if fields.get("hot_flash_count") is not None or fields.get("hot_flash"):
        present.add("hot_flash")
    if fields.get("night_sweats"):
        present.add("night_sweats")
    if fields.get("insomnia"):
        present.add("insomnia")
    if fields.get("night_awakenings") is not None:
        present.add("night_awakenings")
    if fields.get("fatigue"):
        present.add("fatigue")
    if fields.get("mood"):
        present.add("mood")
    if fields.get("energy"):
        present.add("energy")
    return present


def merge_llm_fields(rule_result: dict, llm_fields: dict | None) -> dict:
    """规则抽取优先，LLM 结果经校验后只补空缺。"""
    merged = sanitize_fields(llm_fields)
    merged.update(rule_result.get("fields") or {})
    present = _present_symptoms(merged)
    return {
        "fields": merged,
        "missing_fields": [s for s in KNOWN_SYMPTOMS if s not in present],
        "confidence": rule_result.get("confidence") or {},
        "raw_text": rule_result.get("raw_text", ""),
        "has_symptoms": bool(present),
    }
