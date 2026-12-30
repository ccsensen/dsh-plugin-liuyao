from __future__ import annotations

from liuyao.assets import load_json

from copy import deepcopy
from datetime import date, datetime
import re
from typing import Any

from .errors import QueryError

_USE_FIELDS = {
    "consultation", "scene", "event_focus", "focus_basis",
    "proxy_relation_class", "proxy_subject_focus",
}
_ROLE_FIELDS = _USE_FIELDS - {"consultation", "scene"}


# 项目层的分占取法。只指定事项角色，具体爻位、可用性仍由原盘协议裁决。
_FOCUS_BASIS = load_json("annotations/focus-basis.json")
_FOCUS_RULES = {
    "teacher": ("relationship_communication", "应", _FOCUS_BASIS["teacher"]),
    "teaching": ("task_completion", "父", _FOCUS_BASIS["teaching"]),
    "counterparty": ("relationship_communication", "应", _FOCUS_BASIS["counterparty"]),
    "payment": ("payment_trade", "妻", _FOCUS_BASIS["payment"]),
    "job_offer": ("job_application", "官", _FOCUS_BASIS["job_offer"]),
    "document": ("task_completion", "父", _FOCUS_BASIS["document"]),
}
_USE_ANALYSES = ("use_candidates", "strength_factors", "timing_candidates")


def _invalid_focus(message):
    raise QueryError(message, code="INVALID_INPUT", status=422)


def has_matter_focus(target: Any) -> bool:
    # Only null and the empty string mean omitted. False, 0 and containers must be validated.
    return target is not None and target != ""


def resolve_focus(context: dict, target: str) -> dict:
    """主体身份和事项角色独立，不用代占对象的六亲替代事项。"""
    if not isinstance(target, str) or target not in _FOCUS_RULES:
        _invalid_focus("请明确本次关注的单一事项，不能合并人物和事项取用")
    scene, role, basis = _FOCUS_RULES[target]
    if context.get("consultation") not in ("self", "proxy"):
        _invalid_focus("取用前须明确自占或代占")
    if context["consultation"] == "proxy":
        relation = context.get("proxy_relation_class")
        if not isinstance(relation, str) or not relation.strip():
            _invalid_focus("代占须先说明人物关系")
        if relation == "other_explicit" and not (context.get("proxy_subject_focus") and context.get("focus_basis")):
            _invalid_focus("代占须先说明人物关系，另指定代占主体时须给出角色和依据")
    if context.get("scene") not in (None, scene) or context.get("event_focus") not in (None, role):
        _invalid_focus(f"关注项 {target} 与场景或用神冲突，请核对 {scene} 和「{role}」")
    original = context.get("focus_basis")
    if original is not None and not isinstance(original, str):
        _invalid_focus("取用依据须为文字")
    return {**context, "scene": scene, "event_focus": role,
            "focus_basis": f"{original}。{basis}" if original else basis}


def apply_matter_focus(arguments: dict) -> tuple[dict, dict | None]:
    """在发送供应商前消费 MCP 扩展参数，多个分析项共享同一取用。"""
    params = arguments.get("parameters")
    if not isinstance(params, dict) or "focus_target" not in params:
        return arguments, None
    params = {key: deepcopy(value) for key, value in params.items()}
    target = params.pop("focus_target")
    if not has_matter_focus(target):
        return {**arguments, "parameters": params}, None
    analyses = arguments.get("analyses")
    if not isinstance(analyses, list):
        _invalid_focus("请提供要执行的分析项列表")
    names = [key for key in _USE_ANALYSES if key in analyses]
    if any(key in params and key not in names for key in _USE_ANALYSES):
        _invalid_focus("请将取用条件放在本次请求的分析项内")
    if not names:
        _invalid_focus("请在取用、旺衰或应期分析中指定关注项")
    shared = None
    for key in names:
        block = params.setdefault(key, {})
        if not isinstance(block, dict):
            _invalid_focus("分析参数须为对象")
        raw = block.get("use_context")
        if "use_context" not in block:
            continue
        if not isinstance(raw, dict):
            _invalid_focus("取用条件须为对象")
        if "professional" in raw and "inquiry" in raw:
            _invalid_focus("请只提供一组问事对象和事项")
        prof = raw.get("professional", raw.get("inquiry", {}))
        roles = raw.setdefault("roles", {})
        if not isinstance(prof, dict) or not isinstance(roles, dict):
            _invalid_focus("请分别提供问事对象和事项角色")
        subject = prof.get("subject", {})
        scene = prof.setdefault("scene_details", {})
        if not isinstance(subject, dict) or not isinstance(scene, dict):
            _invalid_focus("问事对象和场景须为对象")
        if not prof.get("subject") and not prof.get("consultation"):
            _invalid_focus("请在 professional.subject 指定自占或代占")
        if (any(k in roles and k in prof and roles[k] != prof[k] for k in _ROLE_FIELDS)
                or ("scene" in prof and "scene" in scene and prof["scene"] != scene["scene"])
                or ("consultation" in prof and "consultation" in subject
                    and prof["consultation"] != subject["consultation"])):
            _invalid_focus("重复填写的问事对象、场景或角色有冲突")
        values = {k: roles.get(k, prof.get(k)) for k in _ROLE_FIELDS}
        resolved = resolve_focus({
            **values, "consultation": subject.get("consultation", prof.get("consultation")),
            "scene": scene.get("scene", prof.get("scene")),
        }, target)
        scene["scene"] = resolved["scene"]
        roles.update(event_focus=resolved["event_focus"], focus_basis=resolved["focus_basis"])
        if shared is not None:
            prev = shared.get("professional") or shared.get("inquiry")
            if (subject != prev.get("subject", {}) or prof.get("consultation") != prev.get("consultation")
                    or roles != shared["roles"]):
                _invalid_focus("各分析项的问事对象或取用依据不一致")
        else:
            shared = raw
    if shared is None:
        _invalid_focus("缺少取用条件，请先说明问事对象")
    for key in names:
        params[key].setdefault("use_context", deepcopy(shared))
    if "frontend" in params:
        frontend = params["frontend"]
        if not isinstance(frontend, dict) or "useContext" in frontend:
            _invalid_focus("已指定关注项，请勿另行覆盖页面取用")
    decision = {"focus_target": target, **_use_context(params, include_timing=True)}
    return {**arguments, "parameters": params}, decision


