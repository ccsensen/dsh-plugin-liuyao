"""Versioned stateless calculate/analyze contract for Liuyao."""

from __future__ import annotations

from liuyao.assets import load_json
from . import calendar_input as host_time

import hashlib
import json
import re
from copy import deepcopy
from datetime import datetime as _calendar_datetime
from .calendar_boundaries import boundary_policy as _calendar_boundary_policy
from typing import Any, cast

from . import __version__
from .adapters import cast_liuyao
from .liuyao_coin_cast import (
    manual_line_trace,
    replay_server_three_coins,
    sample_server_three_coins,
)
from .liuyao_frontend import FrontendContext, project_frontend
from .liuyao_plate import FrozenPlateError
from .liuyao_professional_context import ProfessionalTimingInquiry, ProfessionalUseInquiry
from .liuyao_question_models import Inquiry
from .liuyao_tools import (
    hexagram_from_chart,
    line_relations_from_chart,
    strength_factors_from_chart,
    timing_candidates_from_chart,
    use_candidates_from_chart,
)
from .liuyao_use_protocol import UseProtocolContext
from .timeutils import DEFAULT_TIMEZONE

SCHEMA_VERSION = "liuyao_portable_chart_v1"
ADAPTER_VERSION = "liuyao_stateless_adapter_v1"
SUPPORTED_ENGINE = ("ichingshifa", "3.1.9")
SUPPORTED_RULE_VERSIONS = {
    "ruleset": "liuyao_core_only_v1",
    "layout": "liuyao_najia_primary_palace_v2",
    "calendar": "hko_2024_2028_lichun_jie_month_v1",
    "casting_trace": "liuyao_casting_trace_v1",
    "chart_contract": "liuyao_chart_contract_v2",
}
RULESET = "liuyao_core_only_v1"
DAY_BOUNDARY = "zi_chu_23_v1"
SUPPORTED_ANALYSES = (
    "hexagram",
    "line_relations",
    "use_candidates",
    "strength_factors",
    "timing_candidates",
    "frontend",
)
CONTEXT_ANALYSES = {"use_candidates", "strength_factors", "timing_candidates"}
REQUIRED_CHART_FIELDS = (
    "日期",
    "爻值",
    "动爻",
    "本卦",
    "之卦",
    "静态卦盘",
    "动变对应",
    "基础关系事实",
    "高级关系事实",
    "能力契约",
)
HASH_FIELDS = (
    "system",
    "schema_version",
    "engine",
    "rules",
    "actual_input",
    "chart",
    "calculation_trace",
    "boundary_status",
    "sources",
)
FORBIDDEN_KEYS = {
    "user_id",
    "session_id",
    "request_id",
    "case_id",
    "cast_id",
    "database",
    "database_path",
    "data_consent",
    "consent",
    "question",
    "question_text",
    "outcome_criterion",
    "observation_deadline",
    "recording_mode",
    "report_id",
    "parent_report_id",
}
BOUNDARY_STATUSES = {
    "supported",
    "not_applicable",
    "evidence_missing",
    "rule_conflict",
    "unsupported",
}
_EXPLICIT_OFFSET = re.compile(r"(?:[Zz]|[+-]\d{2}:?\d{2})$")


