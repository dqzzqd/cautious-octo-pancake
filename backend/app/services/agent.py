from __future__ import annotations

import re
import uuid

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from ..config import Settings
from ..models import (
    ActionRecord,
    AgentSession,
    AuditLog,
    FeedbackEvent,
    ModelRun,
    Participant,
    Recommendation,
    SafetyEvent,
    SymptomEvent,
)
from ..schemas import AgentTurnIn
from . import knowledge, llm, safety
from .actions import get_action, select_options
from .extraction import (
    extract_symptoms,
    is_confirmation,
    is_question,
    is_selection,
    merge_llm_fields,
    parse_feedback,
    parse_negotiation,
)
from .state import compute_daily_summary, local_today, summary_tags

FATIGUE_LABELS = {"low": "轻微", "moderate": "中等", "high": "明显"}
FORBIDDEN_ADVICE_RE = re.compile(r"确诊|诊断为|你患有|处方|服用.*(片|粒|毫克|mg)|每次.*毫克|每日.*毫克")
EXTRACT_SYSTEM = (
    "你是症状抽取器。把用户的话抽成 JSON，只输出 JSON，不要解释。"
    "可用字段：night_awakenings(整数), hot_flash_count(整数), hot_flash(布尔), "
    "night_sweats(布尔), insomnia(布尔), hot_flash_severity(low/moderate/high), "
    "fatigue(low/moderate/high), mood(平静/还好/烦躁/焦虑/低落), energy(好/一般/差)。"
    "没有提到的字段不要输出。不要诊断。"
    "示例输入：昨晚热醒三次，今天很累。"
    "示例输出：{\"night_awakenings\": 3, \"night_sweats\": true, \"fatigue\": \"high\"}"
)


def _log_model_run(
    db: Session,
    settings: Settings,
    provider: llm.LLMProvider,
    participant_id: str | None,
    phase: str,
    output: dict,
) -> None:
    db.add(
        ModelRun(
            participant_id=participant_id,
            provider=provider.name,
            model=provider.model,
            phase=phase,
            prompt_version=settings.prompt_version,
            output=output,
            latency_ms=provider.last_latency_ms,
        )
    )


def _safe_llm_text(text: str | None) -> str | None:
    if not text:
        return None
    clean = text.strip().replace("**", "").strip()
    if not clean or len(clean) > 600:
        return None
    if FORBIDDEN_ADVICE_RE.search(clean):
        return None
    return clean


def _llm_extract(provider: llm.LLMProvider, text: str) -> dict | None:
    data = provider.complete_json(EXTRACT_SYSTEM, text)
    if not data:
        return None
    fields = data.get("fields") if isinstance(data.get("fields"), dict) else data
    return fields if isinstance(fields, dict) else None


def _audit(db: Session, participant_id: str | None, event: str, detail: dict) -> None:
    db.add(AuditLog(participant_id=participant_id, event=event, detail=detail or {}))


def _update_context(session: AgentSession, **values) -> None:
    # JSON 列不跟踪原地修改，构造新字典并显式标记为已修改
    context = dict(session.context or {})
    context.update(values)
    session.context = context
    flag_modified(session, "context")


def _drop_context(session: AgentSession, *keys: str) -> None:
    context = {k: v for k, v in (session.context or {}).items() if k not in keys}
    session.context = context
    flag_modified(session, "context")


def _get_or_create_session(db: Session, participant_id: str, session_id: str | None) -> AgentSession:
    if session_id:
        session = db.get(AgentSession, session_id)
        if session and session.participant_id == participant_id:
            return session
    session = AgentSession(id=str(uuid.uuid4()), participant_id=participant_id, stage="COLLECT")
    db.add(session)
    db.flush()
    return session


def _write_symptom(
    db: Session,
    participant_id: str,
    fields: dict,
    raw_text: str | None,
    missing_fields: list[str] | None = None,
) -> SymptomEvent:
    payload = {k: v for k, v in (fields or {}).items() if k != "raw_text"}
    event = SymptomEvent(
        participant_id=participant_id,
        payload=payload,
        raw_text=raw_text,
        confirmed=True,
        source_type="user_report",
        source_name="用户自报",
        missing_fields=missing_fields or [],
    )
    db.add(event)
    db.flush()
    return event


