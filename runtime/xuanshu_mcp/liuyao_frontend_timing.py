"""Project the existing traditional candidates into the same frozen page result."""

from __future__ import annotations

from liuyao.assets import load_json, reading_copy
from liuyao.timing_labels import TIMING_LABELS

import hashlib
import json
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .liuyao_advanced_relations import ABSOLUTE, TOMB, branch_relations
from .liuyao_basic_relations import (
    BRANCH_ELEMENT,
    GAN,
    OPPOSITE,
    element_relation,
    strength_for_month,
    xunkong_for_day,
)
from .liuyao_frontend_use import ROOT_LABELS, FrontendUseContext, field
from .liuyao_professional_context import ProfessionalTimingInquiry
from .liuyao_timing_candidates import UTC_PLUS_8, TimingCandidatesError, _month_boundaries
from .liuyao_tools import timing_candidates_from_chart

_COPY = reading_copy("timing")

_ADVANCE = load_json("annotations/advance-notes.json")
TIMING_VIEW_VERSION = "liuyao_frontend_timing_v1"
TIMING_ASSESSMENT_VERSION = "liuyao_timing_direction_and_priority_v21"
DUAL_ADVANCE_POLICY = "liuyao_dual_void_advance_day_v1"
DUAL_ADVANCE_REF = "timing.dualVoid.policy"
STATIC_BREAK_HARMONY_POLICY = "liuyao_static_month_break_harmony_pressure_v1"
STATIC_BREAK_RESCUE_POLICY = "liuyao_static_month_break_harmony_rescue_v1"
STATIC_BREAK_DAY_POLICY = "liuyao_static_month_break_candidate_day_v1"
STATIC_BREAK_REPEAT_CLASH_POLICY = "liuyao_static_month_break_repeat_clash_v1"
STATIC_BREAK_SUPPORTED_CLASH_POLICY = "liuyao_static_month_break_supported_clash_v1"
STATIC_BREAK_PRIORITY_POLICY = "liuyao_static_month_break_fill_priority_v1"
STATIC_BREAK_HARMONY_PRIORITY_POLICY = "liuyao_static_month_break_fill_priority_v2"
STATIC_BREAK_TOMB_OBSERVATION_POLICY = "liuyao_static_month_break_tomb_observation_v1"
STATIC_BREAK_PRIORITY_REASON = (
    _ADVANCE["priority_reason"]
)
STATIC_BREAK_DAY_TITLE = "月破静用神的日级作用"
STATIC_BREAK_DAY_SCOPE = (
    _ADVANCE["static_day_scope"]
)
GRAIN_PRIORITY_POLICY = "liuyao_timing_granularity_priority_v1"
RATING_ORDER = {"不利": 0, "一般": 1, "有利": 2, "较强": 3}
STRONG_STATIC_POLICY = "liuyao_rooted_static_double_support_value_v1"
STRONG_STATIC_TITLE = "静用神日月生扶且本爻值日"
STRONG_STATIC_SCOPE = (
    _ADVANCE["static_support"]
)
STATIC_BREAK_HARMONY_SCOPE = (
    _ADVANCE["static_harmony"]
)
LIMIT_LABELS = {"within": "期限内", "partial": "部分落在期限内", "outside": "期限外"}
LIMIT_REASONS = {
    "within": "完整候选窗口落在有效观察区间内。",
    "partial": "保留完整候选窗口，另列与有效观察区间重叠的部分。",
    "outside": "候选窗口与有效观察区间没有重叠。",
}
DEADLINE_STATES = {
    "within": "within_observation_window",
    "partial": "partially_within_observation_window",
    "outside": "outside_observation_deadline",
}
MONTH_TRIGGERS = {
    "值日": "值月",
    "合日": "合月",
    "退神值日": "退神值月",
    "退神冲日": "退神冲月",
    "生神之日": "生神之月",
}
CHANGE_RULES = {
    TIMING_LABELS["timing-moving"], TIMING_LABELS["timing-advance"], TIMING_LABELS["timing-retreat"], TIMING_LABELS["timing-changed"],
}
SHI_RULES = {TIMING_LABELS["timing-shi-void"], TIMING_LABELS["timing-shi-weak"]}
UNRATED = "已定位触发日期，当前证据不足以判定窗口利弊。"
RATING_LABELS = {"strong": "较强", "favorable": "有利", "neutral": "一般", "unfavorable": "不利"}
GENERAL_RATING_LIMIT = (
    _ADVANCE["rating_limit"]
)
ADVANCE_MONTH_LIMIT = (
    _ADVANCE["month_limit"]
)
CALENDAR_NOTE = "日窗按 UTC+8 子初 23:00 换日，节月窗按交节分钟。"
BASIS_LABELS = {
    "use": "用神状态", "movement": "动爻变化", "calendar": "日月作用", "roles": "世应关系",
}


def _interval(start: datetime, end: datetime) -> dict[str, str]:
    return {"startAt": start.isoformat(), "endExclusive": end.isoformat()}


def _bounds(item: dict[str, Any]) -> tuple[datetime, datetime]:
    return datetime.fromisoformat(item["startAt"]), datetime.fromisoformat(item["endExclusive"])


def _intersection(
    start: datetime, end: datetime, lower: datetime, upper: datetime
) -> dict[str, str] | None:
    left, right = max(start, lower), min(end, upper)
    return _interval(left, right) if left < right else None


def _observation(
    target: dict[str, Any], cast: datetime
) -> tuple[dict[str, Any] | None, str, str]:
    if target["kind"] is None:
        return None, "needs_input", "应期需要明确的目标日期或起止范围。"
    if target["kind"] == "unbounded":
        return None, "needs_observation_range", "目标不限时间，尚无有界观察区间可供应期规则计算。"
    start = date.fromisoformat(target["date"] or target["startDate"])
    end = date.fromisoformat(target["date"] or target["endDate"])
    if start.year < 1900 or end.year > 2100:
        return None, "calendar_unavailable", "目标日期超出当前历法支持的 1900 至 2100 年。"
    zone = ZoneInfo(target["timezone"])
    lower = datetime.combine(start, time.min, zone).astimezone(UTC_PLUS_8)
    upper = datetime.combine(end + timedelta(days=1), time.min, zone).astimezone(UTC_PLUS_8)
    # Target dates are inclusive civil dates. Candidate intervals keep their calendar bounds.
    effective = max(lower, cast)
    observation = {
        "targetRef": "targetTime",
        "requested": _interval(lower, upper),
        "effective": _interval(effective, upper) if effective < upper else None,
        "targetTimezone": target["timezone"],
        "windowTimezone": "UTC+8",
        "castAt": cast.isoformat(),
    }
    if observation["effective"] is None:
        return observation, "observation_not_after_cast", "目标期限在起卦时已结束，没有可观察区间。"
    return observation, "ready", ""


def _display_date(value: datetime) -> str:
    return value.isoformat(sep=" ", timespec="minutes")[:-6]


def _window(
    raw: dict[str, Any], view: dict[str, Any], observation: dict[str, Any],
    engine: dict[str, Any], source_index: int, evidence: dict[str, Any],
) -> dict[str, Any]:
    start = datetime.fromisoformat(raw["window_start"])
    end = datetime.fromisoformat(raw["window_end_exclusive"])
    pos = raw["selected_line_position"]
    line = view["plate"]["lines"][pos - 1]
    key = (view["chartSha256"], line["lineId"], raw["role"], engine["rule_version"],
           raw["rule"], raw["trigger"], raw["trigger_branch"], raw["granularity"],
           start.isoformat(), end.isoformat())
    wid = "window-" + hashlib.sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()
    effective = observation["effective"]
    overlap = _intersection(start, end, *_bounds(effective))
    relation = "outside" if overlap is None else (
        "within" if overlap == _interval(start, end) else "partial"
    )
    monthly = raw["granularity"] == "month"
    trigger = MONTH_TRIGGERS.get(raw["trigger"], raw["trigger"]) if monthly else raw["trigger"]
    deadline = {"status": relation, "label": LIMIT_LABELS[relation],
                "reason": LIMIT_REASONS[relation], "overlap": overlap}
    condition = raw["current_condition"]
    root = ROOT_LABELS.get(condition["root_state"], "根气尚无裁决")
    unit = "节月" if monthly else "日"
    condition_text = f"逢{raw['trigger_branch']}{unit}（{trigger}）。当前{root}。"
    if condition["unresolved_paths"]:
        condition_text += "另有作用路径待判，见该窗口的当前条件。"
    if raw["note"]:
        condition_text += raw["note"] + "。"
    rule = raw["rule"]
    evolution = view.get("evolution", {})
    use = view["useAnalysis"]
    movement_applied = rule in CHANGE_RULES or (
        rule == TIMING_LABELS["timing-harmony"] and line["moving"]
    )
    basis_ids = ["use", "calendar"]
    if movement_applied:
        basis_ids.append("movement")
    if rule in SHI_RULES:
        basis_ids.append("roles")
    move_refs = [
        ref for row in evolution.get("movingLines", []) if row["lineId"] == line["lineId"]
        for ref in row["evidenceIds"]
    ] if movement_applied else []
    if rule in (TIMING_LABELS["timing-advance"], TIMING_LABELS["timing-retreat"]):
        condition_text += "已识别进退结构，具体日窗见成立条件及评级。"
    evidence_id = f"timing.{wid}"
    refs = list(dict.fromkeys([
        evidence_id, "timing.observation", "timing.conditions",
        *use["event"]["target"]["evidenceIds"],
        *use["factors"]["rootSupport"]["evidenceIds"],
        *move_refs,
        *(f"timing.basis.{key}" for key in basis_ids),
    ]))
    evidence[evidence_id] = {
        "id": evidence_id,
        "path": f"timing_candidates.timing.candidates[{source_index}]",
        "rule": engine["rule_version"],
        "source": raw["source"],
        "sourceClause": raw["source_clause"],
        "windowId": wid,
        "facts": {
            **raw, "trigger": trigger, "deadline_state": DEADLINE_STATES[relation],
            "deadline": deadline, "observation": effective,
        },
        "sourceFacts": raw,
    }
    event_condition = engine["scene"]["event_condition"]
    return {
        "windowId": wid,
        "lineId": line["lineId"],
        "position": pos,
        "targetDisplay": (
            f"{line['primary']['displayName']}（{line['primary']['relativeDisplay']}）"
        ),
        "role": raw["role"],
        "granularity": raw["granularity"],
        "granularityLabel": "节月" if monthly else "干支日",
        **_interval(start, end),
        "timezone": "UTC+8",
        "sexagenaryDate": raw.get("sexagenary_date"),
        "dateDisplay": f"{_display_date(start)} 至 {_display_date(end)}",
        "calendarBasis": raw["calendar_basis"],
        "deadline": deadline,
        "triggerBranch": raw["trigger_branch"],
        "triggerElement": raw["trigger_element"],
        "triggerLabel": trigger,
        "rule": raw["rule"],
        "strength": field("unrated", reason=UNRATED),
        "conditions": {"label": condition_text, "current": condition},
        "possibleManifestation": field("conditional", event_condition, refs=tuple(refs)),
        "evidenceIds": refs,
        "basisIds": basis_ids,
    }