class StatelessContractError(ValueError):
    def __init__(self, code: str, message: str, *, detail: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


def _canonical_json(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def _digest(portable: dict[str, Any]) -> str:
    payload = {field: portable.get(field) for field in HASH_FIELDS}
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _error(capability: str, exc: StatelessContractError) -> dict[str, Any]:
    error: dict[str, Any] = {"code": exc.code, "message": exc.message}
    if exc.detail:
        error["detail"] = exc.detail
    return {
        "ok": False,
        "system": "liuyao",
        "capability": capability,
        "schema_version": SCHEMA_VERSION,
        "error": error,
    }


def error_envelope(capability: str, exc: Exception) -> dict[str, Any]:
    if isinstance(exc, StatelessContractError):
        return _error(capability, exc)
    code = getattr(exc, "code", "INVALID_INPUT")
    allowed = {
        "INVALID_INPUT",
        "PORTABLE_CHART_INCOMPLETE",
        "PORTABLE_CHART_TAMPERED",
        "SCHEMA_VERSION_UNSUPPORTED",
        "RULESET_VERSION_UNSUPPORTED",
        "ANALYSIS_NOT_APPLICABLE",
        "EVIDENCE_MISSING",
        "RULE_CONFLICT",
        "UNSUPPORTED",
    }
    if code not in allowed:
        code = "INVALID_INPUT"
    message = getattr(exc, "message", str(exc))
    return _error(capability, StatelessContractError(code, message))


def _walk_forbidden(value: object, path: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else key
            if key in FORBIDDEN_KEYS:
                found.append(child_path)
            found.extend(_walk_forbidden(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(_walk_forbidden(child, f"{path}[{index}]"))
    return found


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict) or not value:
        raise StatelessContractError("PORTABLE_CHART_INCOMPLETE", f"便携盘缺少完整字段：{key}")
    return cast(dict[str, Any], value)


def validate_portable_chart(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise StatelessContractError("INVALID_INPUT", "portable_chart 必须是对象")
    if value.get("system") != "liuyao":
        raise StatelessContractError("INVALID_INPUT", "便携盘体系不是 liuyao")
    if value.get("schema_version") != SCHEMA_VERSION:
        raise StatelessContractError("SCHEMA_VERSION_UNSUPPORTED", "不支持该便携盘版本")
    missing = [key for key in (*HASH_FIELDS, "chart_sha256") if key not in value]
    if missing:
        raise StatelessContractError(
            "PORTABLE_CHART_INCOMPLETE", "便携盘缺少字段：" + ", ".join(missing)
        )
    engine = _mapping(value, "engine")
    rules = _mapping(value, "rules")
    actual = _mapping(value, "actual_input")
    chart = _mapping(value, "chart")
    for key in ("name", "version", "adapter_version"):
        if engine.get(key) in (None, ""):
            raise StatelessContractError("PORTABLE_CHART_INCOMPLETE", f"engine.{key} 缺失")
    if rules.get("ruleset") != RULESET:
        raise StatelessContractError("RULESET_VERSION_UNSUPPORTED", "不支持该六爻规则集")
    if not isinstance(rules.get("versions"), dict) or not rules["versions"]:
        raise StatelessContractError("PORTABLE_CHART_INCOMPLETE", "rules.versions 缺失")
    for key in ("effective_datetime", "timezone", "mode", "day_boundary"):
        if actual.get(key) in (None, ""):
            raise StatelessContractError("PORTABLE_CHART_INCOMPLETE", f"actual_input.{key} 缺失")
    basis = actual.get("casting_basis")
    if (
        not isinstance(basis, dict)
        or basis.get("kind") in (None, "")
        or not isinstance(basis.get("line_values"), list)
    ):
        raise StatelessContractError("PORTABLE_CHART_INCOMPLETE", "actual_input.casting_basis 缺失")
    for key in REQUIRED_CHART_FIELDS:
        if key not in chart or chart[key] is None:
            raise StatelessContractError("PORTABLE_CHART_INCOMPLETE", f"chart.{key} 缺失")
    if not isinstance(value.get("calculation_trace"), list) or not value["calculation_trace"]:
        raise StatelessContractError("PORTABLE_CHART_INCOMPLETE", "calculation_trace 缺失")
    boundaries, sources = value.get("boundary_status"), value.get("sources")
    if not isinstance(boundaries, list) or not boundaries:
        raise StatelessContractError("PORTABLE_CHART_INCOMPLETE", "boundary_status 缺失")
    if not isinstance(sources, list) or not sources:
        raise StatelessContractError("PORTABLE_CHART_INCOMPLETE", "sources 缺失")
    for index, item in enumerate(boundaries):
        if not isinstance(item, dict) or any(
            item.get(k) in (None, "") for k in ("code", "status", "detail")
        ):
            raise StatelessContractError(
                "PORTABLE_CHART_INCOMPLETE", f"boundary_status[{index}] 不完整"
            )
        if item["status"] not in BOUNDARY_STATUSES:
            raise StatelessContractError("INVALID_INPUT", f"boundary_status[{index}] 状态无效")
    for index, item in enumerate(sources):
        if not isinstance(item, dict) or any(
            item.get(k) in (None, "") for k in ("source_id", "layer", "locator", "scope")
        ):
            raise StatelessContractError("PORTABLE_CHART_INCOMPLETE", f"sources[{index}] 不完整")
    violations = _walk_forbidden(value)
    if violations:
        raise StatelessContractError(
            "INVALID_INPUT", "便携盘含业务或存储字段：" + ", ".join(violations)
        )
    if value.get("chart_sha256") != _digest(value):
        raise StatelessContractError("PORTABLE_CHART_TAMPERED", "便携盘摘要校验失败")
    if engine.get("adapter_version") != ADAPTER_VERSION or (
        engine.get("name"), engine.get("version")
    ) != SUPPORTED_ENGINE:
        raise StatelessContractError(
            "RULESET_VERSION_UNSUPPORTED", "不支持该六爻引擎或适配器版本",
            detail="engine.name/version/adapter_version",
        )
    expected_versions = dict(SUPPORTED_RULE_VERSIONS)
    try:
        calendar_datetime = _calendar_datetime.fromisoformat(actual["effective_datetime"].replace("Z", "+00:00"))
        calendar_version = _calendar_boundary_policy(calendar_datetime)
    except (TypeError, ValueError, AttributeError) as exc:
        raise StatelessContractError("RULESET_VERSION_UNSUPPORTED", "历法时间不能验证", detail="actual_input.effective_datetime") from exc
    if calendar_version not in {host_time.PROTOCOL, "hko_2024_2028_lichun_jie_month_v1", "sxtwl_1900_2100_lichun_jie_month_v1"}:
        raise StatelessContractError("RULESET_VERSION_UNSUPPORTED", "历法范围仅支持1900–2100年UTC+8", detail="rules.versions.calendar")
    expected_versions["calendar"] = calendar_version
    if rules["versions"] != expected_versions:
        raise StatelessContractError(
            "RULESET_VERSION_UNSUPPORTED", "不支持该六爻内部规则版本",
            detail="rules.versions",
        )
    return value


def calculate(
    mode: str,
    datetime_value: str,
    timezone: str = DEFAULT_TIMEZONE,
    line_values: list[int] | None = None,
    entropy_hex: str | None = None,
    day_boundary: str = DAY_BOUNDARY,
) -> dict[str, Any]:
    if mode not in {"manual", "random"}:
        raise StatelessContractError("UNSUPPORTED", "mode 仅支持 manual 或 random")
    if (
        not isinstance(datetime_value, str)
        or not datetime_value.strip()
        or (not host_time.snapshot() and not _EXPLICIT_OFFSET.search(datetime_value.strip()))
    ):
        raise StatelessContractError("INVALID_INPUT", "datetime 必须显式提供并包含 UTC 偏移")
    if day_boundary != DAY_BOUNDARY:
        raise StatelessContractError("RULESET_VERSION_UNSUPPORTED", "不支持该换日口径")
    if mode == "manual":
        if line_values is None or entropy_hex is not None:
            raise StatelessContractError("INVALID_INPUT", "manual 需要且只接受 line_values")
        trace = manual_line_trace(line_values)
    else:
        if line_values is not None:
            raise StatelessContractError("INVALID_INPUT", "random 不接受 line_values")
        trace = (
            replay_server_three_coins(entropy_hex)
            if entropy_hex is not None
            else sample_server_three_coins()
        )
    trace_value = trace.model_dump(mode="json")
    result = cast_liuyao(
        "manual",
        datetime_value,
        timezone,
        list(trace.line_values),
        None,
        None,
        None,
        "core_only_v1",
    ).model_dump(mode="json")
    options = result["request"]["options"]
    versions = {
        "ruleset": RULESET,
        "layout": options["layout_ruleset"],
        "calendar": options["calendar_ruleset"],
        "casting_trace": trace_value["schema_version"],
        "chart_contract": result["chart"]["能力契约"]["chart_contract"]["schema_version"],
    }
    sources = [
        {
            "source_id": "liuyao_engine_upstream",
            "layer": "comparator_engine",
            "locator": result["provenance"]["upstream"],
            "scope": "manual layout calculation",
        },
        load_json("annotations/source-record.json"),
        {
            "source_id": "liuyao_frozen_rule_contracts",
            "layer": "deterministic_rule",
            "locator": "chart/basic/advanced/use/strength/timing versioned contracts",
            "scope": RULESET,
        },
    ]
    boundaries = [
        {
            "code": "calendar_scope",
            "status": "supported",
            "detail": "当地标准时、子初23时换日" if host_time.snapshot() else "1900-2100、UTC+8、子初23时换日",
        },
        {
            "code": "casting_scope",
            "status": "supported",
            "detail": "手工爻值或保留256位熵及18枚硬币面的服务端抽样",
        },
        {
            "code": "interpretation_scope",
            "status": "not_applicable",
            "detail": "便携盘只含确定性盘面；分析按请求另行执行",
        },
    ]
    portable: dict[str, Any] = {
        "system": "liuyao",
        "schema_version": SCHEMA_VERSION,
        "engine": {**result["engine"], "adapter_version": ADAPTER_VERSION},
        "rules": {"ruleset": RULESET, "versions": versions},
        "actual_input": {
            "effective_datetime": result["request"]["effective_datetime"],
            "timezone": result["request"]["timezone"],
            "mode": mode,
            "day_boundary": day_boundary,
            "day_hour_calculation": host_time.PROTOCOL if host_time.snapshot() else "pinned_sxtwl_explicit_civil_hour_zi_chu_v1",
            "casting_basis": {
                "kind": trace.source,
                "line_values": list(trace.line_values),
                "algorithm": trace.algorithm,
                "convention": trace.convention,
            },
        },
        "chart": result["chart"],
        "calculation_trace": [{"kind": "casting_trace", "data": trace_value}],
        "boundary_status": boundaries,
        "sources": sources,
    }
    host_time.bind(portable)
    portable["chart_sha256"] = _digest(portable)
    validate_portable_chart(portable)
    return {
        "ok": True,
        "system": "liuyao",
        "capability": "calculate",
        "schema_version": SCHEMA_VERSION,
        "engine_version": __version__,
        "ruleset_versions": versions,
        "actual_input": deepcopy(portable["actual_input"]),
        "data": {"portable_chart": portable},
        "boundary_status": deepcopy(boundaries),
        "sources": deepcopy(sources),
    }


def _context(
    parameters: dict[str, Any], name: str, portable: dict[str, Any]
) -> tuple[Inquiry | ProfessionalUseInquiry, UseProtocolContext]:
    namespace = parameters.get(name)
    if not isinstance(namespace, dict) or not isinstance(namespace.get("use_context"), dict):
        raise StatelessContractError("INVALID_INPUT", f"parameters.{name}.use_context 必须提供")
    use_context = namespace["use_context"]
    if not isinstance(use_context.get("inquiry"), dict) and not isinstance(
        use_context.get("professional"), dict
    ):
        raise StatelessContractError(
            "INVALID_INPUT", f"parameters.{name}.use_context.professional 必须提供"
        )
    if name == "timing_candidates" and isinstance(
        use_context.get("professional"), dict
    ) and namespace.get("window_end") is None:
        raise StatelessContractError(
            "INVALID_INPUT", "parameters.timing_candidates.window_end 必须提供"
        )
    try:
        if isinstance(use_context.get("professional"), dict):
            professional = use_context["professional"]
            if name == "timing_candidates":
                inquiry: Inquiry | ProfessionalUseInquiry = (
                    ProfessionalTimingInquiry.model_validate({
                        **professional,
                        "question_time": portable["actual_input"]["effective_datetime"],
                        "window_end": namespace["window_end"],
                        "event_condition": namespace.get("event_condition"),
                    })
                )
            else:
                inquiry = ProfessionalUseInquiry.model_validate(professional)
        else:
            inquiry = Inquiry.model_validate(use_context["inquiry"])
        roles = UseProtocolContext.model_validate(use_context.get("roles", {}))
    except ValueError as exc:
        raise StatelessContractError(
            "INVALID_INPUT", f"{name}.use_context 无效", detail=str(exc)
        ) from exc
    return inquiry, roles


def analyze(portable_chart: object, analyses: object, parameters: object) -> dict[str, Any]:
    portable = validate_portable_chart(portable_chart)
    if not isinstance(analyses, list) or not analyses or len(analyses) != len(set(analyses)):
        raise StatelessContractError("INVALID_INPUT", "analyses 必须是非空且不重复的数组")
    unknown = [name for name in analyses if name not in SUPPORTED_ANALYSES]
    if unknown:
        raise StatelessContractError(
            "ANALYSIS_NOT_APPLICABLE", "不支持的分析：" + ", ".join(unknown)
        )
    if not isinstance(parameters, dict):
        raise StatelessContractError("INVALID_INPUT", "parameters 必须是对象")
    unrequested = sorted(set(parameters) - set(analyses))
    if unrequested:
        raise StatelessContractError(
            "INVALID_INPUT", "存在未请求的参数命名空间：" + ", ".join(unrequested)
        )
    for name, namespace in parameters.items():
        if not isinstance(namespace, dict):
            raise StatelessContractError("INVALID_INPUT", f"parameters.{name} 必须是对象")
    chart = portable["chart"]
    results: dict[str, Any] = {}
    for name in analyses:
        if name == "hexagram":
            results[name] = hexagram_from_chart(chart)
        elif name == "line_relations":
            results[name] = line_relations_from_chart(chart)
        elif name == "frontend":
            try:
                frontend_context = FrontendContext.model_validate(parameters.get(name, {}))
            except ValueError as exc:
                raise StatelessContractError(
                    "INVALID_INPUT", "parameters.frontend 的展示或取用参数格式不符合约定",
                ) from exc
            try:
                results[name] = project_frontend(portable, frontend_context)
            except FrozenPlateError as exc:
                raise StatelessContractError(
                    "PORTABLE_CHART_INCOMPLETE", str(exc), detail=exc.code,
                ) from exc
        else:
            inquiry, roles = _context(parameters, name, portable)
            if name == "use_candidates":
                results[name] = use_candidates_from_chart(chart, inquiry, roles)
            elif name == "strength_factors":
                results[name] = strength_factors_from_chart(chart, inquiry, roles)
            else:
                if not isinstance(inquiry, (Inquiry, ProfessionalTimingInquiry)):
                    raise StatelessContractError("INVALID_INPUT", "应期分析需要有效时间窗口")
                results[name] = timing_candidates_from_chart(chart, inquiry, roles)
    page_only = (
        analyses == ["frontend"]
        and parameters.get("frontend", {}).get("projection") in ("overview", "prototype")
    )
    if page_only:
        return {
            "ok": True, "system": "liuyao", "capability": "analyze",
            "schema_version": SCHEMA_VERSION, "data": {"analyses": results},
        }
    return {
        "ok": True,
        "system": "liuyao",
        "capability": "analyze",
        "schema_version": SCHEMA_VERSION,
        "engine_version": portable["engine"]["version"],
        "ruleset_versions": deepcopy(portable["rules"]["versions"]),
        "actual_input": {
            "chart_sha256": portable["chart_sha256"],
            "analyses": deepcopy(analyses),
            "parameters": deepcopy(parameters),
        },
        "data": {"analyses": results},
        "boundary_status": deepcopy(portable["boundary_status"]),
        "sources": deepcopy(portable["sources"]),
    }