def _option_from_action(action: dict) -> dict:
    entry = knowledge.get(action.get("evidence_id", ""))
    return {
        "id": action["id"],
        "title": action["title"],
        "summary": action.get("summary", ""),
        "instructions": action.get("instructions", []),
        "duration_min": action.get("duration_min"),
        "category": action.get("category", ""),
        "burden": action.get("burden", "low"),
        "indoor": bool(action.get("indoor", True)),
        "evidence_id": action.get("evidence_id", ""),
        "evidence_title": entry.title if entry else None,
        "evidence_source": entry.source if entry else None,
        "why": "你选择了这个行动。",
    }


def _record_selected_action(
    db: Session,
    participant_id: str,
    session: AgentSession,
    option: dict,
    recommendation_id: str | None,
) -> ActionRecord:
    rec = db.get(Recommendation, recommendation_id) if recommendation_id else None
    record = ActionRecord(
        participant_id=participant_id,
        recommendation_id=rec.id if rec else None,
        option_id=option["id"],
        title=option["title"],
        duration_min=option.get("duration_min"),
        status="selected",
    )
    db.add(record)
    db.flush()
    if rec:
        rec.status = "selected"
        rec.selected_option = option
    _update_context(session, last_action_id=record.id, last_action_option=option)
    session.stage = "RECORD_ACTION"
    return record


def _confirm_message(extracted: dict) -> str:
    fields = extracted.get("fields", {}) or {}
    parts: list[str] = []
    if fields.get("night_awakenings") is not None:
        parts.append(f"夜醒 {fields['night_awakenings']} 次")
    if fields.get("hot_flash_count") is not None:
        parts.append(f"潮热 {fields['hot_flash_count']} 次")
    elif fields.get("hot_flash"):
        parts.append("有潮热")
    if fields.get("night_sweats"):
        parts.append("有盗汗")
    if fields.get("insomnia"):
        parts.append("睡不好/入睡困难")
    if fields.get("fatigue"):
        parts.append(f"疲劳：{FATIGUE_LABELS.get(fields['fatigue'], fields['fatigue'])}")
    if fields.get("mood"):
        parts.append(f"心情：{fields['mood']}")
    if fields.get("energy"):
        parts.append(f"精力：{fields['energy']}")
    if not parts:
        return "我没太听清，可以再说一次今天哪里不舒服吗？"
    return f"我听到你说「{extracted.get('raw_text', '')}」。我理解的是：{'、'.join(parts)}。这样记录对吗？确认后我再给建议。"


def _response(
    session: AgentSession,
    *,
    message: str,
    settings: Settings,
    provider: llm.LLMProvider,
    mock: bool,
    safety_payload: dict | None = None,
    extracted: dict | None = None,
    needs_confirmation: bool = False,
    state_summary: dict | None = None,
    evidence: list[dict] | None = None,
    options: list[dict] | None = None,
    recommendation_id: str | None = None,
) -> dict:
    return {
        "session_id": session.id,
        "stage": session.stage,
        "message": message,
        "safety": safety_payload or {"triggered": False},
        "extracted": extracted,
        "needs_confirmation": needs_confirmation,
        "state_summary": state_summary,
        "evidence": evidence or [],
        "options": options or [],
        "recommendation_id": recommendation_id,
        "mock": mock,
        "model": provider.model,
        "rule_version": settings.rule_version,
        "knowledge_version": settings.knowledge_version,
    }