def _default_use_context(value: dict[str, Any] | None) -> dict[str, Any]:
    result = {key: value[key] for key in _USE_FIELDS if isinstance(value, dict) and key in value}
    if result.get("consultation") != "self":
        return result
    focus = result.get("event_focus") or "世"
    result["event_focus"] = focus
    if not result.get("focus_basis"):
        if focus == "世":
            result["focus_basis"] = "本人自占，未指定其他事项角色时，以世爻作为默认事项焦点。"
        else:
            result["focus_basis"] = f"本次问题明确指定以「{focus}」作为事项角色。"
    return result


def _timing_event_condition(
    parameters: dict[str, Any], question: str, target_time: dict[str, Any],
) -> str | None:
    timing = _timing_block(parameters)
    context = timing.get("use_context")
    professional = context.get("professional") if isinstance(context, dict) else None
    condition = timing.get("event_condition")
    if not condition and isinstance(professional, dict):
        condition = professional.get("event_condition")
    if isinstance(condition, str) and condition:
        return condition
    if target_time.get("kind") in {"date", "range"}:
        return question
    return None


def frontend_parameters_from_record(body: dict[str, Any]) -> dict[str, Any]:
    target_time = body.get("target_time") or {"kind": "unbounded"}
    return {
        "question": {
            "text": body["question"],
            "source": body.get("source") or "standalone",
        },
        "targetTime": target_time,
        "useContext": _default_use_context(body.get("use_context")),
        "timingEventCondition": body.get("timing_event_condition") or _timing_event_condition(
            {}, body["question"], target_time,
        ),
        "includeEvolution": True,
        "includeTiming": True,
        "includeBasis": True,
    }


def _use_context(parameters: dict[str, Any], *, include_timing=False) -> dict[str, Any]:
    for name in (_USE_ANALYSES if include_timing else _USE_ANALYSES[:2]):
        raw = (parameters.get(name) or {}).get("use_context")
        if not isinstance(raw, dict):
            continue
        if not raw.get("professional") and not raw.get("inquiry"):
            return _default_use_context(raw)
        professional = raw.get("professional") or raw.get("inquiry") or {}
        roles = raw.get("roles") or {}
        result = {}
        subject = professional.get("subject") or {}
        consultation = subject.get("consultation") or professional.get("consultation")
        if consultation:
            result["consultation"] = consultation
        scene = (professional.get("scene_details") or {}).get("scene") or professional.get("scene")
        if scene:
            result["scene"] = scene
        for key in _ROLE_FIELDS:
            value = roles.get(key, professional.get(key))
            if value is not None:
                result[key] = value
        return _default_use_context(result)
    return {}


_ANNOTATED_DAY = re.compile(
    r"^(?:(?:今天|明天|后天|後天)\s*)?"
    r"(?:[（(]\s*([0-9]{4}-[0-9]{2}-[0-9]{2})\s*[）)]|([0-9]{4}-[0-9]{2}-[0-9]{2}))"
)
_ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _question_target(question: str, timezone: str) -> dict[str, Any] | None:
    match = _ANNOTATED_DAY.match(question.strip())
    if match is None or len(_ISO_DAY.findall(question)) != 1:
        return None
    value = match.group(1) or match.group(2)
    try:
        date.fromisoformat(value)
    except ValueError:
        return None
    return {"kind": "date", "date": value, "timezone": timezone}