def _next_month(start: datetime) -> datetime:
    return start.replace(year=start.year + start.month // 12, month=start.month % 12 + 1)


def _root_review(view: dict[str, Any]) -> dict[str, Any] | None:
    use = view.get("useAnalysis", {})
    evidence = use.get("evidence", {})
    profile = evidence.get("event.profile", {}).get("facts")
    root = evidence.get("event.root", {}).get("facts")
    if not profile or not root:
        return None
    facts = profile["状态摘要"]
    calendar = view["plate"]
    changed = calendar["lines"][profile["爻位"] - 1]["changed"]
    status = root["状态"]
    return {
        "state": status, "label": ROOT_LABELS[status], "reason": root["说明"],
        "target": use["event"]["target"]["value"]["display"],
        "month": calendar["month"]["ganZhi"],
        "day": calendar["day"]["ganZhi"], "voidBranches": calendar["day"]["xunKong"],
        "baseBranch": profile["地支"],
        "changedBranch": changed["branch"] if facts["发动"] and changed else None,
        "monthBroken": facts["月破"], "dayBroken": facts["日破"],
        "positiveFacts": profile["有力事实"], "weaknessFacts": profile["无力事实"],
        "evidenceIds": [ref for ref in ("event.season", "event.profile", "event.root")
                        if ref in evidence],
    }


def _dual_void_review(
    chart: dict[str, Any], view: dict[str, Any], review: dict[str, Any] | None,
    windows: list[dict[str, Any]], evidence: dict[str, Any],
) -> dict[str, Any] | None:
    if not review or not {review["baseBranch"], review["changedBranch"]}.issubset(
        review["voidBranches"]
    ):
        return None
    basic = chart["基础关系事实"]
    use = view["useAnalysis"]
    profile = use["evidence"]["event.profile"]["facts"]
    position = profile["爻位"]
    line = basic["爻"][position - 1]
    changed = next(row for row in basic["变爻"] if row["爻位"] == position)
    cast_day = date.fromisoformat(basic["日月"]["干支日期"])
    release = line["出空"]["下一旬边界日期"]
    target = view["plate"]["lines"][position - 1]
    advance = next((item for item in profile["结构条件"] if item["关系"] == "化进神"), None)
    restraint = []
    for path in use["evidence"].get("event.restraint", {}).get("facts", []):
        index = path["源"].removeprefix("忌神爻")
        if not path["源"].startswith("忌神爻") or not index.isdigit():
            continue
        source = basic["爻"][int(index) - 1]
        restraint.append({
            "position": source["爻位"], "branch": source["地支"], "element": source["五行"],
            "motion": source["动静"], "monthState": source["旺衰"]["值"], "state": path["状态"],
            "reason": (
                _COPY["dual_void_review"]
                if path["状态"] == "inactive" and source["动静"] == "static"
                and source["旺衰"]["值"] in {"休", "囚", "死"}
                else _COPY["dual_void_review_2"]
            ),
            "path": path,
        })
    steps: list[dict[str, Any]] = []
    for side, trigger in (("primary", "出空填实"), ("changed", "变爻值日")):
        window = next((w for w in windows if w["lineId"] == target["lineId"]
                       and w["granularity"] == "day" and w["triggerLabel"] == trigger), None)
        if not window:
            continue
        day = window["sexagenaryDate"]
        branch = window["triggerBranch"]
        elapsed = (date.fromisoformat(day) - cast_day).days
        pillar = GAN[(GAN.index(review["day"][0]) + elapsed) % len(GAN)] + branch
        void = xunkong_for_day(pillar)
        step = {
            "side": side, "date": day, "dayPillar": pillar, "voidBranches": list(void),
            "atReleaseBoundary": day == release,
            "primaryInVoid": review["baseBranch"] in void,
            "changedInVoid": review["changedBranch"] in void,
            "primaryMatchesDay": review["baseBranch"] == branch,
            "changedMatchesDay": review["changedBranch"] == branch,
            "windowId": window["windowId"],
            "restraintChecks": [
                {"position": row["position"], "inVoid": row["branch"] in void,
                 "dayClash": OPPOSITE[branch] == row["branch"],
                 "dayRelation": element_relation(BRANCH_ELEMENT[branch], row["element"])}
                for row in restraint
            ],
        }
        ref = f"timing.dualVoid.{side}"
        step["reason"] = (
            _ADVANCE["fill_original"]
            if side == "primary" else _ADVANCE["fill_changed"]
        )
        if advance and advance["顺序状态"] == "unresolved":
            step["reason"] = (
                "本爻填实条件满足，能否由此启动化进待裁。"
                if side == "primary" else _ADVANCE["wait_for_change"]
            )
        step["evidenceIds"] = [ref, window["evidenceIds"][0]]
        evidence[ref] = {
            "id": ref, "path": f"timing.rootReview.dualVoid.steps[{len(steps)}]",
            "windowId": window["windowId"],
            "rule": TIMING_ASSESSMENT_VERSION, "facts": step,
        }
        steps.append(step)
    if not steps:
        return None
    ref = "timing.dualVoid.restraint"
    if restraint:
        evidence[ref] = {
            "id": ref, "path": "timing.rootReview.dualVoid.restraint",
            "rule": TIMING_ASSESSMENT_VERSION, "facts": restraint,
        }
    order = None
    if advance and advance["条件状态"] == "matched":
        cast_clash = bool(changed["日冲"]["成立"])
        same_branches = (review["baseBranch"], review["changedBranch"]) == ("申", "酉")
        reason = _ADVANCE["advance"]
        if cast_clash:
            reason += _ADVANCE["changed_void"]
        order_ref = "timing.dualVoid.advanceOrder"
        order = {
            "status": advance["顺序状态"],
            "reason": reason,
            "castDay": review["day"],
            "primaryBranch": review["baseBranch"],
            "changedBranch": review["changedBranch"],
            "castClash": "changed_void_clash" if cast_clash else "not_matched",
            "baseClashedAtCast": line["日冲"]["成立"],
            "sameBranchesAsCases": same_branches,
            "evidenceIds": [order_ref],
        }
        evidence[order_ref] = {
            "id": order_ref, "path": "timing.rootReview.dualVoid.advanceOrder",
            "rule": TIMING_ASSESSMENT_VERSION, "facts": order,
        }
    return {
        "releaseDate": release, "steps": steps, "restraint": restraint,
        "changedClashedAtCast": changed["日冲"]["成立"],
        "advanceStructure": advance, "targetBranch": review["baseBranch"],
        "advanceOrder": order,
        "reason": (
            _ADVANCE["double_void"]
            if advance and "unresolved" in (advance["资格状态"], advance["顺序状态"])
            else _ADVANCE["calendar_only"]
        ),
        "restraintCondition": _ADVANCE["restraint"],
        "restraintEvidenceIds": [ref, "event.restraint"] if restraint else [],
    }


def _candidate_day_review(
    window: dict[str, Any], chart: dict[str, Any], view: dict[str, Any],
    calendar: list[tuple[str, datetime, str]], evidence: dict[str, Any],
) -> dict[str, Any]:
    env = chart["基础关系事实"]["日月"]
    day = date.fromisoformat(window["sexagenaryDate"])
    elapsed = (day - date.fromisoformat(env["干支日期"])).days
    trigger = window["triggerBranch"]
    cast_day = view["plate"]["day"]
    stem = GAN[(GAN.index(cast_day["ganZhi"][0]) + elapsed) % len(GAN)]
    pillar = stem + trigger
    void = xunkong_for_day(pillar)
    original_void = cast_day["xunKong"]
    # The candidate window begins at 23:00. A solar month boundary can split it.
    start, end = _bounds(window)
    months = [
        branch
        for (branch, lower, _), (_, upper, _) in zip(calendar[:-1], calendar[1:], strict=True)
        if lower < end and start < upper
    ]
    month = months[0] if len(months) == 1 else None
    left_original_xun = elapsed >= 10 - GAN.index(cast_day["ganZhi"][0])
    line = view["plate"]["lines"][window["position"] - 1]
    branch = line["primary"]["branch"]

    def review_branch(operand: str) -> dict[str, Any]:
        element = BRANCH_ELEMENT[operand]
        return {
            "branch": operand,
            "inOriginalVoid": operand in original_void,
            "inDayVoid": operand in void,
            "atValue": trigger == operand,
            "clash": OPPOSITE[trigger] == operand,
            "harmony": ("合", "bidirectional") in branch_relations(trigger, operand),
            "dayRelation": element_relation(BRANCH_ELEMENT[trigger], element),
            "monthRelation": element_relation(BRANCH_ELEMENT[month], element) if month else None,
            "monthBroken": OPPOSITE[month] == operand if month else None,
            "monthStrength": strength_for_month(BRANCH_ELEMENT[month], element) if month else None,
            "filled": operand in original_void and left_original_xun and trigger == operand,
        }

    base = review_branch(branch)
    changed = None
    if line["moving"] and line["changed"]:
        changed = review_branch(line["changed"]["branch"])
    control_checks = []
    use = view["useAnalysis"]["evidence"]
    for path in use.get("event.restraint", {}).get("facts", []):
        source = path["源"]
        position = source.removeprefix("忌神爻")
        if source.startswith("忌神爻") and position in "123456" and len(position) == 1:
            source_line = view["plate"]["lines"][int(position) - 1]
            check = review_branch(source_line["primary"]["branch"])
            still_inactive = (
                path["状态"] == "inactive" and not source_line["moving"]
                and check["monthStrength"] in {"休", "囚", "死"}
                and check["dayRelation"] != "生" and not any(
                    check[key] for key in ("atValue", "clash", "harmony")
                )
            )
            control_checks.append({
                **check,
                "position": int(position), "castState": path["状态"],
                "state": "inactive" if still_inactive else "needs_review",
                "moving": source_line["moving"],
            })
    clauses = []
    notes = []
    if base["filled"]:
        notes.append(_COPY["candidate_day_review"].format(branch))
        clauses.append("timing-void")
    elif base["inOriginalVoid"] and not left_original_xun:
        notes.append(_COPY["candidate_day_review_2"].format(branch))
    elif base["atValue"]:
        notes.append(f"本爻{branch}{BRANCH_ELEMENT[branch]}逢值")
        clauses.append("timing-moving" if line["moving"] else "timing-static")
    elif base["dayRelation"] == "生":
        notes.append(f"{trigger}日日支生本爻{branch}")
    if base["harmony"]:
        notes.append(_COPY["candidate_day_review_3"].format(trigger, branch))
        clauses.append("timing-moving" if line["moving"] else "timing-harmony")
    if changed and changed["atValue"]:
        if changed["filled"]:
            notes.append(_COPY["candidate_day_review_4"].format(changed['branch']))
        else:
            notes.append(f"变爻{changed['branch']}逢值")
        clauses.append("timing-changed")
    if changed and base["inOriginalVoid"] and changed["inOriginalVoid"]:
        structures = use["event.profile"]["facts"]["结构条件"]
        advance = any(item["关系"] == "化进神" for item in structures)
        notes.append(_COPY["candidate_day_review_5"] if advance
                     else _COPY["candidate_day_review_6"])
        clauses.append("dual-void-classic")
        if advance and base["harmony"] and not left_original_xun:
            clauses.append("static-void-harmony-return-case")
        if advance and changed["atValue"] and cast_day["ganZhi"] == "己卯" and pillar == "乙酉":
            clauses.append("static-void-clash-value-repayment-case")
    if len(months) != 1:
        notes.append(_COPY["candidate_day_review_7"])
    if control_checks and all(check["state"] == "inactive" for check in control_checks):
        positions = "、".join(str(check["position"]) for check in control_checks)
        notes.append(_ADVANCE["still_inactive"].format(positions=positions))
    elif any(check["castState"] == "inactive" and check["state"] == "needs_review"
             for check in control_checks):
        notes.append(_ADVANCE["new_restraint"])
    if not notes:
        relation = {"生": "生用神", "克": "克用神"}.get(base["dayRelation"], "与用神有卦面关系")
        notes.append(_COPY["candidate_day_review_8"].format(relation))
    reason = f"{pillar}日。{'。'.join(notes)}。"
    ref = f"timing.dayReview.{window['windowId']}"
    review = {
        "dayPillar": pillar, "date": day.isoformat(), "voidBranches": list(void),
        "monthBranches": months, "leftOriginalXun": left_original_xun,
        "primary": base, "changed": changed, "restraint": control_checks,
        "undisturbedStaticPositions": [
            item["position"] for item in view["plate"]["lines"] if not item["moving"]
            and item["primary"]["branch"] not in {OPPOSITE[trigger], OPPOSITE[cast_day["branch"]]}
        ],
        "reason": reason, "evidenceId": ref,
    }
    evidence[ref] = {
        "id": ref, "path": f"timing.windows[{window['windowId']}].dayReview",
        "windowId": window["windowId"], "rule": TIMING_ASSESSMENT_VERSION,
        "facts": {**review, "clauses": list(dict.fromkeys(clauses))},
    }
    return review


def _direct_support_rating(
    window: dict[str, Any], view: dict[str, Any],
    support: list[dict[str, Any]], controls: list[dict[str, Any]],
    refs: tuple[str, ...], evidence: dict[str, Any],
) -> dict[str, Any] | None:
    day = window.get("dayReview")
    if not day or len(day["monthBranches"]) != 1 or day["changed"]:
        return None
    if day["monthBranches"] != [view["plate"]["month"]["branch"]]:
        return None
    use = view["useAnalysis"]["evidence"]
    profile = use["event.profile"]["facts"]
    base = day["primary"]
    root = window["conditions"]["current"]["root_state"]

    def can_change_use(item: dict[str, Any]) -> bool:
        relation_id = item["fact_id"]
        parts = relation_id.split("-")
        # A bare relation between two unchanged, unactivated static lines is not an action.
        if parts[:2] == ["line", "pair"] and item["关系"] in {"冲", "刑", "害"}:
            operands = {int(parts[2]), int(parts[3])}
            return not operands.issubset(day["undisturbedStaticPositions"])
        return True

    # Keep this path limited to a static line with documented strength and no competing harm.
    positive = {fact["规则"] for fact in profile["有力事实"]}
    negative = {fact["规则"] for fact in profile["无力事实"]}
    single_void_released = (
        base["filled"] and negative == {"旬空待裁"} and base["monthStrength"] in {"旺", "相"}
    )
    rooted_while_seasonally_weak = (
        negative == {"月令休囚无气"} and bool(positive & {"临日辰", "日辰生扶"})
        and base["dayRelation"] == "生" and window["triggerLabel"] == "生神之日"
    )
    if (
        (root != "rooted" and not single_void_released and not rooted_while_seasonally_weak)
        or base["inDayVoid"] or base["monthBroken"] or base["clash"] or base["harmony"]
        or base["monthRelation"] == "克"
        or any(can_change_use(item) for item in profile["结构条件"])
        or any(path["状态"] != "inactive" for path in controls)
        or any(can_change_use(item) for path in [*support, *controls]
               for item in path.get("结构条件", []))
    ):
        return None
    if any(c["state"] != "inactive" for c in day["restraint"]):
        return None
    # The stronger tier is a product comparison built on the cleared static-use path.
    effective_sources = {path["源"] for path in support
                         if path.get("关系") == "生" and path["状态"] == "effective"}
    policy = None
    if base["atValue"] and window["triggerLabel"] in {"值日", "出空填实"}:
        clauses = ["timing-static", "timing-unharmed-use"]
        reason = _ADVANCE["supported"]
        if single_void_released:
            clauses.append("timing-wang-void-fill")
            reason = _ADVANCE["filled"]
        elif (
            window["triggerLabel"] == "值日" and root == "rooted" and not negative
            and not base["inOriginalVoid"] and {"日辰", "月建"} <= effective_sources
        ):
            policy = {"policyId": STRONG_STATIC_POLICY, "title": STRONG_STATIC_TITLE}
            clauses.append("strength-header")
            reason = _ADVANCE["direct_support"]
    elif base["dayRelation"] == "生" and window["triggerLabel"] == "生神之日":
        clauses = ["timing-direct-support"]
        reason = (
            _ADVANCE["day_support"]
            if rooted_while_seasonally_weak else _ADVANCE["root_support"]
        )
    else:
        return None
    wid = window["windowId"]
    ref = f"timing.rating.{wid}"
    facts = {"clause": clauses[0], "clauses": clauses, "status": "rated",
             "reason": reason, "rootState": root, "dayReview": day}
    if policy:
        facts.update({
            "policyId": STRONG_STATIC_POLICY, "policyTitle": STRONG_STATIC_TITLE,
            "policyScope": STRONG_STATIC_SCOPE, "baseRating": RATING_LABELS["favorable"],
            "supportPaths": [path for path in support if path["源"] in {"日辰", "月建"}],
        })
    evidence[ref] = {
        "id": ref, "path": f"timing.windows[{wid}].strength", "windowId": wid,
        "rule": STRONG_STATIC_POLICY if policy else TIMING_ASSESSMENT_VERSION,
        "facts": facts,
    }
    grade = "strong" if policy else "favorable"
    strength = field("rated", RATING_LABELS[grade], reason, (*refs, ref))
    return strength | {"productPolicy": policy} if policy else strength


def _dual_advance_day_is_clear(
    day: dict[str, Any], view: dict[str, Any], profile: dict[str, Any],
) -> bool:
    base, changed = day["primary"], day["changed"]
    if (
        len(day["monthBranches"]) != 1 or not changed
        or any(side["monthStrength"] not in {"旺", "相"} or side["monthBroken"] or side["clash"]
               for side in (base, changed))
        or any(check["state"] != "inactive" for check in day["restraint"])
    ):
        return False
    month = day["monthBranches"][0]
    trigger = day["dayPillar"][1]
    for structure in profile["结构条件"]:
        if structure["关系"] == "化进神":
            continue
        parts = structure["fact_id"].split("-")
        if parts[:2] != ["line", "pair"] or structure["关系"] not in {"冲", "刑", "害"}:
            return False
        partners = {int(parts[2]), int(parts[3])} - {profile["爻位"]}
        if len(partners) != 1:
            return False
        partner = view["plate"]["lines"][partners.pop() - 1]
        branch = partner["primary"]["branch"]
        element = BRANCH_ELEMENT[branch]
        day_relation = element_relation(BRANCH_ELEMENT[trigger], element)
        if (
            partner["moving"] or trigger == branch or day_relation == "生"
            or ("合", "bidirectional") in branch_relations(trigger, branch)
            or strength_for_month(BRANCH_ELEMENT[month], element) not in {"休", "囚", "死"}
            or (OPPOSITE[trigger] == branch and day_relation != "克")
        ):
            return False
    return True


def _record_dual_advance_policy(
    order: dict[str, Any], evidence: dict[str, Any], window_ids: list[str],
    blockers: list[str] | None = None,
) -> None:
    cast_note = (
        _ADVANCE["cast_clash"].format(changed_branch=order['changedBranch'])
        if order["castClash"] == "changed_void_clash" else _COPY["record_dual_advance_policy"]
    )
    description = (
        _ADVANCE["advance_policy"] + cast_note
    )
    eligibility = _COPY["record_dual_advance_policy_2"].format('、'.join(blockers)) if blockers else None
    policy = {
        "id": DUAL_ADVANCE_POLICY, "source": "product_convention",
        "status": "not_applied" if blockers else "applied",
        "reason": (eligibility or "") + description, "eligibilityReason": eligibility,
        "castChangedClash": order["castClash"] == "changed_void_clash", "castReason": cast_note,
        "windowIds": window_ids,
    }
    order["productPolicy"] = policy
    evidence[DUAL_ADVANCE_REF] = {
        "id": DUAL_ADVANCE_REF, "path": "timing.rootReview.dualVoid.advanceOrder.productPolicy",
        "rule": DUAL_ADVANCE_POLICY, "facts": policy,
    }


def _apply_dual_advance_policy(
    windows: list[dict[str, Any]], view: dict[str, Any], dual: dict[str, Any] | None,
    evidence: dict[str, Any],
) -> None:
    order = dual["advanceOrder"] if dual else None
    if not order:
        return
    use = view["useAnalysis"]
    facts = use["evidence"]
    profile = facts["event.profile"]["facts"]
    controls = facts.get("event.restraint", {}).get("facts", [])
    effective = [path for path in controls if path["状态"] == "effective"]
    if effective:
        blockers = []
        for path in effective:
            source = path["源"]
            ref = {"日辰": "event.day", "月建": "event.month"}.get(source)
            if ref and ref in facts:
                direction = facts[ref]["facts"]
                source += direction["源地支"] + direction["源五行"]
            blockers.append(f"{source}克用神{profile['地支']}{BRANCH_ELEMENT[profile['地支']]}")
        _record_dual_advance_policy(order, evidence, [], blockers)
        return
    negative = {item["规则"] for item in profile["无力事实"]}
    if (
        sum(line["moving"] for line in view["plate"]["lines"]) != 1
        or order["baseClashedAtCast"]
        or not negative <= {"旬空待裁", "化空"}
        or any(path["状态"] != "inactive" for path in controls)
    ):
        return

    target = use["event"]["targetRefs"]
    activated_at = None
    applied = {}
    for window in windows:
        day = window.get("dayReview")
        if (
            target != [window["lineId"]] or not day
            or window["conditions"]["current"]["unresolved_paths"]
            or not _dual_advance_day_is_clear(day, view, profile)
        ):
            continue
        base, changed = day["primary"], day["changed"]
        if not day["leftOriginalXun"] and base["inDayVoid"] and base["harmony"]:
            stage, grade = "harmony_watch", "neutral"
            reason = _COPY["apply_dual_advance_policy"]
            if base["dayRelation"] == "克":
                reason += _COPY["apply_dual_advance_policy_2"]
            clauses = ["timing-advance", "static-void-harmony-return-case"]
        elif base["filled"] and not changed["inDayVoid"]:
            stage, grade = "base_activated", "favorable"
            activated_at = activated_at or day["date"]
            reason = _ADVANCE["original_active"]
            clauses = ["timing-void", "advance-retreat-fill", "dual-void-classic"]
        elif (
            changed["filled"] and not base["inDayVoid"] and activated_at
            and activated_at < day["date"]
        ):
            stage, grade = "changed_follow_up", "favorable"
            reason = _ADVANCE["changed_active"]
            clauses = ["timing-changed", "dual-void-classic"]
        else:
            continue
        reason = _COPY["apply_dual_advance_policy_3"] + reason
        wid = window["windowId"]
        ref = f"timing.rating.{wid}"
        application = {"policyId": DUAL_ADVANCE_POLICY, "stage": stage}
        evidence[ref] = {
            "id": ref, "path": f"timing.windows[{wid}].strength", "windowId": wid,
            "rule": DUAL_ADVANCE_POLICY,
            "facts": {"reason": reason, "status": "rated", "rootState":
                      window["conditions"]["current"]["root_state"],
                      "clause": clauses[0], "clauses": clauses,
                      "dayReviewRef": day["evidenceId"], **application},
        }
        window["strength"] = field(
            "rated", RATING_LABELS[grade], reason,
            (window["evidenceIds"][0], day["evidenceId"], DUAL_ADVANCE_REF, ref),
        ) | {"productPolicy": application}
        applied[wid] = {"stage": stage, "reason": reason}
        window["conditions"]["label"] = (
            f"逢{window['triggerBranch']}日（{window['triggerLabel']}）。{reason}"
        )

    if not applied:
        return
    _record_dual_advance_policy(order, evidence, list(applied))
    for step in dual["steps"]:
        if application := applied.get(step["windowId"]):
            step["reason"] = application["reason"]
            step["evidenceIds"].append(DUAL_ADVANCE_REF)
    dual["reason"] = _ADVANCE["dual"]
    order["reason"] = _ADVANCE["sequence"]


def _static_break_harmony_day(
    window: dict[str, Any], view: dict[str, Any], profile: dict[str, Any],
) -> dict[str, Any] | None:
    day = window.get("dayReview")
    original = profile.get("状态摘要", {})
    if (
        not day or day["monthBranches"] != [view["plate"]["month"]["branch"]]
        or not original.get("安静") or original.get("暗动") or day["changed"]
    ):
        return None
    target = day["primary"]
    if (
        not target["monthBroken"] or not target["harmony"] or target["inDayVoid"]
        or target["dayRelation"] != "克"
    ):
        return None
    return day


def _static_break_harmony_pressure(
    window: dict[str, Any], view: dict[str, Any], profile: dict[str, Any],
    position: int, support: list[dict[str, Any]],
) -> dict[str, Any] | None:
    day = _static_break_harmony_day(window, view, profile)
    original = profile.get("状态摘要", {})
    if (
        not day or original.get("日破") or original.get("墓绝") or support
        or any(c["state"] != "inactive" for c in day["restraint"] if c["position"] != position)
    ):
        return None
    controller = next((c for c in day["restraint"] if c["position"] == position), None)
    if (
        not controller or controller["castState"] != "effective"
        or any(controller[key] for key in ("inDayVoid", "monthBroken", "clash", "harmony"))
        or controller["dayRelation"] != "同行"
    ):
        return None
    branch = day["primary"]["branch"]
    controller_branch = controller["branch"]
    trigger = window["triggerBranch"]
    trigger_name = trigger + window["triggerElement"]
    target_name = branch + BRANCH_ELEMENT[branch]
    controller_name = controller_branch + BRANCH_ELEMENT[controller_branch]
    return {
        "policyId": STATIC_BREAK_HARMONY_POLICY, "policyTitle": _COPY["static_break_harmony_pressure"],
        "policyScope": STATIC_BREAK_HARMONY_SCOPE,
        "reason": (
            _COPY["static_break_harmony_pressure_2"].format(trigger, branch, target_name, trigger_name, target_name, position, controller_name, target_name)
        ),
        "harmonyRelief": {"matched": True, "status": "not_established"},
        "candidateDayControl": {
            "sourceBranch": trigger, "targetBranch": branch, "relation": "克",
        },
        "retainedLineControl": {
            "position": position, "sourceBranch": controller_branch, "targetBranch": branch,
            "relation": "克", "status": "effective",
        },
    }


def _static_break_harmony_support(
    window: dict[str, Any], view: dict[str, Any], profile: dict[str, Any],
    active_support: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    day = _static_break_harmony_day(window, view, profile)
    if not day:
        return []
    trigger = window["triggerBranch"]
    broken = OPPOSITE[day["monthBranches"][0]]
    checks = []
    for path in active_support:
        source = path["源"]
        pos = source.removeprefix("元神爻")
        if not source.startswith("元神爻") or pos not in {"1", "2", "3", "4", "5", "6"}:
            continue
        line = view["plate"]["lines"][int(pos) - 1]
        base, changed = line["primary"], line["changed"] if line["moving"] else None
        if not changed or {base["branch"], changed["branch"]} & {*day["voidBranches"], broken}:
            continue
        branch = base["branch"]
        if (
            element_relation(window["triggerElement"], base["element"]) != "生"
            or OPPOSITE[trigger] == branch
            or ("合", "bidirectional") in branch_relations(trigger, branch)
        ):
            continue
        checks.append({
            "position": int(pos), "branch": branch, "element": base["element"],
            "changedBranch": changed["branch"], "castPath": path, "dayRelationToSource": "生",
        })
    return checks


def _clash_partner(structure: dict[str, Any], position: int) -> int | None:
    parts = structure["fact_id"].split("-")
    if parts[:2] != ["line", "pair"] or structure["关系"] != "冲":
        return None
    pair = {int(parts[2]), int(parts[3])}
    return next(iter(pair - {position})) if position in pair and len(pair) == 2 else None


def _static_break_harmony_rescue(
    window: dict[str, Any], view: dict[str, Any], profile: dict[str, Any],
    checks: list[dict[str, Any]], controls: list[dict[str, Any]],
) -> dict[str, Any] | None:
    day = window["dayReview"]
    if (
        len(checks) != 1 or window["conditions"]["current"]["unresolved_paths"]
        or any(path["状态"] not in {"inactive", "blocked"} for path in controls)
        or any(check["state"] != "inactive" for check in day["restraint"])
    ):
        return None
    source = checks[0]
    position, branch, changed = source["position"], source["branch"], source["changedBranch"]
    trigger, trigger_element = window["triggerBranch"], window["triggerElement"]
    target, target_element = profile["地支"], profile["五行"]
    month = day["monthBranches"][0]
    if (
        trigger in {TOMB[target_element], ABSOLUTE[target_element],
                    TOMB[source["element"]], ABSOLUTE[source["element"]]}
        or OPPOSITE[trigger] == changed
        or ("合", "bidirectional") in branch_relations(trigger, changed)
    ):
        return None

    quiet = day["undisturbedStaticPositions"]
    lines = view["plate"]["lines"]
    suppressed = []
    return_harmony = False
    for condition in source["castPath"].get("结构条件", []):
        if condition["关系"] == "回头合":
            if element_relation(BRANCH_ELEMENT[changed], source["element"]) == "克":
                return None
            return_harmony = True
            continue
        partner = _clash_partner(condition, position)
        if partner not in quiet:
            return None
        other = lines[partner - 1]["primary"]
        other_branch, other_element = other["branch"], other["element"]
        if (
            other_branch not in day["voidBranches"]
            or strength_for_month(BRANCH_ELEMENT[month], other_element) not in {"休", "囚", "死"}
            or other_branch == trigger or OPPOSITE[trigger] == other_branch
            or element_relation(trigger_element, other_element) == "生"
            or ("合", "bidirectional") in branch_relations(trigger, other_branch)
        ):
            return None
        suppressed.append({"position": partner, "branch": other_branch, "status": "inactive"})

    month_clashes = []
    for condition in profile["结构条件"]:
        relation = condition["关系"]
        if relation in {"日绝", "入日墓"}:
            continue
        if relation == "冲" and condition["fact_id"].startswith("environment-月建-"):
            continue
        partner = _clash_partner(condition, profile["爻位"])
        if partner not in quiet or lines[partner - 1]["primary"]["branch"] != month:
            return None
        month_clashes.append(partner)

    source_name = branch + source["element"]
    target_name = target + target_element
    trigger_name = trigger + trigger_element
    explanation = (
        _COPY["static_break_harmony_rescue"].format(trigger_name, position, source_name, target_name)
    )
    changed_day_relation = element_relation(trigger_element, BRANCH_ELEMENT[changed])
    if return_harmony:
        explanation += _COPY["static_break_harmony_rescue_2"].format(branch, changed)
    if changed_day_relation == "克":
        explanation += _COPY["static_break_harmony_rescue_3"].format(changed)
    for item in suppressed:
        other_branch = item["branch"]
        other_name = other_branch + BRANCH_ELEMENT[other_branch]
        explanation += _COPY["static_break_harmony_rescue_4"].format(item['position'], other_name)
    explanation += (
        _COPY["static_break_harmony_rescue_5"].format(trigger, target, trigger_name, target_name)
    )
    return {
        "policyId": STATIC_BREAK_RESCUE_POLICY, "policyTitle": _COPY["static_break_harmony_rescue_6"],
        "policyScope": _ADVANCE["moving_support"],
        "policyStatus": "applied", "reason": explanation,
        "harmonyRelief": {"matched": True, "status": "effective_for_window"},
        "candidateDayControl": {
            "sourceBranch": trigger, "targetBranch": target, "relation": "克",
        },
        "candidateSupport": checks,
        "supportResolution": {
            "position": position, "status": "effective", "returnHarmony": return_harmony,
            "changedDayRelation": changed_day_relation,
            "inactiveStaticClashes": suppressed,
        },
        "staticMonthClashPositions": month_clashes,
    }


def _candidate_moving_support(
    window: dict[str, Any], view: dict[str, Any], path: dict[str, Any],
) -> dict[str, Any]:
    day = window["dayReview"]
    month = day["monthBranches"][0]
    trigger = window["triggerBranch"]
    position = int(path["源"].removeprefix("元神爻"))
    lines = view["plate"]["lines"]
    line = lines[position - 1]
    base, changed = line["primary"], line["changed"]
    branch, element = base["branch"], base["element"]
    result = {"position": position, "branch": branch, "state": "unresolved", "checks": []}
    if not line["moving"] or not changed or path["状态"] != "effective":
        return result | {"reason": _COPY["candidate_moving_support"].format(position, branch, element)}
    if trigger == TOMB[element]:
        return result | {"reason": _COPY["candidate_moving_support_2"].format(position, branch, element)}
    if (
        {branch, changed["branch"]} & {*day["voidBranches"], OPPOSITE[month], OPPOSITE[trigger]}
        or trigger == ABSOLUTE[element]
        or element_relation(changed["element"], element) == "克"
        or (trigger != branch
            and ("合", "bidirectional") in branch_relations(trigger, changed["branch"]))
    ):
        return result | {"reason": _COPY["candidate_moving_support_3"].format(position)}
    day_element = window["triggerElement"]
    structures = path.get("结构条件", [])
    turns_to_support = any(item["关系"] == "回头生" for item in structures)
    return_generation = (
        turns_to_support
        and element_relation(changed["element"], element) == "生"
        and trigger not in {TOMB[changed["element"]], ABSOLUTE[changed["element"]]}
        and all(element_relation(day_element, operand["element"]) != "克"
                and not branch_relations(trigger, operand["branch"])
                for operand in (base, changed))
        and not any(item["moving"] and element_relation(item["primary"]["element"], element) == "克"
                    for item in lines)
    )
    if not return_generation and trigger != branch and (
        element_relation(day_element, element) != "生"
        or ("合", "bidirectional") in branch_relations(trigger, branch)
    ):
        if turns_to_support and trigger == TOMB[changed["element"]]:
            changed_name = changed["branch"] + changed["element"]
            return result | {"reason": _COPY["candidate_moving_support_4"].format(position, changed_name)}
        return result | {"reason": _COPY["candidate_moving_support_5"].format(position)}
    checks = result["checks"]
    for item in structures:
        if item["关系"] == "回头生" and return_generation:
            checks.append({"type": "return_generation", "state": "effective",
                           "branch": changed["branch"]})
            continue
        if item["关系"] == "回头合":
            checks.append({"type": "return_harmony", "state": "retained",
                           "branch": changed["branch"], "baseAtValue": trigger == branch})
            continue
        partner = _clash_partner(item, position)
        if partner is None:
            return result | {"reason": f"第{position}爻另有结构关系待裁。"}
        other = lines[partner - 1]["primary"]
        weak = strength_for_month(BRANCH_ELEMENT[month], other["element"]) in {"休", "囚", "死"}
        if lines[partner - 1]["moving"] or not weak:
            return result | {"reason": _COPY["candidate_moving_support_6"].format(partner)}
        other_branch = other["branch"]
        if other_branch == OPPOSITE[trigger] and other_branch not in day["voidBranches"]:
            kind = "static_day_broken"
        elif (
            other_branch in day["voidBranches"]
            and partner in day["undisturbedStaticPositions"]
            and other_branch != trigger
            and element_relation(window["triggerElement"], other["element"]) != "生"
            and ("合", "bidirectional") not in branch_relations(trigger, other_branch)
        ):
            kind = "static_void"
        else:
            return result | {"reason": _COPY["candidate_moving_support_7"].format(partner)}
        checks.append({"type": kind, "state": "inactive", "position": partner,
                       "branch": other_branch})
    reason = _COPY["candidate_moving_support_8"].format(position, branch, element)
    if return_generation:
        source = changed["branch"] + changed["element"]
        reason = _COPY["candidate_moving_support_9"].format(position, branch, element, source)
    return result | {"state": "effective", "reason": reason}


def _review_month_break_clash_tomb(
    window: dict[str, Any], view: dict[str, Any], moving: list[dict[str, Any]],
    support_paths: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[str]]:
    day = window["dayReview"]
    branch = window["triggerBranch"]
    opposite = OPPOSITE[branch]
    active = [line for line in view["plate"]["lines"] if line["moving"]]
    opening = {
        "state": "not_established", "tombSource": "day", "coincidesWithMonthBranch": True,
        "tombBranch": branch, "opposingBranch": opposite,
        "possibleMovingPositions": [],
        "reason": (
            _ADVANCE["tomb_day"].format(branch=branch, opposite=opposite)
        ),
    }
    clauses = ["timing-tomb-calendar-authority", "timing-tomb-agency",
               "timing-tomb-opener-case", "timing-tomb-wu-chen-case"]
    if len(moving) == 1:
        support = moving[0]
        line = view["plate"]["lines"][support["position"] - 1]
        source, changed = line["primary"], line["changed"]
        source_name = f"元神爻{support['position']}"
        cast_path = next((path for path in support_paths if path["源"] == source_name), None)
        other_movers = [item for item in active if item["position"] != line["position"]]
        # A weak link with a void transformation cannot supply independent relief here.
        blocked_sources = [
            item for item in other_movers
            if item["changed"] and item["changed"]["branch"] in day["voidBranches"]
            and element_relation(item["primary"]["element"], source["element"]) == "生"
            and strength_for_month(BRANCH_ELEMENT[branch], item["primary"]["element"])
            in {"休", "囚", "死"}
            and element_relation(BRANCH_ELEMENT[branch], item["primary"]["element"]) != "生"
            and not branch_relations(branch, item["primary"]["branch"])
        ]
        if (
            support["state"] == "unresolved" and cast_path and cast_path["状态"] == "effective"
            and line["moving"] and changed and len(other_movers) <= 1
            and blocked_sources == other_movers
            and (source["branch"], changed["branch"]) == ("午", "未")
            and any(s["关系"] == "回头合" for s in cast_path.get("结构条件", []))
            and not {"午", "未"} & set(day["voidBranches"])
            and strength_for_month(BRANCH_ELEMENT[branch], source["element"]) == "休"
            and element_relation(BRANCH_ELEMENT[branch], source["element"]) == "受生"
        ):
            position = support["position"]
            checks = [{"type": "return_harmony", "state": "retained", "branch": "未",
                       "untyingBranch": "丑", "untyingAtCandidate": False}]
            reason = (
                _ADVANCE["return_harmony"].format(position=position)
            )
            for item in blocked_sources:
                mover = item["primary"]
                empty = item["changed"]["branch"]
                checks.append({
                    "type": "weak_source_changed_void", "state": "not_established",
                    "position": item["position"], "branch": mover["branch"], "changedBranch": empty,
                })
                reason += (
                    _COPY["review_month_break_clash_tomb"].format(item['position'], mover['branch'], mover['element'], empty)
                )
                clauses.append("timing-void")
            support.update({
                "state": "not_established", "checks": checks, "reason": reason,
            })
            clauses.append("timing-wu-wei-harmony-case")
    return opening, clauses


def _static_break_day_rating(
    window: dict[str, Any], view: dict[str, Any], profile: dict[str, Any],
    support: list[dict[str, Any]], controls: list[dict[str, Any]], refs: tuple[str, ...],
    evidence: dict[str, Any],
) -> dict[str, Any] | None:
    day = window.get("dayReview")
    original = profile.get("状态摘要", {})
    month = view["plate"].get("month", {}).get("branch")
    if (
        not day or day["monthBranches"] != [month] or not original.get("月破")
        or not original.get("安静") or original.get("暗动") or original.get("日破")
        or day["changed"]
    ):
        return None
    base = day["primary"]
    if (
        base["inOriginalVoid"] or base["inDayVoid"] or not base["monthBroken"]
        or base["monthStrength"] not in {"旺", "相"}
        or any(p["状态"] not in {"inactive", "blocked"} for p in controls)
        or any(check["state"] != "inactive" for check in day["restraint"])
    ):
        return None
    if {fact["规则"] for fact in profile["无力事实"]} - {"月破", "日逢墓绝"}:
        return None
    lines = view["plate"]["lines"]
    for item in profile["结构条件"]:
        if item["关系"] == "日绝":
            continue
        if item["关系"] == "冲" and item["fact_id"].startswith("environment-月建-"):
            continue
        partner = _clash_partner(item, profile["爻位"])
        if (
            not partner or lines[partner - 1]["moving"]
            or lines[partner - 1]["primary"]["branch"] != month
        ):
            return None

    trigger, element = window["triggerBranch"], profile["五行"]
    day_element = window["triggerElement"]
    day_tomb = trigger == TOMB[element]
    fill = base["atValue"] and not day_tomb and trigger != ABSOLUTE[element]
    harmony_relief = (
        base["harmony"] and base["dayRelation"] == "生"
        and not (day_tomb or base["clash"] or trigger == ABSOLUTE[element])
    )
    direct = base["dayRelation"] == "生" and not (
        day_tomb or base["clash"] or base["harmony"] or trigger == ABSOLUTE[element]
    )
    repeat_clash = base["clash"] and trigger == month
    clash_tomb = repeat_clash and day_tomb
    tomb_observation = day_tomb and base["dayRelation"] == "同行" and not (
        base["clash"] or base["harmony"] or base["atValue"]
    )
    if not (fill or harmony_relief or direct or repeat_clash or tomb_observation):
        return None
    line_support = [p for p in support if p["源"] in {f"元神爻{i}" for i in range(1, 7)}]
    moving = [_candidate_moving_support(window, view, p) for p in line_support]
    effective_branches = {
        item["branch"] for item in moving if item["state"] == "effective"
        and any(check["type"] == "return_generation" for check in item["checks"])
    }
    cleared_paths = set()
    for path, item in zip(line_support, moving, strict=True):
        position, branch = item["position"], item["branch"]
        source_element = BRANCH_ELEMENT[branch]
        month_strength = strength_for_month(BRANCH_ELEMENT[month], source_element)
        if (
            branch in effective_branches and position in day["undisturbedStaticPositions"]
            and path["状态"] == "unresolved" and month_strength in {"休", "囚", "死"}
            and trigger != branch and not branch_relations(trigger, branch)
            and element_relation(day_element, source_element) not in {"生", "同行"}
            and all(s["关系"] == "飞伏定位" for s in path.get("结构条件", []))
        ):
            cleared_paths.add(path["源"])
            item.update({
                "state": "not_established",
                "checks": [{
                    "type": "weak_static_no_independent_support", "state": "not_established",
                    "monthStrength": month_strength,
                }],
                "reason": (
                    _ADVANCE["still_hidden"].format(position=position, branch=branch, source_element=source_element, month_strength=month_strength)
                ),
            })
    pending_paths = [path for path in window["conditions"]["current"]["unresolved_paths"]
                     if path.get("源") not in cleared_paths]
    support_names = {item["源"] for item in line_support}
    pending_support_only = all(p.get("源") in support_names for p in pending_paths)
    # Recheck whether the candidate day can re-activate a moving controller.
    day_activated_control = any(
        line["moving"] and element_relation(line["primary"]["element"], element) == "克"
        and (
            trigger == line["primary"]["branch"]
            or element_relation(day_element, line["primary"]["element"]) in {"生", "同行"}
            or any(r in {"冲", "合"}
                   for r, _ in branch_relations(trigger, line["primary"]["branch"]))
        )
        for line in lines
    )
    relief_resolved = fill or harmony_relief
    if pending_paths and not (
        pending_support_only and (effective_branches or relief_resolved)
    ):
        return None
    if day_activated_control and (pending_paths or harmony_relief or tomb_observation):
        return None
    usable = {"state": "effective" if relief_resolved or direct else "unresolved"}
    relief = {"state": "effective_for_day" if relief_resolved else "not_established"}
    target = base["branch"] + element
    policy, title, scope = STATIC_BREAK_DAY_POLICY, STATIC_BREAK_DAY_TITLE, STATIC_BREAK_DAY_SCOPE
    opening = None
    clauses = ["timing-rating-break-relief", "timing-rating-static-month-break"]
    if fill:
        reason = _ADVANCE["repair"].format(target=target)
        caption = _COPY["static_break_day_rating"].format(target)
        clauses += ["timing-static"]
    elif harmony_relief:
        source = trigger + day_element
        reason = _COPY["static_break_day_rating_2"].format(source, target)
        caption = _COPY["static_break_day_rating_3"].format(trigger, base['branch'], source, target)
        clauses += ["timing-harmony", "five-generation"]
    elif direct:
        source = trigger + window["triggerElement"]
        reason = (
            _ADVANCE["partial_support"].format(source=source, target=target)
        )
        caption = _COPY["static_break_day_rating_4"].format(source, target)
        clauses += ["strength-header", "five-generation"]
    elif clash_tomb:
        opening, tomb_clauses = _review_month_break_clash_tomb(window, view, moving, support)
        scope = _ADVANCE["tomb_policy"]
        reason = (
            _COPY["static_break_day_rating_5"].format(trigger, target, trigger, opening['reason'])
        )
        caption = _COPY["static_break_day_rating_6"].format(trigger, target)
        clauses += ["timing-strong", "timing-tomb", "timing-earth-tomb", *tomb_clauses]
        if trigger == "辰" and target == "戌土":
            clauses += [
                "timing-jian-repeat-month-break", "timing-sheng-heng-excess-storage",
                "timing-xu-chen-day-undo-harmony", "timing-qian-xiaochu-yin-month-selection",
            ]
    elif tomb_observation:
        if not effective_branches or pending_paths or any(
            item["state"] == "unresolved" for item in moving
        ):
            return None
        policy, title = STATIC_BREAK_TOMB_OBSERVATION_POLICY, _COPY["static_break_day_rating_7"]
        scope = _ADVANCE["tomb_no_repair"]
        caption = _COPY["static_break_day_rating_8"].format(trigger, element, target)
        reason = caption + _COPY["static_break_day_rating_9"]
        clauses += ["timing-earth-tomb", "timing-tomb-weak-restrained",
                    "timing-sheng-heng-excess-storage"]
    else:
        reason = caption = _COPY["static_break_day_rating_10"].format(target, trigger)
    grade = "有利" if relief_resolved or direct else "一般" if tomb_observation else None
    if repeat_clash:
        policy, title = STATIC_BREAK_REPEAT_CLASH_POLICY, _COPY["static_break_day_rating_11"]
        scope = (
            _ADVANCE["tomb_harmony"]
            + (scope if clash_tomb else "")
        )
        if not pending_paths and base["dayRelation"] != "生" and all(
            item["state"] == "not_established" for item in moving
        ):
            grade = "不利"
            usable = {"state": "not_established"}
            caption = _COPY["static_break_day_rating_12"].format(target, trigger)
            reason = caption + (f"{opening['reason']}实际入墓待裁。" if opening else "")
        elif not day_tomb and not pending_paths and effective_branches and all(
            item["state"] != "unresolved" for item in moving
        ):
            policy, title = STATIC_BREAK_SUPPORTED_CLASH_POLICY, _COPY["static_break_day_rating_13"]
            scope = _ADVANCE["broken_clash"]
            grade = "一般"
            caption = _COPY["static_break_day_rating_14"].format(target, trigger)
            reason = caption + _COPY["static_break_day_rating_15"]
        elif any(item["state"] == "effective" for item in moving) or base["dayRelation"] == "生":
            caption = _COPY["static_break_day_rating_16"].format(target, trigger)
            reason += _COPY["static_break_day_rating_17"]
            if pending_paths:
                reason += _COPY["static_break_day_rating_18"]
        else:
            reason += _COPY["static_break_day_rating_19"]
    support_notes = [item["reason"] for item in moving]
    if relief_resolved and pending_paths:
        support_notes.append(_ADVANCE["other_support"])
    if effective_branches:
        clauses += ["timing-yuan-return-generation", "five-generation"]
    if cleared_paths:
        clauses.append("timing-yuan-weak-static")
    if any(check["type"] == "static_day_broken" for item in moving for check in item["checks"]):
        clauses.append("timing-weak-static-day-clash")
        support_notes.append(_ADVANCE["weak_clash"])
    if any(check["type"] == "return_harmony" and check["baseAtValue"]
           for item in moving if item["state"] == "effective" for check in item["checks"]):
        support_notes.append(_ADVANCE["moving_active"])
    if support_notes:
        reason += "".join(support_notes)
    state = "rated" if grade else "unrated"
    wid = window["windowId"]
    ref = f"timing.rating.{wid}"
    decision = {
        "fill": {"matched": base["atValue"],
                 "state": "effective_for_day" if fill else "not_established"},
        "monthBreakRelief": relief, "usable": usable,
        "harmonyRelief": {"matched": base["harmony"],
                          "state": "effective_for_day" if harmony_relief else "not_established"},
        "directSupport": {"matched": base["dayRelation"] == "生",
                          "state": "effective" if direct or harmony_relief else "not_established"},
        "movingSupport": moving,
        "clash": {"matched": base["clash"],
                  "state": "effective" if repeat_clash else "not_established"},
        "tomb": {"matched": day_tomb, "state": "unresolved" if day_tomb else "not_established"},
        "excessStrength": "unresolved" if day_tomb else "not_applicable",
        "opposition": {"state": "not_established", "checkedLineCount": len(day["restraint"])},
    }
    if repeat_clash:
        decision["clash"]["retainsMonthBreak"] = True
    if tomb_observation:
        decision["tomb"]["weakAndRestrainedGate"] = "not_established"
        decision["tomb"]["missingEvidence"] = _COPY["static_break_day_rating_20"]
    if opening:
        decision["tombOpening"] = opening
        decision["tomb"]["weakAndRestrainedGate"] = "not_established"
        decision["tomb"]["missingEvidence"] = (
            _ADVANCE["missing_tomb_evidence"].format(trigger=trigger, target=target)
        )
    evidence[ref] = {
        "id": ref, "path": f"timing.windows[{wid}].dayDecision", "windowId": wid,
        "rule": policy,
        "facts": {"policyId": policy, "policyTitle": title,
                  "policyScope": scope, "reason": reason, "status": state,
                  "clause": clauses[0], "clauses": clauses, "decision": decision},
    }
    window["dayDecision"] = decision | {"evidenceId": ref}
    window["conditions"]["label"] = caption
    return field(state, grade, reason, (*refs, ref)) | {
        "productPolicy": {"policyId": policy, "title": title},
        "ratingCeiling": grade or "有利",
    }


def _rating(
    window: dict[str, Any], view: dict[str, Any], evidence: dict[str, Any],
) -> dict[str, Any]:
    use = view["useAnalysis"]
    current = window["conditions"]["current"]
    root = current["root_state"]
    refs: tuple[str, ...] = (window["evidenceIds"][0], "timing.rating")
    use_evidence = use["evidence"]
    root_refs = ("event.root",) if "event.root" in use_evidence else ()
    if window["granularity"] != "day":
        reason = "已定位节月触发，尚无适用的整节月利弊判据。"
        if window.get("rule") == TIMING_LABELS["timing-advance"]:
            reason = _ADVANCE["advance_pending"]
            refs += ("timing.rating.month",)
            if root not in {"rooted", "rootless"}:
                reason = _ADVANCE["advance_root"]
        return field("unrated", reason=reason, refs=(*refs, *root_refs))
    if use["event"]["targetRefs"] != [window["lineId"]]:
        return field("unrated", reason=_COPY["rating"], refs=refs)
    refs += tuple(ref for ref in ("event.root", "event.externalSupport", "event.restraint")
                  if ref in use_evidence)
    support = use_evidence.get("event.externalSupport", {}).get("facts", [])
    controls = use_evidence.get("event.restraint", {}).get("facts", [])
    paths = [*support, *controls]
    pending_paths = [
        f'{p["源"]}作用资格未定' for p in paths
        if p["状态"] not in {"effective", "inactive", "blocked"}
    ]
    pending_structures = dict.fromkeys(
        f'{p["源"]}·{item["关系"]}' for p in paths for item in p.get("结构条件", [])
        if item.get("资格状态") == "unresolved" or item.get("顺序状态") == "unresolved"
    )
    day = window.get("dayReview")
    if day:
        refs += (day["evidenceId"],)
    if not (current["unresolved_paths"] or pending_paths) and (
        direct := _direct_support_rating(window, view, support, controls, refs, evidence)
    ):
        return direct
    if result := _static_break_day_rating(
        window, view, use_evidence.get("event.profile", {}).get("facts", {}),
        support, controls, refs, evidence,
    ):
        return result
    active_support = [p for p in support if p["状态"] == "effective"]
    calendar_controls = [
        p for p in controls if p["状态"] == "effective" and p["源"] in {"月建", "日辰"}
    ]
    line_controls = [
        p for p in controls if p["状态"] == "effective"
        and p["源"].removeprefix("忌神爻") in {"1", "2", "3", "4", "5", "6"}
        and p["源"].startswith("忌神爻")
    ]
    blockers = []
    if root not in {"rooted", "rootless"}:
        blockers.append("用神根气未定")
    if current["unresolved_paths"] or pending_paths or pending_structures:
        details = "、".join(dict.fromkeys([*pending_paths, *pending_structures]))
        note = f"（{details}）" if details else ""
        blockers.append(_COPY["rating_2"].format(note))
    if len(line_controls) != 1:
        blockers.append(_COPY["rating_3"] if not line_controls else _COPY["rating_4"])
    if blockers:
        reason = "；".join(blockers) + "。"
        profile = use_evidence.get("event.profile", {}).get("facts", {})
        if active_support and (
            checks := _static_break_harmony_support(window, view, profile, active_support)
        ):
            sources = "、".join(f"第{c['position']}爻{c['branch']}{c['element']}" for c in checks)
            trigger, target = window["triggerBranch"], profile["地支"]
            reason = (
                _ADVANCE["pending_harmony"].format(trigger=trigger, target=target, sources=sources) + reason
            )
            source_count = sum(path["源"].startswith("元神爻") for path in active_support)
            rescue = (
                _static_break_harmony_rescue(window, view, profile, checks, controls)
                if source_count == 1 and not pending_paths else None
            )
            if rescue:
                reason = rescue["reason"]
            ref = f"timing.rating.{window['windowId']}"
            clauses = ["timing-rating-break-relief", "timing-rating-static-month-break",
                       "five-generation"]
            if rescue:
                clauses += ["moving-static", "five-control"]
            evidence[ref] = {
                "id": ref, "path": f"timing.windows[{window['windowId']}].strength",
                "windowId": window["windowId"],
                "rule": STATIC_BREAK_RESCUE_POLICY if rescue else STATIC_BREAK_HARMONY_POLICY,
                "facts": {
                    "policyId": STATIC_BREAK_HARMONY_POLICY, "policyTitle": _COPY["static_break_harmony_pressure"],
                    "policyScope": STATIC_BREAK_HARMONY_SCOPE, "policyStatus": "not_applied",
                    "reason": reason, "clause": clauses[0], "clauses": clauses,
                    "harmonyRelief": {"matched": True, "status": "unresolved"},
                    "candidateSupport": checks,
                    **(rescue or {}),
                    "status": "rated" if rescue else "unrated",
                },
            }
            refs += (ref,)
            if rescue:
                window["conditions"]["label"] = (
                    _COPY["rating_5"].format(trigger, window['triggerLabel'])
                )
                return field("rated", RATING_LABELS["neutral"], reason, refs) | {
                    "productPolicy": {"policyId": STATIC_BREAK_RESCUE_POLICY,
                                      "title": rescue["policyTitle"]},
                }
        policy = evidence.get(DUAL_ADVANCE_REF, {}).get("facts", {})
        if policy.get("status") == "not_applied":
            reason = policy["eligibilityReason"] + reason
            refs += (DUAL_ADVANCE_REF,)
            calendar_refs = {"日辰": "event.day", "月建": "event.month"}
            refs += tuple(calendar_refs[path["源"]] for path in calendar_controls
                          if calendar_refs[path["源"]] in use_evidence)
        return field("unrated", reason=reason, refs=refs)

    source = line_controls[0]["源"]
    position = source.removeprefix("忌神爻")
    branch = view["plate"]["lines"][int(position) - 1]["primary"]["branch"]
    trigger = window["triggerBranch"]
    trigger_element = window["triggerElement"]
    relation = element_relation(trigger_element, BRANCH_ELEMENT[branch])
    profile = use_evidence.get("event.profile", {}).get("facts", {})
    target = profile.get("地支")
    target_relation = element_relation(trigger_element, BRANCH_ELEMENT[target]) if target else None
    state, value = "rated", None
    clauses = []
    break_policy = None
    if root == "rooted" and active_support and relation == "克":
        value, clauses = RATING_LABELS["favorable"], ["timing-rating-relief"]
        reason = _ADVANCE["restrained_source"].format(source=source, branch=branch)
    elif root == "rootless" and not active_support and (
        relation == "生" or (relation == "同行" and target_relation == "克")
    ):
        value = RATING_LABELS["unfavorable"]
        clauses = ["timing-rating-pressure", "timing-controller-line"]
        if relation == "生":
            reason = _ADVANCE["supported_opponent"].format(source=source, branch=branch)
        else:
            reason = (
                _ADVANCE["same_element"].format(source=source, branch=branch)
            )
        if profile.get("状态摘要", {}).get("月破") and target and (
            trigger == target or ("合", "bidirectional") in branch_relations(trigger, target)
        ):
            clauses.append("timing-rating-break-relief")
            break_policy = _static_break_harmony_pressure(
                window, view, profile, int(position), support,
            )
            if break_policy:
                clauses.append("timing-rating-static-month-break")
                reason = break_policy["reason"]
            else:
                state, value = "unrated", None
                relief = "填实" if trigger == target else "逢合"
                reason = (
                    _ADVANCE["conflict"].format(trigger=trigger, target=target, element=BRANCH_ELEMENT[target], relief=relief)
                )
        elif (
            relation == "生" and ("合", "bidirectional") in branch_relations(trigger, branch)
        ):
            state, value = "unrated", None
            reason = _COPY["rating_6"].format(trigger, source, branch)
    else:
        reason = _COPY["rating_7"]
        if root == "rootless" and not active_support:
            reason = (
                _COPY["rating_8"].format(source, branch)
            )
        return field("unrated", reason=reason, refs=refs)
    evidence_ref = f"timing.rating.{window['windowId']}"
    evidence[evidence_ref] = {
        "id": evidence_ref, "path": f"timing.windows[{window['windowId']}].strength",
        "windowId": window["windowId"],
        "rule": STATIC_BREAK_HARMONY_POLICY if break_policy else TIMING_ASSESSMENT_VERSION,
        "facts": {"clause": clauses[0], "clauses": clauses, "status": state, "reason": reason,
                  "rootState": root, "controller": source, "controllerBranch": branch,
                  "triggerBranch": trigger, "relation": relation, "targetBranch": target,
                  "targetRelation": target_relation, "supportPaths": active_support,
                  "controlPath": line_controls[0], "calendarControlPaths": calendar_controls,
                  **(break_policy or {})},
    }
    strength = field(state, value, reason, (*refs, evidence_ref))
    if break_policy:
        strength["productPolicy"] = {
            "policyId": STATIC_BREAK_HARMONY_POLICY, "title": break_policy["policyTitle"],
        }
    return strength


def _review_months(windows: list[dict[str, Any]], observation: dict[str, Any],
                   evidence: dict[str, Any]) -> None:
    day_groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for window in windows:
        if window["granularity"] == "day":
            key = (window["lineId"], window["startAt"], window["endExclusive"])
            day_groups.setdefault(key, []).append(window)
    cast_at = datetime.fromisoformat(observation["castAt"])
    for window in windows:
        if window["granularity"] != "month":
            continue
        start, stop = _bounds(window)
        reviewed: list[dict[str, Any]] = []
        applied_methods = set()
        for (line_id, _, _), group in day_groups.items():
            if line_id != window["lineId"]:
                continue
            begin, end = _bounds(group[0])
            segment = _intersection(start, stop, max(cast_at, begin), end)
            if not segment:
                continue
            grades = {day["strength"]["value"] for day in group}
            grade = next(iter(grades)) if len(grades) == 1 else None
            if grade:
                for day in group:
                    decision = evidence.get(f"timing.rating.{day['windowId']}", {})
                    facts = decision.get("facts", {})
                    applied_methods.add((
                        day["rule"], day["triggerLabel"], day["triggerBranch"],
                        decision.get("rule"), tuple(facts.get("clauses", ())), facts.get("stage"),
                    ))
            reviewed.append({
                **segment, "state": "rated" if grade else "unresolved",
                "rating": grade, "windowIds": [day["windowId"] for day in group],
            })
        segments: list[dict[str, Any]] = []
        cursor = start
        if cursor < min(cast_at, stop):
            segments.append({**_interval(cursor, min(cast_at, stop)), "state": "before_cast",
                             "rating": None, "windowIds": []})
            cursor = min(cast_at, stop)
        for segment in sorted(reviewed, key=_bounds):
            lower, upper = _bounds(segment)
            if cursor < lower:
                segments.append({**_interval(cursor, lower), "state": "unreviewed",
                                 "rating": None, "windowIds": []})
            segments.append(segment)
            cursor = upper
        if cursor < stop:
            segments.append({**_interval(cursor, stop), "state": "unreviewed",
                             "rating": None, "windowIds": []})
        grades = {item["rating"] for item in segments}
        known = grades - {None}
        fully_rated = None not in grades
        same_method = len(applied_methods) == 1
        grade = next(iter(known)) if fully_rated and len(known) == 1 and same_method else None
        state = ("uniform" if grade else "mixed" if fully_rated or len(known) > 1
                 else "partial" if known else "unrated")
        reason = {
            "uniform": "整节月各分段作用已审且同档，整段可评级。",
            "mixed": "节月内已评日窗的强度或成立条件不同，分段查看，整节月无统一评级。",
            "partial": "节月内已有日窗评级，其余时段的作用尚缺判断，整节月待评。",
            "unrated": "节月内尚缺可用的日级作用裁决，整节月待评。",
        }[state]
        wid = window["windowId"]
        ref = f"timing.monthReview.{wid}"
        window["monthReview"] = {"state": state, "reason": reason, "segments": segments,
                                 "evidenceId": ref}
        evidence[ref] = {
            "id": ref, "path": f"timing.windows[{wid}].monthReview", "windowId": wid,
            "rule": GRAIN_PRIORITY_POLICY,
            "facts": {"reason": reason, "policyId": GRAIN_PRIORITY_POLICY,
                      "segments": segments, "state": state},
        }
        strength = window["strength"]
        window["strength"] = field(
            "rated" if grade else "unrated", grade, strength["reason"] + reason,
            (*strength["evidenceIds"], ref),
        )


def _priority(windows: list[dict[str, Any]]) -> tuple[dict[str, Any], str | None]:
    periods: dict[tuple[str, str], dict[str, Any]] = {}
    for window in windows:
        key = (window["startAt"], window["endExclusive"])
        group = periods.setdefault(key, {
            "startAt": key[0], "endExclusive": key[1], "deadline": window["deadline"],
            "granularity": window.get("granularity", "day"),
            "windowIds": [], "ratings": [], "stages": [], "ceilings": [],
        })
        group["windowIds"].append(window["windowId"])
        group["ratings"].append(window["strength"]["value"])
        group["ceilings"].append(window["strength"].get("ratingCeiling")
                                 or window["strength"]["value"] or "较强")
        group["stages"].append(window["strength"].get("productPolicy", {}).get("stage"))

    tiers: dict[str, list[dict[str, Any]]] = {state: [] for state in LIMIT_LABELS}
    for group in periods.values():
        ratings = set(group.pop("ratings"))
        group["rating"] = ratings.pop() if len(ratings) == 1 else None
        group["ratingCeiling"] = max(group.pop("ceilings"), key=RATING_ORDER.__getitem__)
        stages = set(group.pop("stages"))
        if len(stages) == 1 and None not in stages:
            group["productStage"] = stages.pop()
        tiers[group["deadline"]["status"]].append(group)
    eligible = tiers["within"] + tiers["partial"]
    grain = "day" if any(item["granularity"] == "day" for item in eligible) else "month"
    comparable = [item for item in eligible if item["granularity"] == grain]
    favorable = [
        item for item in comparable
        if item["rating"] in {"有利", "较强"} and item.get("productStage") != "changed_follow_up"
    ]
    stronger = [item for item in favorable if item["rating"] == "较强"]
    leading = stronger or favorable
    front = RATING_ORDER[leading[0]["rating"]] if leading else RATING_ORDER["有利"]
    unrated = sum(item["rating"] is None and RATING_ORDER[item["ratingCeiling"]] >= front
                  for item in comparable)
    tie_break = None
    if (
        not unrated and not stronger and len(leading) > 1
        and all(item["deadline"]["status"] == "within" for item in leading)
    ):
        by_id = {item["windowId"]: item for item in windows}
        fill, supported, harmonized = [], [], []
        for group in leading:
            members = [by_id[wid] for wid in group["windowIds"]]
            if any(w["strength"].get("productPolicy", {}).get("policyId")
                   != STATIC_BREAK_DAY_POLICY for w in members):
                continue
            if all(w["dayDecision"]["fill"]["state"] == "effective_for_day"
                   and w["dayDecision"]["usable"]["state"] == "effective" for w in members):
                fill.append(group)
            elif all(w["dayDecision"]["harmonyRelief"]["state"] == "effective_for_day"
                     and w["dayDecision"]["usable"]["state"] == "effective" for w in members):
                harmonized.append(group)
            elif all(w["dayDecision"]["directSupport"]["state"] == "effective"
                     and w["dayDecision"]["monthBreakRelief"]["state"] == "not_established"
                     for w in members):
                supported.append(group)
        alternatives = [*harmonized, *supported]
        if len(fill) == 1 and len(alternatives) == len(leading) - 1:
            leading = fill
            tie_break = {
                "policyId": (
                    STATIC_BREAK_HARMONY_PRIORITY_POLICY if harmonized
                    else STATIC_BREAK_PRIORITY_POLICY
                ),
                "reason": (
                    _ADVANCE["day_preference"]
                    if harmonized else STATIC_BREAK_PRIORITY_REASON
                ),
                "runnerUpWindowIds": [item["windowIds"][0] for item in alternatives],
            }
    primary = None
    if (
        len(leading) == 1 and leading[0]["deadline"]["status"] == "within"
        and not unrated
    ):
        primary = leading[0]["windowIds"][0]
    blockers = []
    if not eligible:
        blockers.append("没有与观察时段重合的候选。")
    else:
        if unrated:
            blockers.append(f"与观察时段重合的 {unrated} 段尚未评级。")
        if len(stronger) > 1:
            blockers.append("较强时段多于一段，缺少同级排序依据。")
        elif stronger and stronger[0]["deadline"]["status"] != "within":
            blockers.append("较强时段只与所问时段部分重合，主窗口未定。")
        elif not any(item["deadline"]["status"] == "within" for item in leading):
            if any(item.get("productStage") == "changed_follow_up" for item in eligible):
                blockers.append(_ADVANCE["follow_up"])
            else:
                blockers.append("期限内尚无已判有利的时段。")
        elif len(leading) > 1:
            blockers.append("有利时段多于一段，缺少进一步的排序依据。")
    policy_applied = any(item.get("productStage") for item in eligible)
    refs = ["timing.priority", DUAL_ADVANCE_REF] if policy_applied else ["timing.priority"]
    return {
        "ruleVersion": TIMING_ASSESSMENT_VERSION,
        "policyId": tie_break["policyId"] if tie_break else GRAIN_PRIORITY_POLICY,
        "comparisonGranularity": grain if eligible else None,
        "reason": ("按期限内、部分重合、期限外分组。同组按时间列出，同一时段合并展示。"
                   "所问时段有日窗时，主窗口仅在日窗中比较；节月另展示。"
                   "待评同粒度时段可达到当前最高档时，仍待裁。"
                   + ("主窗口排序按产品约定将较强排在有利之前。" if stronger else "")
                   + (_ADVANCE["fill_preference"]
                      if policy_applied else "")
                   + (tie_break["reason"] if tie_break else "")),
        "tiers": tiers,
        "tieBreak": tie_break,
        "primaryBlockers": blockers,
        "evidenceIds": refs,
    }, primary


def _series(
    windows: list[dict[str, Any]], observation: dict[str, str] | None,
) -> list[dict[str, Any]]:
    if not windows:
        return []
    first = _bounds(windows[0])[0]
    month = first.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    intervals = [(item, *_bounds(item)) for item in windows]
    by_id = {item["windowId"]: item for item in windows}
    last = max(end for _, _, end in intervals)
    years: dict[int, list[dict[str, Any]]] = {}
    while month < last:
        end = _next_month(month)
        marks = []
        for item, start, stop in intervals:
            intersection = _intersection(start, stop, month, end)
            if intersection:
                overlap = item["deadline"]["overlap"]
                marks.append({
                    "windowId": item["windowId"], **intersection,
                    "overlap": _intersection(*_bounds(overlap), month, end) if overlap else None,
                })
        grades = {by_id[mark["windowId"]]["strength"]["value"] for mark in marks}
        grade = grades.pop() if len(grades) == 1 else None
        years.setdefault(month.year, []).append({
            "month": month.month,
            "status": "rated" if grade else "unrated" if marks else "no_candidate",
            "grade": grade,
            **_interval(month, end),
            "observation": (
                _intersection(*_bounds(observation), month, end) if observation else None
            ),
            "segments": marks,
        })
        month = end
    return [{"year": year, "months": months} for year, months in years.items()]


def _basis(view: dict[str, Any], windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    use = view.get("useAnalysis", {})
    target = use.get("event", {}).get("target", {})
    selected = target.get("value")
    factors = use.get("factors", {})
    root = factors.get("rootSupport", {})
    strength = factors.get("strength", {})
    strength_value = strength.get("value")
    use_text = target.get("reason", "需先明确事项取用。")
    if selected:
        use_text = selected["display"] + "。" + (
            strength_value["label"] + "。" if strength_value else ""
        )
        if root.get("value") and root.get("status") != "ready":
            use_text += root["value"]["label"] + "。"
        elif root.get("reason") and root.get("status") != "ready":
            use_text += root["reason"]
    use_refs = [
        ref for slot in (target, strength, root) for ref in slot.get("evidenceIds", [])
    ]

    evolution = view.get("evolution", {})
    move = evolution.get("movingSummary", {})
    roles = evolution.get("shiYing", {}).get("summary", {})
    plate = view["plate"]
    calendar_text = []
    calendar_refs = []
    for key, label in (("day", "日辰"), ("month", "月建")):
        factor = factors.get(f"{key}Effect", {})
        value = factor.get("value")
        calendar_text.append(value["label"] if value else f"{label}{plate[key]['display']}")
        calendar_refs.extend(factor.get("evidenceIds", []))
    movement_text = move.get("value", view["overview"]["movingSummary"])
    role_text = roles.get("value")
    if role_text is None:
        lines = {item["lineId"]: item["primary"] for item in plate["lines"]}
        shi, ying = (lines[plate["roles"][k]["lineId"]] for k in ("shi", "ying"))
        role_text = (f"世爻{shi['displayName']}（{shi['relativeDisplay']}），"
                     f"应爻{ying['displayName']}（{ying['relativeDisplay']}）。")
    slots = [
        ("use", use_text, use_refs),
        ("movement", movement_text, move.get("evidenceIds", [])),
        ("calendar", "。".join(calendar_text) + "。" + CALENDAR_NOTE, calendar_refs),
        ("roles", role_text, roles.get("evidenceIds", [])),
    ]
    result = []
    for key, text, refs in slots:
        matches = [item for item in windows if key in item["basisIds"]]
        result.append({
            "id": key, "label": BASIS_LABELS[key], "text": text,
            "status": "applied" if matches else "not_applied",
            "reason": None if matches else _COPY["basis"],
            "windowIds": [item["windowId"] for item in matches],
            "evidenceIds": list(dict.fromkeys([
                f"timing.basis.{key}", *refs, *(item["evidenceIds"][0] for item in matches)
            ])),
        })
    return result


def project_timing(
    chart: dict[str, Any], view: dict[str, Any],
    context: FrontendUseContext | None, event_condition: str | None,
) -> dict[str, Any]:
    cast = datetime.fromisoformat(view["cast"]["effectiveAt"]).astimezone(UTC_PLUS_8)
    observation, status, reason = _observation(view["targetTime"], cast)
    use = view.get("useAnalysis", {})
    target = use.get("event", {}).get("target", {})
    evidence: dict[str, Any] = {
        "timing.observation": {"id": "timing.observation", "path": "targetTime",
                               "facts": observation or view["targetTime"]},
    }
    raw: dict[str, Any] = {}
    windows: list[dict[str, Any]] = []
    if status == "ready":
        if context is None or target.get("status") != "ready":
            status = {"unresolved": "use_unresolved"}.get(target.get("status"), "needs_input")
            if target.get("status") in ("conflict", "unsupported"):
                status = target["status"]
            reason = target.get("reason", "应期需先明确事项取用。")
        else:
            assert observation is not None
            inquiry, roles = context.professional_inputs()
            request = ProfessionalTimingInquiry(
                subject=inquiry.subject, scene_details=inquiry.scene_details,
                question_time=cast, window_end=_bounds(observation["effective"])[1],
                event_condition=event_condition,
            )
            try:
                raw = timing_candidates_from_chart(chart, request, roles).get("timing", {})
            except TimingCandidatesError as exc:
                status, reason = "calculation_unavailable", "当前盘或历法边界无法生成完整应期窗口。"
                evidence["timing.error"] = {"id": "timing.error", "facts": str(exc)}
            else:
                for index, candidate in enumerate(raw.get("candidates", [])):
                    windows.append(_window(candidate, view, observation, raw, index, evidence))
                windows.sort(key=lambda item: (*_bounds(item), item["windowId"]))
                if not raw or raw["status"] == "not_evaluated":
                    status, reason = "use_unresolved", "事项作用链尚未满足应期求值条件。"
                elif windows and (raw["conflicts"] or raw["insufficient_conditions"]):
                    status = "bounded_unresolved"
                    reason = _ADVANCE["pending_condition"]
                elif windows:
                    status, reason = "candidates", "已列现有规则触发的候选窗口。"
                elif raw["insufficient_conditions"]:
                    status, reason = "condition_insufficient", "条件证据不足，本次未生成候选窗口。"
                else:
                    status = "no_candidate"
                    reason = (
                        _COPY["project_timing"]
                        if raw["targets"] and all(not t.get("selected_line_position")
                                                  for t in raw["targets"])
                        else "本次观察条件下，现有规则未生成候选窗口。"
                    )
    basis = _basis(view, windows)
    for item in basis:
        evidence_id = f"timing.basis.{item['id']}"
        evidence[evidence_id] = {
            "id": evidence_id, "path": f"timing.basis.{item['id']}",
            "facts": {"chartSha256": view["chartSha256"], "text": item["text"],
                      "windowIds": item["windowIds"]},
        }
    evidence["timing.conditions"] = {
        "id": "timing.conditions",
        "path": "timing_candidates.timing",
        "facts": {
            key: raw.get(key)
            for key in ("status", "scene", "targets", "conflicts", "insufficient_conditions")
        },
    }
    counts = {
        key: sum(item["deadline"]["status"] == key for item in windows) for key in LIMIT_LABELS
    }
    window_ids = [item["windowId"] for item in windows]
    review = _root_review(view)
    dual_void = _dual_void_review(chart, view, review, windows, evidence)
    if review is not None:
        review["dualVoid"] = dual_void
    priority, primary_id = None, None
    if windows:
        day_windows = [item for item in windows if item["granularity"] == "day"]
        if day_windows:
            earliest = min(_bounds(item)[0] for item in day_windows)
            latest = max(_bounds(item)[1] for item in day_windows)
            calendar = (
                _month_boundaries(earliest, latest)
                if 1900 <= earliest.year <= latest.year <= 2100 else []
            )
            for item in day_windows:
                item["dayReview"] = _candidate_day_review(item, chart, view, calendar, evidence)
        evidence["timing.rating"] = {
            "id": "timing.rating", "path": "timing.windows[].strength",
            "rule": TIMING_ASSESSMENT_VERSION,
            "facts": {"reason": _ADVANCE["single_opponent"]
                      + GENERAL_RATING_LIMIT},
        }
        if any(item["granularity"] == "month" and item["rule"] == TIMING_LABELS["timing-advance"]
               for item in windows):
            evidence["timing.rating.month"] = {
                "id": "timing.rating.month", "path": "timing.windows[].strength",
                "rule": TIMING_ASSESSMENT_VERSION,
                "facts": {"reason": ADVANCE_MONTH_LIMIT, "status": "trigger_only"},
            }
        _apply_dual_advance_policy(windows, view, dual_void, evidence)
        for item in windows:
            if "productPolicy" not in item["strength"]:
                item["strength"] = _rating(item, view, evidence)
        _review_months(windows, observation, evidence)
        priority, primary_id = _priority(windows)
        evidence["timing.priority"] = {
            "id": "timing.priority", "path": "timing.priority", "rule": priority["policyId"],
            "facts": priority,
        }
    product_policy = evidence.get(DUAL_ADVANCE_REF, {}).get("facts", {})
    static_break_refs = [
        f"timing.rating.{item['windowId']}" for item in windows
        if item["deadline"]["status"] != "outside"
        and item["strength"].get("productPolicy", {}).get("policyId")
        in {STATIC_BREAK_HARMONY_POLICY, STATIC_BREAK_RESCUE_POLICY}
    ]
    strong_refs = [
        f"timing.rating.{item['windowId']}" for item in windows
        if item["deadline"]["status"] != "outside" and item["strength"]["value"] == "较强"
    ]
    if windows:
        if product_policy.get("status") == "applied":
            reason = _COPY["project_timing_2"]
        elif product_policy.get("eligibilityReason"):
            reason = product_policy["eligibilityReason"]
        if static_break_refs:
            reason += _COPY["project_timing_3"]
        if strong_refs:
            reason += _ADVANCE["supported_window"]
        counts_text = "、".join(f"{LIMIT_LABELS[k]} {v} 条" for k, v in counts.items())
        summary = f"共有 {len(windows)} 条规则候选，{counts_text}。{reason}"
    else:
        summary = reason
    summary_refs = (
        "timing.observation", "timing.conditions", *target.get("evidenceIds", []),
        *(("timing.error",) if "timing.error" in evidence else ()),
        *(ref for ref in (
            "timing.rating", "timing.rating.month", "timing.priority", DUAL_ADVANCE_REF,
        ) if ref in evidence),
        *static_break_refs, *strong_refs,
        *(item["evidenceIds"][0] for item in windows),
    )
    primary_window = next((item for item in windows if item["windowId"] == primary_id), None)
    primary_reason = "".join(priority["primaryBlockers"]) if priority else ""
    primary_refs = ("timing.priority",)
    if product_policy.get("eligibilityReason"):
        primary_reason = product_policy["eligibilityReason"] + primary_reason
        primary_refs += (DUAL_ADVANCE_REF,)
    if (
        dual_void and dual_void["advanceOrder"] and review and review["state"] == "mixed_unresolved"
        and DUAL_ADVANCE_REF not in evidence
        and dual_void["restraint"]
        and all(row["state"] == "inactive" for row in dual_void["restraint"])
    ):
        primary_reason += _ADVANCE["pending_advance"]
    if primary_window:
        strength = primary_window["strength"]
        policy_id = strength.get("productPolicy", {}).get("policyId")
        if priority and (tie_break := priority["tieBreak"]):
            primary_reason = tie_break["reason"]
        elif policy_id == DUAL_ADVANCE_POLICY:
            primary_reason = _ADVANCE["preferred_window"]
        elif strength["value"] == "较强":
            primary_reason = "所问时段内，这一段完整落入期限且是唯一最高评级，优先留意。"
        else:
            primary_reason = "与期限重合的时段均已评级，只有这个完整落在期限内的时段可优先留意。"
        primary = field(
            "ready", primary_id, primary_reason, ("timing.priority", *strength["evidenceIds"]),
        )
    elif priority:
        primary = field("unranked", reason=primary_reason, refs=primary_refs)
    else:
        primary = field("not_applicable", reason="当前无候选可选为主要窗口。")
    rated = {item["strength"]["value"] for item in windows}
    graph_status = status
    if windows:
        if rated == {None}:
            graph_status = "unrated"
        else:
            graph_status = "partially_rated" if None in rated else "rated"
    legend = [{"id": key, "label": value} for key, value in RATING_LABELS.items() if value in rated]
    if None in rated:
        legend.append({"id": "unrated", "label": "规则候选 · 暂无评级"})
    legend.append({"id": "no_candidate", "label": "该月无已列候选"})
    return {
        "schemaVersion": TIMING_VIEW_VERSION,
        "chartSha256": view["chartSha256"],
        "plateRef": "plate",
        "status": status,
        "engineStatus": raw.get("status"),
        "engineRuleVersion": raw.get("rule_version"),
        "windowPolicy": raw.get("window_policy"),
        "observation": observation,
        "summary": field(status, summary, reason, summary_refs),
        "primaryWindowId": primary_id,
        "primaryDisplay": primary_window["dateDisplay"] if primary_window else None,
        "primary": primary,
        "highlight": primary_window["strength"] if primary_window else field(
            primary["status"], reason=UNRATED if windows else primary["reason"],
        ),
        "priority": priority,
        "rootReview": review,
        "candidateWindowIds": window_ids,
        "windows": {item["windowId"]: item for item in windows},
        "graph": {
            "status": graph_status,
            "timezone": "UTC+8",
            "legend": legend,
            "summary": (
                "公历月用于定位，横条为完整候选，深色为与有效观察区间的交集。" + CALENDAR_NOTE
            ),
            "generalRatingNote": GENERAL_RATING_LIMIT if windows else None,
            "series": _series(windows, observation["effective"] if observation else None),
        },
        "nodes": [{"windowId": wid} for wid in window_ids],
        "basis": basis,
        "evidence": evidence,
        "counts": counts,
        "conflicts": raw.get("conflicts", []),
        "insufficientConditions": raw.get("insufficient_conditions", []),
    }