def _propose(
    db: Session,
    settings: Settings,
    session: AgentSession,
    participant: Participant,
    text: str,
    provider: llm.LLMProvider,
    mock: bool,
) -> dict:
    summary = compute_daily_summary(db, participant.id, local_today())
    tags = summary_tags(summary) | knowledge.tags_from_text(text)
    fatigue_high = summary["fields"].get("fatigue") == "high"
    prefs = dict(participant.prefs or {})
    excluded = list(session.excluded_option_ids or [])
    evidence = knowledge.retrieve(text or " ".join(tags), tags, k=3)
    options = select_options(tags, prefs, excluded, fatigue_high=fatigue_high)

    _update_context(session, last_tags=sorted(tags), last_fatigue_high=fatigue_high)
    session.stage = "PROPOSE_ACTIONS"

    if not options:
        db.commit()
        return _response(
            session,
            message="目前没有找到有依据、又适合你当前状态的行动建议。可以先记录症状，或咨询专业人员。",
            settings=settings,
            provider=provider,
            mock=mock,
            state_summary=summary,
            evidence=[e.to_dict() for e in evidence],
        )

    rec = Recommendation(
        id=str(uuid.uuid4()),
        participant_id=participant.id,
        session_id=session.id,
        options=options,
        evidence_ids=[e.id for e in evidence],
        rule_version=settings.rule_version,
    )
    db.add(rec)
    db.flush()
    _update_context(session, last_recommendation_id=rec.id, last_options=options)

    observations = "；".join(summary["observations"][:2])
    options_text = "；".join(
        f"{i + 1}. {o['title']}（{o['duration_min']} 分钟）" for i, o in enumerate(options)
    )
    message = (
        f"我看了今天的记录：{observations}。今天可以先选一件小事：{options_text}。"
        "不适合的话直接告诉我，我换一个。"
    )
    rewritten_text = None
    if not mock:
        raw_text = provider.complete_text(
            "你是更年期健康陪伴助手。用温和、口语化的中文，根据给出的一天记录和可选项，写 2 到 3 句鼓励的话，"
            "并让用户从选项里挑一个。禁止诊断、药物或剂量建议，不要新增选项，不要使用 markdown 符号。",
            f"今日观察：{observations}\n可选项：{options_text}",
        )
        rewritten_text = _safe_llm_text(raw_text)
        if rewritten_text:
            message = rewritten_text

    _log_model_run(
        db,
        settings,
        provider,
        participant.id,
        "propose",
        {"options": [o["id"] for o in options], "rewritten": bool(rewritten_text)},
    )
    _audit(db, participant.id, "actions_proposed", {"options": [o["id"] for o in options]})
    db.commit()
    return _response(
        session,
        message=message,
        settings=settings,
        provider=provider,
        mock=mock,
        state_summary=summary,
        evidence=[e.to_dict() for e in evidence],
        options=options,
        recommendation_id=rec.id,
    )