def _timing_block(parameters):
    """页面投影只读取能识别的值。原参数仍由原引擎校验，公告类照常忽略应期块。"""
    block = parameters.get("timing_candidates")
    return block if isinstance(block, dict) else {}


def _target_time(
    parameters: dict[str, Any], chart: dict[str, Any], question: str,
) -> dict[str, Any]:
    if parameters.get("targetTime"):
        return parameters["targetTime"]
    timing = _timing_block(parameters)
    if timing.get("targetTime"):
        return timing["targetTime"]
    actual = chart.get("actual_input") or {}
    timezone = timing.get("window_timezone") or actual.get("timezone") or "Asia/Shanghai"
    annotated = _question_target(question, timezone)
    if annotated is not None:
        return annotated
    end = timing.get("window_end")
    if isinstance(end, str) and end:
        start = timing.get("window_start") or actual.get("effective_datetime")
        if not isinstance(start, str):
            return {"kind": "unbounded"}
        return {
            "kind": "range",
            "startDate": start[:10],
            "endDate": end[:10],
            "timezone": timezone,
        }
    return {"kind": "unbounded"}


def append_frontend_analysis(
    arguments: dict[str, Any], *, question: str, source: str, chart: dict[str, Any],
    focus_decision: dict[str, Any] | None = None,
) -> dict[str, Any]:
    analyses = list(arguments.get("analyses") or [])
    if "frontend" not in analyses:
        analyses.append("frontend")
    parameters = dict(arguments.get("parameters") or {})
    provided = parameters.get("frontend") or {}
    target_time = _target_time(parameters, chart, question)
    frontend = {
        "question": {"text": question, "source": source},
        "targetTime": target_time,
        **provided,
        "useContext": _default_use_context(focus_decision or provided.get("useContext") or _use_context(parameters)),
        "timingEventCondition": provided.get("timingEventCondition") or _timing_event_condition(
            parameters, question, target_time,
        ),
        "includeEvolution": True,
        "includeTiming": True,
        "includeBasis": True,
    }
    return {
        **arguments,
        "analyses": analyses,
        "parameters": {**parameters, "frontend": frontend},
    }


def legacy_frontend_view(frontend: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(frontend)
    customer = result.get("customerReading")
    if isinstance(customer, dict):
        customer.pop("timingConclusion", None)
    basis = result.get("basis")
    if isinstance(basis, dict):
        basis.pop("completeCitationIds", None)
        snapshot = basis.get("snapshot")
        if isinstance(snapshot, dict):
            snapshot.pop("citation_presentation_version", None)
    return result


def validate_dialogue_timing(arguments: dict, context: dict) -> dict | None:
    """核对明确声明的事件和期限。缺少任一项的旧请求仍由原引擎处理。"""
    timing = context.get("timing") or {}
    analyses = arguments.get("analyses")
    if (not isinstance(analyses, list) or "timing_candidates" not in analyses
            or timing.get("schedule_type") == "official_release"):
        return None
    params = arguments.get("parameters") or {}
    block = params.get("timing_candidates") if isinstance(params, dict) else None
    if not isinstance(block, dict):
        return None
    use = block.get("use_context") or {}
    prof = use.get("professional") if isinstance(use, dict) else None
    prof = prof if isinstance(prof, dict) else {}
    event = block.get("event_condition") or prof.get("event_condition")
    deadline = block.get("window_end") or prof.get("window_end")
    if not event or not deadline:
        return None
    target = params.get("focus_target")

    def unbound(reason):
        # 旧分析允许只查诊断信息。仅在明确要求分占时报告该分占条件的冲突。
        if has_matter_focus(target):
            _invalid_focus(reason)
        return None

    if not isinstance(event, str) or not event.strip() or event.strip() in {
            "求职", "工作", "事业", "财运", "合同", "文书", "通知", "应期", "结果"}:
        return unbound("请填写 parameters.timing_candidates.event_condition，明确可核实的单一事件")
    front = params.get("frontend") or {}
    if not isinstance(front, dict) or any(v and v != event for v in (
            prof.get("event_condition"), front.get("timingEventCondition"))):
        return unbound("同一次应期分析的事件条件必须一致")
    if target == "job_offer" and re.search("通知书|书面通知|录用通知|签署合同", event):
        _invalid_focus("收到文书请单独使用 document 和 task_completion，确认录用用 job_offer")
    if target == "document" and event.strip() in ("录用", "确认录用", "面试通过", "获得职位"):
        _invalid_focus("确认录用请使用 job_offer 和 job_application，收到文书另行分析")
    try:
        end = datetime.fromisoformat(deadline)
        if not end.tzinfo or (prof.get("window_end") and end != datetime.fromisoformat(prof["window_end"])):
            raise ValueError
        stated = timing.get("stated_timeframe")
        if stated and end != datetime.fromisoformat(stated["end"]):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return unbound("请填写与问句期限一致且带时区的 parameters.timing_candidates.window_end")
    return {"event_condition": event, "window_end": deadline}
