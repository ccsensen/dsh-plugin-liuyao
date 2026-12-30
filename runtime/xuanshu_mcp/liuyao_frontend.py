"""Page views of one validated portable chart, independent of records and storage."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from copy import deepcopy
from datetime import date, datetime
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

from .liuyao_customer_reading import (
    customer_reading,
    evolution_conclusion,
    hexagram_hint,
    project_overview,
    timing_conclusion,
    timing_graph_summary,
)
from .liuyao_frontend_basis import BASIS_VERSION, basis_snapshot, project_basis
from .liuyao_frontend_evolution import EVOLUTION_VERSION, project_evolution
from .liuyao_frontend_timing import TIMING_ASSESSMENT_VERSION, TIMING_VIEW_VERSION, project_timing
from .liuyao_frontend_use import USE_VIEW_VERSION, FrontendUseContext, field, project_use
from .liuyao_plate import LINE_NAMES, FrozenPlateError, read_frozen_lines
from .liuyao_prototype import project_prototype
from liuyao.assets import reading_copy

_COPY = reading_copy("overview")

SCHEMA_VERSION = "liuyao_frontend_v1"
TRIGRAM_LABELS = dict(zip("乾兌離震巽坎艮坤", "天泽火雷风水山地", strict=True))
RELATIVE_LABELS = dict(zip("兄子妻官父", ("兄弟", "子孙", "妻财", "官鬼", "父母"), strict=True))
SIMPLIFIED = str.maketrans(
    "兌離遯觀剝晉過歸謙濟渙訟恆隨無噬頤蠱節豐師賁損漸臨壯龍陳遊宮復",
    "兑离遁观剥晋过归谦济涣讼恒随无噬颐蛊节丰师贲损渐临壮龙陈游宫复",
)
GLYPHS = ("━━　━━", "━━━━━━")
MODES = {"manual": "手动录入", "random": "模拟铜钱起卦"}
ACTION_IDS = (
    "back",
    "share",
    "switchSubject",
    "switchSystem",
    "questionHelp",
    "historyOpen",
    "castOpen",
)

Text200 = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=200)
]
DateText = Annotated[str, StringConstraints(strict=True, pattern=r"^\d{4}-\d{2}-\d{2}$")]
_ANNOTATED_DAY = re.compile(
    r"^(?:今天|明天|后天|後天)\s*"
    r"(?:[（(]\s*([0-9]{4}-[0-9]{2}-[0-9]{2})\s*[）)]|([0-9]{4}-[0-9]{2}-[0-9]{2}))"
    r"(?!\d|\s*(?:起|到|至|以后|以後|之前|以前|之后|之後|[-~～—]))"
)


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FrontendQuestion(_Input):
    text: Text200
    source: Literal["current_conversation", "standalone"] | None = None


class FrontendTarget(_Input):
    kind: Literal["unbounded", "date", "range"]
    date: DateText | None = None
    startDate: DateText | None = None
    endDate: DateText | None = None
    timezone: str | None = None

    @model_validator(mode="after")
    def validate_shape(self) -> FrontendTarget:
        if self.kind == "unbounded":
            if any(x is not None for x in (self.date, self.startDate, self.endDate, self.timezone)):
                raise ValueError("不限时间不携带日期或时区")
            return self
        if not self.timezone:
            raise ValueError("具体日期或范围需要明确的观察时区")
        try:
            ZoneInfo(self.timezone)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ValueError("目标时间时区无效") from exc
        if self.kind == "date":
            if self.date is None or self.startDate is not None or self.endDate is not None:
                raise ValueError("具体日期仅接受 date")
            date.fromisoformat(self.date)
        elif (
            self.date is not None
            or self.startDate is None
            or self.endDate is None
            or date.fromisoformat(self.startDate) > date.fromisoformat(self.endDate)
        ):
            raise ValueError("时间范围需要有效的开始和结束日期，开始不得晚于结束")
        return self


class FrontendContext(_Input):
    projection: Literal["full", "overview", "prototype"] = "full"
    question: FrontendQuestion | None = None
    targetTime: FrontendTarget | None = None
    useContext: FrontendUseContext | None = None
    includeEvolution: bool = False
    includeTiming: bool = False
    timingEventCondition: Text200 | None = None
    includeBasis: bool = False


def resolve_conversation_target(
    question: FrontendQuestion | None, target: FrontendTarget | None, timezone: str,
) -> FrontendTarget | None:
    """Keep a single ISO calendar date already annotated on a conversation's day label."""
    if question is None or question.source != "current_conversation":
        return target
    if target is not None and target.kind != "unbounded":
        return target
    match = _ANNOTATED_DAY.match(question.text)
    if match is None or len(re.findall(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", question.text)) != 1:
        return target
    value = match.group(1) or match.group(2)
    try:
        return FrontendTarget(kind="date", date=value, timezone=timezone)
    except ValueError:
        return target


def _shape(message: str) -> FrozenPlateError:
    return FrozenPlateError("CHART_CONTRACT_MISMATCH", message)


def _map(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise _shape(f"冻结卦缺少完整对象：{label}")
    return value


def _text(item: Mapping[str, Any], key: str) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not value.strip():
        raise _shape(f"冻结卦缺少文字字段：{key}")
    return value


def _pending(reason: str, *, status: str = "not_evaluated") -> dict[str, Any]:
    return {"status": status, "value": None, "reason": reason}


def _ready(value: object) -> dict[str, Any]:
    return {"status": "ready", "value": value, "reason": None}


def _simple(value: str) -> str:
    return value.translate(SIMPLIFIED)


def _hexagram(value: Mapping[str, Any]) -> dict[str, Any]:
    upper, lower = _text(value, "上卦"), _text(value, "下卦")
    short = _simple(_text(value, "卦"))
    if upper not in TRIGRAM_LABELS or lower not in TRIGRAM_LABELS:
        raise _shape("冻结卦的上下卦标记无效")
    if upper == lower:
        name = f"{_simple(upper)}为{TRIGRAM_LABELS[upper]}"
    else:
        name = f"{TRIGRAM_LABELS[upper]}{TRIGRAM_LABELS[lower]}{short}"
    return {
        "name": name,
        "shortName": short,
        "upper": _simple(upper),
        "lower": _simple(lower),
        "palace": _simple(_text(value, "卦宫")),
        "palaceStage": _simple(_text(value, "宫序")),
        "relativeBasePalace": _simple(_text(value, "六亲基准宫")),
        "keywords": _pending("卦名可读；关键词释义尚未核定来源。", status="source_pending"),
    }


def _side(value: Mapping[str, Any], position: int, bit: int) -> dict[str, Any]:
    polarity = "yang" if bit else "yin"
    label = "九" if bit else "六"
    name = (
        f"初{label}"
        if position == 1
        else (f"上{label}" if position == 6 else f"{label}{'二三四五'[position - 2]}")
    )
    relative_code = _text(value, "六亲")
    if relative_code not in RELATIVE_LABELS:
        raise _shape("冻结卦的六亲标记无效")
    stem, branch, element = (_text(value, key) for key in ("天干", "地支", "五行"))
    najia = _text(value, "纳甲")
    if najia != stem + branch:
        raise _shape("冻结卦的纳甲与干支不一致")
    relative = RELATIVE_LABELS[relative_code]
    return {
        "displayName": name,
        "polarity": polarity,
        "glyph": GLYPHS[bit],
        "najia": najia,
        "stem": stem,
        "branch": branch,
        "element": element,
        "branchElement": branch + element,
        "relativeCode": relative_code,
        "relative": relative,
        "relativeDisplay": relative + branch + element,
    }


def _plate_lines(chart: Mapping[str, Any], digest: str) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for pos, primary, change, _ in read_frozen_lines(chart):
        value = primary.get("爻值")
        if type(value) is not int or value not in (6, 7, 8, 9):
            raise _shape("冻结卦爻值无效")
        before, after = change.get("本卦阴阳位"), change.get("之卦阴阳位")
        moving = value in (6, 9)
        if (
            type(before) is not int
            or type(after) is not int
            or before != value % 2
            or after != before ^ moving
            or primary.get("爻画") != GLYPHS[before]
            or primary.get("阴阳") != ("陽" if before else "陰")
            or change.get("爻值") != value
            or primary.get("发动") is not moving
            or change.get("发动") is not moving
        ):
            raise _shape("冻结卦爻值、阴阳、动静或动变对应不一致")
        counterpart = _map(change.get("之卦"), "动变对应.之卦")
        before_side, after_side = _side(primary, pos, before), _side(counterpart, pos, after)
        base_role = primary.get("世应角色")
        if base_role not in ("世", "應", "普通"):
            raise _shape("冻结卦的本卦世应标记无效")
        result.append(
            {
                "lineId": f"{digest}:line:{pos}",
                "position": pos,
                "positionLabel": LINE_NAMES[pos - 1],
                "lineValue": value,
                "moving": moving,
                "motionLabel": "动" if moving else "静",
                "sixSpirit": _simple(_text(primary, "六神")),
                "role": {"世": "shi", "應": "ying"}.get(base_role),
                "primary": before_side,
                "changed": after_side,
                "polarityChange": {
                    "kind": _text(change, "变化类型"),
                    "label": ("由阳爻变为阴爻" if before else "由阴爻变为阳爻")
                    if moving
                    else "阴阳不变",
                },
            }
        )
    return result


def _calendar(chart: Mapping[str, Any], digest: str, kind: str) -> dict[str, Any]:
    day_month = _map(_map(chart.get("基础关系事实"), "基础关系事实").get("日月"), "日月")
    fact = _map(day_month.get("日辰" if kind == "day" else "月建"), kind)
    branch, element, ganzhi = (_text(fact, k) for k in ("地支", "五行", "干支"))
    result: dict[str, Any] = {
        "calendarId": f"{digest}:calendar:{kind}",
        "ganZhi": ganzhi,
        "branch": branch,
        "element": element,
        "display": f"{ganzhi}（{branch}{element}）",
        "ruleId": _text(fact, "来源规则"),
        "certificationStatus": _text(fact, "认证状态"),
        "conflictStatus": _text(fact, "冲突状态"),
    }
    if kind == "day":
        empty = fact.get("旬空")
        if not isinstance(empty, list) or len(empty) != 2:
            raise _shape("冻结卦缺少旬空双支")
        result["xunKong"] = list(empty)
    return result


def _target_view(target: FrontendTarget | None) -> dict[str, Any]:
    fields = ("kind", "date", "startDate", "endDate", "timezone")
    if target is None:
        return dict.fromkeys((*fields, "display")) | {
            "status": "host_required",
            "reason": "未收到目标时间；不以起卦日期或默认窗口代替。",
        }
    label: str | None
    if target.kind == "unbounded":
        label = "不限时间"
    elif target.kind == "date":
        label = target.date
    else:
        label = f"{target.startDate} 至 {target.endDate}"
    return target.model_dump() | {"display": label, "status": "ready", "reason": None}


def project_frontend(
    portable: Mapping[str, Any],
    context: FrontendContext,
) -> dict[str, Any]:
    """Project an already-validated frozen chart without a recast."""
    if context.projection == "prototype":
        context = context.model_copy(update={
            "includeEvolution": True, "includeTiming": True, "includeBasis": True,
        })
    chart = _map(portable.get("chart"), "chart")
    actual = _map(portable.get("actual_input"), "actual_input")
    digest = _text(portable, "chart_sha256")
    rows = _plate_lines(chart, digest)
    raw_values = [row["lineValue"] for row in rows]
    moving_rows = [row for row in rows if row["moving"]]
    basis = _map(actual.get("casting_basis"), "casting_basis")
    if (
        raw_values != basis.get("line_values")
        or raw_values != chart.get("爻值")
        or [row["position"] for row in moving_rows] != chart.get("动爻")
    ):
        raise _shape("冻结卦的原始爻值或动爻清单与爻行不一致")
    roles = {}
    for role, label in (("shi", "世爻"), ("ying", "应爻")):
        matches = [row["lineId"] for row in rows if row["role"] == role]
        if len(matches) != 1:
            raise _shape(f"冻结本卦必须恰有一个{label}")
        roles[role] = {"lineId": matches[0], "label": label, "scope": "primary"}
    primary, changed = (_hexagram(_map(chart.get(k), k)) for k in ("本卦", "之卦"))
    if (
        changed["relativeBasePalace"] != primary["palace"]
        or primary["relativeBasePalace"] != primary["palace"]
    ):
        raise _shape("冻结卦六亲基准宫与本卦宫不一致")
    day, month = (_calendar(chart, digest, kind) for kind in ("day", "month"))
    mode = _text(actual, "mode")
    if mode not in MODES:
        raise _shape("冻结卦的起卦方式不受支持")
    effective_at, timezone = _text(actual, "effective_datetime"), _text(actual, "timezone")
    try:
        moment = datetime.fromisoformat(effective_at)
    except ValueError as exc:
        raise _shape("冻结卦的起卦时间格式无效") from exc
    if moment.utcoffset() is None:
        raise _shape("冻结卦的时间未携带 UTC 偏移")
    stamp = f"{moment.isoformat(sep=' ')}（{timezone}）"

    question = context.question
    target = resolve_conversation_target(question, context.targetTime, timezone)
    if target != context.targetTime:
        context = context.model_copy(update={"targetTime": target})
    question_source = question.source if question else None
    sources = {"current_conversation": "当前对话", "standalone": "单独起卦"}
    use_target = _pending("本结果仅含卦盘，尚未进行事项取用。")
    conclusion = _pending("尚未生成本题推演结论；可先查看卦盘事实。")
    timing = {
        "status": "not_evaluated",
        "primaryWindowId": None,
        "primaryDisplay": None,
        "summary": _pending("尚未计算本题应期；目标时间不是预测窗口。"),
    }
    meaning = {
        "shi": _pending("已定位本卦世位；尚未解释与本题主体的关系。"),
        "ying": _pending("已定位本卦应位；尚未解释与本题对象的关系。"),
        "use": _pending(_COPY["project_frontend"]),
        "day": _pending(_COPY["project_frontend_2"]),
        "month": _pending(_COPY["project_frontend_3"]),
    }
    ids = [row["lineId"] for row in reversed(rows)]
    move_ids = [row["lineId"] for row in moving_rows]
    names = "、".join(row["primary"]["displayName"] for row in moving_rows)
    motion = f"{names}动，变卦为{changed['name']}。" if names else _COPY["project_frontend_4"]
    identity: list[object] = [
        SCHEMA_VERSION,
        digest,
        context.model_dump(
            exclude={
                "useContext", "includeEvolution", "includeTiming", "timingEventCondition",
                "includeBasis", "projection",
            }
        ),
    ]
    if context.useContext is not None:
        identity.append([USE_VIEW_VERSION, context.useContext.model_dump()])
    if context.includeEvolution or context.includeBasis:
        identity.append(EVOLUTION_VERSION)
    if context.includeTiming:
        identity.append([
            TIMING_VIEW_VERSION, TIMING_ASSESSMENT_VERSION, context.timingEventCondition,
        ])
    if context.includeBasis:
        identity.append([BASIS_VERSION, basis_snapshot()])
    result_material = json.dumps(
        identity,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    result_id = hashlib.sha256(result_material.encode()).hexdigest()
    view: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "contentState": "facts_only",
        "resultId": f"{SCHEMA_VERSION}:{result_id}",
        "chartSha256": digest,
        "ruleVersions": deepcopy(portable["rules"]["versions"]),
        "profile": {
            k: _pending("主体档案由调用方提供；不参与起卦。", status="host_required")
            for k in ("displayName", "sexLabel", "birthDisplay", "birthPlace")
        },
        "question": {
            "text": _ready(question.text)
            if question
            else _pending(
                "未收到所问事项；可独立查看卦盘。",
                status="host_required",
            ),
            "source": _ready({"kind": question_source, "label": sources[question_source]})
            if question_source
            else _pending("未收到问事来源。", status="host_required"),
        },
        "targetTime": _target_view(context.targetTime),
        "cast": {
            "effectiveAt": effective_at,
            "timezone": timezone,
            "method": mode,
            "methodLabel": MODES[mode],
            "display": f"{MODES[mode]}：{stamp}",
            "lineValues": raw_values,
            "dayBoundary": _text(actual, "day_boundary"),
        },
        "plate": {
            "primary": primary,
            "changed": changed,
            "lines": rows,
            "roles": roles,
            "storageOrder": "bottom_to_top",
            "displayLineIds": ids,
            "movingLineIds": move_ids,
            "day": day,
            "month": month,
            "changeState": "moving" if moving_rows else "static",
        },
        "overview": {
            "plateRef": "plate",
            "primaryLabel": "当前",
            "changedLabel": "趋势",
            "movingState": "ready" if moving_rows else "not_applicable",
            "movingSummary": f"{names}动" if names else "无动爻",
            "useTarget": use_target,
            "conclusion": conclusion,
            "timingRef": "timing",
        },
        "hexagram": {
            "plateRef": "plate",
            "keyElements": {
                "shi": {"targetRef": roles["shi"]["lineId"], "meaning": meaning["shi"]},
                "ying": {"targetRef": roles["ying"]["lineId"], "meaning": meaning["ying"]},
                "use": {
                    "targetRef": None,
                    "meaning": meaning["use"],
                    "useTargetRef": "overview.useTarget",
                },
                "day": {"targetRef": day["calendarId"], "meaning": meaning["day"]},
                "month": {"targetRef": month["calendarId"], "meaning": meaning["month"]},
            },
            "hint": {
                "facts": f"本卦为{primary['name']}。{motion}",
                "reading": _pending(
                    "卦象提示目前仅列盘面事实；尚无本题解释。",
                ),
            },
        },
        "timing": timing,
        "navigation": {
            "system": "liuyao",
            "systemLabel": "六爻",
            "tabs": [
                {"id": tab, "label": label, "status": "ready" if i < 2 else "not_evaluated"}
                for i, (tab, label) in enumerate(
                    zip(
                        ("overview", "hexagram", "evolution", "timing", "basis"),
                        ("总览", "卦象", "演变", "应期", "依据"),
                        strict=True,
                    )
                )
            ],
            "actions": {
                action: {
                    "status": ("client" if action in ("back", "questionHelp") else "host_required")
                }
                for action in ACTION_IDS
            },
        },
    }
    if context.useContext is not None:
        use = project_use(dict(chart), view["plate"], digest, context.useContext)
        view["contentState"] = "facts_with_use_analysis"
        view["useAnalysis"] = use
        event, subject = use["event"], use["subject"]
        view["overview"].update(
            {
                "useRef": "useAnalysis",
                "useTarget": event["target"],
            }
        )
        key_elements = view["hexagram"]["keyElements"]
        key_elements["use"].update(
            {
                "targetRef": event["targetRefs"][0] if len(event["targetRefs"]) == 1 else None,
                "targetRefs": event["targetRefs"],
                "meaning": event["basis"],
                "useTargetRef": "useAnalysis.event.target",
                "basisRef": "useAnalysis.event.basis",
            }
        )
        for kind in ("day", "month"):
            key = f"{kind}Effect"
            key_elements[kind].update(
                {
                    "meaning": use["factors"][key],
                    "meaningRef": f"useAnalysis.factors.{key}",
                }
            )
        if subject["role"] == "世" and use["consultation"] == "self":
            key_elements["shi"]["meaning"] = field(
                "ready",
                "本题明确自占，以本卦世爻作为主体锚点。",
                refs=tuple(subject["target"]["evidenceIds"]),
            )
        if event["role"] == "应" and event["target"]["status"] == "ready":
            key_elements["ying"]["meaning"] = event["basis"]
        view["evolution"] = {
            "plateRef": "plate",
            "coverage": "use_and_strength_only",
            "use": {
                "analysisRef": "useAnalysis",
                "targetRef": "useAnalysis.event.target",
                "basisRef": "useAnalysis.event.basis",
                "factorsRef": "useAnalysis.factors",
                "strengthReadingRef": "useAnalysis.strengthReading",
                "dayRef": day["calendarId"],
                "monthRef": month["calendarId"],
            },
        }
        view["navigation"]["tabs"][2]["status"] = "partial"
    if context.includeEvolution or context.includeBasis:
        evolution = project_evolution(dict(chart), view)
        view.setdefault("evolution", {"plateRef": "plate"})
        view["evolution"].update(evolution)
        view["evolution"]["coverage"] = "movement_relationships_and_readings"
        view["contentState"] = "facts_with_evolution"
        view["overview"]["conclusion"] = evolution["readings"]["overview"]
        view["overview"]["conclusionRef"] = "evolution.readings.overview"
        view["overview"]["movementRef"] = "evolution.movingSummary"
        view["hexagram"]["shiYingRef"] = "evolution.shiYing"
        view["hexagram"]["hint"].update(
            {
                "reading": evolution["readings"]["hexagram"],
                "readingRef": "evolution.readings.hexagram",
            }
        )
        view["navigation"]["tabs"][2]["status"] = "ready"
    if context.includeTiming:
        view["timing"] = project_timing(
            dict(chart), view, context.useContext, context.timingEventCondition
        )
        view["overview"]["timingSummaryRef"] = "timing.summary"
        view["overview"]["timingWindowsRef"] = "timing.candidateWindowIds"
        view["navigation"]["tabs"][3]["status"] = "ready"
        view["contentState"] = "facts_with_timing_view"
    if context.includeBasis:
        view["basis"] = project_basis(view)
        view["overview"]["basisRef"] = "basis"
        view["navigation"]["tabs"][4]["status"] = "ready"
        view["contentState"] = "facts_with_basis"
    if context.includeEvolution or context.includeTiming or context.includeBasis:
        view["customerReading"] = customer_reading(view)
    if context.projection == "overview":
        return project_overview(view)
    if "customerReading" in view and (text := hexagram_hint(view)):
        view["hexagram"]["hint"]["text"] = text
    if view.get("evolution", {}).get("readings") and (text := evolution_conclusion(view)):
        view["customerReading"]["evolutionConclusion"] = text
    if context.includeTiming:
        if text := timing_conclusion(view):
            view["customerReading"]["timingConclusion"] = text
        if text := timing_graph_summary(view["timing"]):
            view["customerReading"]["timingGraphSummary"] = text
    if context.projection == "prototype":
        return project_prototype(view)
    return view