def run_turn(db: Session, settings: Settings, participant_id: str, req: AgentTurnIn) -> dict:
    participant = db.get(Participant, participant_id)
    if participant is None:
        raise KeyError("participant_not_found")

    session = _get_or_create_session(db, participant_id, req.session_id)
    text = (req.text or "").strip()
    provider = llm.get_provider(settings)
    mock = isinstance(provider, llm.MockLLMProvider)

    # 1. 红线永远最先执行
    sa = safety.check_safety(text, settings) if text else safety.SafetyResult(triggered=False)
    if sa.triggered:
        db.add(
            SafetyEvent(
                participant_id=participant_id,
                rule_id=sa.rule_id,
                severity=sa.severity,
                input_text=text,
                message=sa.message,
            )
        )
        session.stage = "SAFETY"
        _update_context(session, last_safety=sa.to_dict())
        _audit(db, participant_id, "safety_triggered", sa.to_dict())
        db.commit()
        return _response(
            session,
            message=sa.message or "",
            settings=settings,
            provider=provider,
            mock=mock,
            safety_payload=sa.to_dict(),
        )

    # 2. 用户显式确认结构化症状
    if req.confirm_symptoms is not None:
        raw = session.context.get("pending_text") or text or "（用户确认）"
        _write_symptom(db, participant_id, req.confirm_symptoms, raw)
        _drop_context(session, "pending_extraction", "pending_text")
        session.stage = "UNDERSTAND_STATE"
        return _propose(db, settings, session, participant, raw, provider, mock)

    # 3. 用户选择行动
    if req.selected_action_id:
        rec_id = session.context.get("last_recommendation_id")
        rec = db.get(Recommendation, rec_id) if rec_id else None
        option = None
        if rec:
            option = next((o for o in rec.options if o["id"] == req.selected_action_id), None)
        if option is None:
            action = get_action(req.selected_action_id)
            if action:
                option = _option_from_action(action)
        if option is None:
            db.commit()
            return _response(
                session,
                message="没有找到这个行动选项，请重新选择。",
                settings=settings,
                provider=provider,
                mock=mock,
            )
        _record_selected_action(db, participant_id, session, option, rec_id)
        db.commit()
        return _response(
            session,
            message=f"好，今天试试「{option['title']}」。做完后告诉我：好一些、没变化，还是更不舒服。",
            settings=settings,
            provider=provider,
            mock=mock,
            options=[option],
            recommendation_id=rec_id,
        )

    # 4. 用户反馈感受
    feeling = req.feedback or parse_feedback(text)
    if feeling in ("better", "same", "worse"):
        rec_id = session.context.get("last_recommendation_id")
        action_id = session.context.get("last_action_id")
        db.add(
            FeedbackEvent(
                participant_id=participant_id,
                recommendation_id=rec_id,
                action_id=action_id,
                feeling=feeling,
                note=req.feedback_note or text,
            )
        )
        if action_id:
            record = db.get(ActionRecord, action_id)
            if record:
                record.status = "completed"
        if rec_id:
            rec = db.get(Recommendation, rec_id)
            if rec:
                rec.status = "completed"
        session.stage = "UPDATE_PROFILE"
        db.commit()
        if feeling == "better":
            message = "听到好一些了，很好。今天可以就到这里，不用再安排新任务。"
        elif feeling == "same":
            message = "谢谢你告诉我。效果不明显也没关系，可以换个更轻松的方式，或者今天先休息。"
        else:
            message = (
                "更不舒服的话，请先停下来休息。如果出现胸痛、呼吸困难、晕厥等情况请及时就医；"
                "需要的话我可以帮你换一个更轻的选项。"
            )
        return _response(session, message=message, settings=settings, provider=provider, mock=mock)

    # 5. 拒绝/协商：当场换选项
    neg = parse_negotiation(text)
    if neg["is_negotiation"] and session.stage in ("PROPOSE_ACTIONS", "NEGOTIATE"):
        session.rejected_count = (session.rejected_count or 0) + 1
        last_options = session.context.get("last_options") or []
        excluded = list(session.excluded_option_ids or [])
        for option in last_options:
            if option.get("id") and option["id"] not in excluded:
                excluded.append(option["id"])
        session.excluded_option_ids = excluded

        prefs = dict(participant.prefs or {})
        if neg["prefer_indoor"]:
            prefs["prefer_indoor"] = True
        if neg["prefer_low_burden"]:
            prefs["prefer_low_burden"] = True
        participant.prefs = prefs

        if session.rejected_count >= 2:
            session.stage = "NEGOTIATE"
            db.commit()
            return _response(
                session,
                message="没关系，今天可以先不安排。你已经记录下了状态，这本身就是一件有用的事。",
                settings=settings,
                provider=provider,
                mock=mock,
            )

        tags = set(session.context.get("last_tags") or [])
        fatigue_high = bool(session.context.get("last_fatigue_high"))
        options = select_options(tags, prefs, excluded, fatigue_high=fatigue_high)
        if not options:
            session.stage = "NEGOTIATE"
            db.commit()
            return _response(
                session,
                message="我换了一圈，今天没有更合适的了。今天就先不安排，好好休息。",
                settings=settings,
                provider=provider,
                mock=mock,
            )

        rec = Recommendation(
            id=str(uuid.uuid4()),
            participant_id=participant_id,
            session_id=session.id,
            options=options,
            evidence_ids=[o["evidence_id"] for o in options if o.get("evidence_id")],
            rule_version=settings.rule_version,
        )
        db.add(rec)
        db.flush()
        _update_context(session, last_recommendation_id=rec.id, last_options=options)
        session.stage = "PROPOSE_ACTIONS"
        db.commit()
        options_text = "；".join(f"{o['title']}（{o['duration_min']} 分钟）" for o in options)
        return _response(
            session,
            message=f"明白，换几个更合适的：{options_text}。",
            settings=settings,
            provider=provider,
            mock=mock,
            options=options,
            recommendation_id=rec.id,
        )

    # 6. 确认待确认的抽取结果
    pending = session.context.get("pending_extraction")
    if pending and session.stage == "COLLECT" and is_confirmation(text):
        raw = pending.get("raw_text") or text
        _write_symptom(db, participant_id, pending.get("fields") or {}, raw)
        _drop_context(session, "pending_extraction", "pending_text")
        session.stage = "UNDERSTAND_STATE"
        return _propose(db, settings, session, participant, raw, provider, mock)

    # 7. 用自然语言选第一个/第二个
    if session.stage == "PROPOSE_ACTIONS" and is_selection(text):
        options = session.context.get("last_options") or []
        if options:
            index = 0
            if "第二" in text:
                index = 1
            elif "第三" in text:
                index = 2
            option = options[min(index, len(options) - 1)]
            rec_id = session.context.get("last_recommendation_id")
            _record_selected_action(db, participant_id, session, option, rec_id)
            db.commit()
            return _response(
                session,
                message=f"好，今天试试「{option['title']}」。做完后告诉我感受。",
                settings=settings,
                provider=provider,
                mock=mock,
                options=[option],
                recommendation_id=rec_id,
            )

    # 8. 口语 → 结构化症状，要求确认
    if text:
        extracted = extract_symptoms(text)
        if not mock:
            llm_fields = _llm_extract(provider, text)
            if llm_fields:
                extracted = merge_llm_fields(extracted, llm_fields)
            _log_model_run(
                db,
                settings,
                provider,
                participant_id,
                "extract",
                {"fields": extracted.get("fields", {})},
            )
        if (
            is_question(text)
            and extracted["fields"].get("night_awakenings") is None
            and extracted["fields"].get("hot_flash_count") is None
        ):
            # 问“潮热怎么办”这类问题不该被当成症状上报
            extracted["has_symptoms"] = False
        if extracted["has_symptoms"]:
            _update_context(session, pending_extraction=extracted, pending_text=text)
            session.stage = "COLLECT"
            _audit(db, participant_id, "symptom_extracted", {"fields": extracted["fields"]})
            db.commit()
            return _response(
                session,
                message=_confirm_message(extracted),
                settings=settings,
                provider=provider,
                mock=mock,
                extracted=extracted,
                needs_confirmation=True,
            )

    # 9. 其他问题：仅从知识库作答，查不到就不编
    if is_confirmation(text) and not pending:
        db.commit()
        return _response(
            session,
            message="好的。你可以直接说说今天哪里不舒服，我来帮你记录。",
            settings=settings,
            provider=provider,
            mock=mock,
        )

    evidence = knowledge.retrieve(text, k=3) if text else []
    session.stage = "UNDERSTAND_STATE"
    db.commit()
    if evidence:
        top = evidence[0]
        message = (
            f"我找到一条可能有帮助的信息：{top.title}——{top.content}"
            f"（来源：{top.source}）。这只是信息参考，不能替代医生诊断。"
        )
        if not mock:
            material = "\n".join(
                f"[{e.id}] {e.title}：{e.content}（来源：{e.source}）" for e in evidence
            )
            raw_answer = provider.complete_text(
                "你是更年期健康陪伴助手。用温和、口语化的中文回答，像一位耐心的朋友。"
                "只用提供的资料，不要编造；先说一句共情的话，再给 2 到 3 条具体可做的建议；不超过 150 字；"
                "不要使用 markdown 符号（如 **、#、-）。"
                "禁止诊断、处方、药物剂量；资料不足时直接说不知道并建议咨询专业人员。",
                f"用户问题：{text}\n资料：\n{material}",
            )
            safe_answer = _safe_llm_text(raw_answer)
            if safe_answer:
                message = safe_answer
            _log_model_run(
                db,
                settings,
                provider,
                participant_id,
                "answer",
                {"used_evidence": [e.id for e in evidence]},
            )
        return _response(
            session,
            message=message,
            settings=settings,
            provider=provider,
            mock=mock,
            evidence=[e.to_dict() for e in evidence],
        )
    return _response(
        session,
        message="我目前没有找到有依据的建议，建议咨询专业人员或医生。",
        settings=settings,
        provider=provider,
        mock=mock,
    )
