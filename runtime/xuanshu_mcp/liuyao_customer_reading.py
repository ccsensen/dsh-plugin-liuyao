"""Customer wording from adjudicated Liuyao facts and date windows."""

from __future__ import annotations

from liuyao.timing_labels import TIMING_LABELS

from datetime import date, datetime, time, timedelta
from typing import Any

from .liuyao_basic_relations import BRANCH_ELEMENT
from .liuyao_frontend_timing import (
    DUAL_ADVANCE_POLICY,
    STATIC_BREAK_HARMONY_POLICY,
    STATIC_BREAK_HARMONY_PRIORITY_POLICY,
    STATIC_BREAK_PRIORITY_POLICY,
    STATIC_BREAK_RESCUE_POLICY,
    STATIC_BREAK_SUPPORTED_CLASH_POLICY,
    STATIC_BREAK_TOMB_OBSERVATION_POLICY,
)
from liuyao.assets import reading_copy

_COPY = reading_copy("customer")

FAVORABLE = {"有利", "较强"}
RATED_POLICY_READINGS = {
    STATIC_BREAK_HARMONY_POLICY: (
        _COPY["policy_harmony"], _COPY["policy_harmony_2"],
    ),
    STATIC_BREAK_RESCUE_POLICY: (
        _COPY["policy_relief"], _COPY["policy_relief_2"],
    ),
    STATIC_BREAK_SUPPORTED_CLASH_POLICY: (
        _COPY["policy_clash"], _COPY["policy_clash_2"],
    ),
    STATIC_BREAK_TOMB_OBSERVATION_POLICY: (
        _COPY["policy_tomb"], _COPY["policy_clash_2"],
    ),
}
INPUT_COPY = {
    "consultation": "是问自己还是代别人问",
    "scene": "具体想问哪件事",
    "event_focus": "最想知道这件事的哪一方面",
    "focus_basis": "最想知道这件事的哪一方面",
    "proxy_relation_class": "你和代问对象是什么关系",
    "proxy_subject_focus": "你代谁问这件事",
}


def missing_input_copy(use: dict[str, Any]) -> str:
    fields = dict.fromkeys(INPUT_COPY[item["field"]] for item in use["missingFields"])
    return f"请补充{'、'.join(fields)}。" if fields else ""


def _matter_copy(
    use: dict[str, Any], event: str | None, grades: set[str],
) -> str | None:
    if use["event"]["target"]["status"] != "ready":
        return None
    factors = use["factors"]
    root = (factors["rootSupport"]["value"] or {}).get("rootState")
    supporting = (factors["externalSupport"]["value"] or {}).get("effectiveSources")
    restraint = (factors["restraint"]["value"] or {}).get("effectiveSources")
    self_arrival = (
        event == "本人抵达目的地"
        and use.get("scene") == "travel" and use.get("consultation") == "self"
    )
    if root == "rootless" and restraint:
        if self_arrival:
            return _COPY["arrival_weak"]
        return _COPY["progress_weak"]
    if grades & FAVORABLE:
        if self_arrival:
            return _COPY["arrival"]
        if event == "收到明确录用通知" and use.get("scene") == "job_application":
            return _COPY["offer"]
        if event:
            return _COPY["matter_copy"].format(event)
        return _COPY["matter_copy_2"]
    if supporting and restraint:
        return _COPY["matter_copy_3"]
    if supporting:
        return _COPY["matter_copy_4"]
    if restraint:
        return _COPY["matter_copy_5"]
    return None


def _evolution_copy(
    use: dict[str, Any], plate: dict[str, Any], matter: str | None, favorable_window: bool,
    primary: dict[str, Any] | None,
) -> tuple[str | None, str | None, str]:
    target = use["event"]["target"]
    if target["status"] != "ready":
        return None, None, ""
    factors = use["factors"]
    support_factor = factors["externalSupport"]
    support = (support_factor["value"] or {}).get("effectiveSources")
    restraint = (factors["restraint"]["value"] or {}).get("effectiveSources")
    season = (factors["seasonSupport"]["value"] or {}).get("receivesSeasonSupport")
    month_break = any(
        source["kind"] == "primary_line" and source["baseLineComparison"].get("月破")
        for source in target["value"]["sources"]
    )
    labels = {
        f"{role}爻{line['position']}": line["primary"]["displayName"]
        for line in plate["lines"] for role in ("元神", "忌神")
    }
    labels.update({"日辰": "日辰", "月建": "月建"})
    root = (factors["rootSupport"]["value"] or {}).get("rootState")
    if root == "rootless" and restraint:
        labels["日辰"] = "起卦日"
        sources = "和".join(dict.fromkeys(labels[key] for key in restraint if key in labels))
        pressure = _COPY["pressure"].format(sources) if sources else _COPY["pressure_2"]
        if month_break:
            pressure = _COPY["month_break"] + pressure
        lead = matter or _COPY["pressure_outcome"]
        support_copy = ""
        support_value = support_factor["value"] or {}
        if (
            support_factor["status"] in ("no_effective_source", "inactive")
            and not support_value.get("pendingSources")
        ):
            support_copy = _COPY["unsupported"] if season else _COPY["unsupported_2"]
        reasons = pressure + support_copy
        return f"{lead}{pressure}", f"{lead}{reasons}", reasons

    policy = (primary["strength"].get("productPolicy") or {}) if primary else {}
    if (
        matter and primary and policy.get("policyId") == DUAL_ADVANCE_POLICY
        and policy.get("stage") == "base_activated"
    ):
        pillar = (primary.get("dayReview") or {}).get("dayPillar")
        day = _COPY["evolution_copy"].format(pillar) if pillar else "主窗口"
        condition = _COPY["main_day"].format(day)
        season_copy = _COPY["in_season"] if season else ""
        limitation = _COPY["dual_void"]
        reasons = season_copy + limitation + condition
        return f"{matter}{condition}", f"{matter}{reasons}", reasons

    names = "、".join(dict.fromkeys(labels[key] for key in (support or ()) if key in labels))
    help_copy = _COPY["supported"] if support else None
    if names:
        help_copy = _COPY["support_from"].format(names)
    elif season and not support:
        help_copy = _COPY["in_season"]
    hurdle = _COPY["month_clash"] if month_break else None
    if restraint:
        hurdle = _COPY["pressure_2"] if not hurdle else _COPY["combined_pressure"]
    if help_copy and hurdle:
        assessment = (
            _COPY["mixed"]
            if support else _COPY["season_mixed"]
        )
        relation = f"{assessment}{help_copy}{hurdle}"
    elif help_copy:
        relation = _COPY["assisted"].format(help_copy)
    elif hurdle:
        relation = _COPY["hindered"].format(hurdle)
    else:
        relation = None
    use_copy = matter or relation
    if matter and favorable_window and hurdle and root != "rootless":
        use_copy = _COPY["still_blocked"].format(matter)
    reasons = (
        _COPY["help"].format(help_copy.rstrip('。')) if help_copy else ""
    )
    if hurdle:
        reasons += _COPY["still_pressure"].format(hurdle.rstrip('。'))
    return use_copy, relation, reasons


def window_reading(
    window: dict[str, Any], evidence: dict[str, Any], *, basis_only: bool = False,
) -> str | None:
    if not window["strength"]["value"]:
        return None
    day = window.get("dayDecision") or {}
    if day.get("monthBreakRelief", {}).get("state") == "effective_for_day":
        if day["fill"]["state"] == "effective_for_day":
            return _COPY["day_fill"]
        if day["harmonyRelief"]["state"] == "effective_for_day":
            return _COPY["day_relief"]
    if day.get("clash", {}).get("retainsMonthBreak"):
        if any(line["state"] == "effective" for line in day.get("movingSupport", ())):
            return _COPY["day_moving"]
        return _COPY["day_clash"]
    if day.get("opposition", {}).get("state") == "effective":
        return _COPY["day_pressure"] if basis_only else _COPY["day_pressure_2"]
    if day.get("directSupport", {}).get("state") == "effective":
        return _COPY["day_support"] if basis_only else _COPY["day_support_2"]
    if any(line["state"] == "effective" for line in day.get("movingSupport", ())):
        return _COPY["moving_support"]
    facts = (evidence.get(f"timing.rating.{window['windowId']}") or {}).get("facts") or {}
    clauses = set(facts.get("clauses", ()))
    if window["strength"]["value"] == "较强" and facts.get("supportPaths"):
        return (_COPY["double_support"] if basis_only
                else _COPY["double_support_result"])
    if "timing-wang-void-fill" in clauses:
        return _COPY["void_fill"] if basis_only else _COPY["void_fill_2"]
    if "timing-static" in clauses and "timing-unharmed-use" in clauses:
        return (_COPY["existing_support"] if basis_only
                else _COPY["existing_support_result"])
    if "timing-direct-support" in clauses:
        return _COPY["direct_support"] if basis_only else _COPY["direct_support_2"]
    return None


def timing_window_reading(
    window: dict[str, Any], evidence: dict[str, Any], *, basis_only: bool = False,
) -> str | None:
    """Explain what determined the grade, leaving calculation details in the evidence."""
    strength = window["strength"]
    if not strength["value"]:
        return None

    def copy(basis: str, closing: str = "") -> str:
        return basis + ("" if basis_only else closing) + "。"

    policy = strength.get("productPolicy") or {}
    policy_id = policy.get("policyId")
    facts = (evidence.get(f"timing.rating.{window['windowId']}") or {}).get("facts") or {}
    if policy_id == STATIC_BREAK_HARMONY_POLICY:
        calendar = facts.get("candidateDayControl") or {}
        line = facts.get("retainedLineControl") or {}
        source, target, controller = (
            calendar.get("sourceBranch"), calendar.get("targetBranch"), line.get("sourceBranch")
        )
        if line.get("position") and all(
            item in BRANCH_ELEMENT for item in (source, target, controller)
        ):
            return copy(
                _COPY["timing_window_reading"].format(source, target, source, BRANCH_ELEMENT[source], line['position'], controller, BRANCH_ELEMENT[controller], target, BRANCH_ELEMENT[target]), _COPY["timing_window_reading_2"],
            )
    if reason := RATED_POLICY_READINGS.get(policy_id):
        return copy(*reason)
    if policy_id == DUAL_ADVANCE_POLICY:
        if policy.get("stage") == "harmony_watch":
            primary = window["dayReview"]["primary"]
            day_branch, target = window["triggerBranch"], primary["branch"]
            relation = ""
            if primary["dayRelation"] == "克":
                relation = _COPY["timing_window_reading_3"].format(day_branch, window['triggerElement'])
            return copy(_COPY["timing_window_reading_4"].format(day_branch, target, relation), _COPY["policy_clash_2"])
        if policy.get("stage") == "base_activated":
            return _COPY["base_active"]
        if policy.get("stage") == "changed_follow_up":
            return copy(_COPY["change_active"], _COPY["change_active_2"])
    day = window.get("dayDecision") or {}
    if day.get("fill", {}).get("state") == "effective_for_day":
        branch = f"{window['triggerBranch']}{window['triggerElement']}"
        return _COPY["month_break_filled"].format(branch)
    if day.get("directSupport", {}).get("state") == "effective":
        if day.get("harmonyRelief", {}).get("state") == "effective_for_day":
            branch = f"{window['triggerBranch']}{window['triggerElement']}"
            return _COPY["month_break_joined"].format(branch)
        if day.get("monthBreakRelief", {}).get("state") == "not_established":
            return copy(_COPY["partial_support"], _COPY["partial_support_2"])
    clauses = set(facts.get("clauses", ()))
    if "timing-rating-pressure" in clauses:
        if facts.get("relation") == "生":
            return copy(_COPY["day_help"], _COPY["policy_harmony_2"])
        if facts.get("targetRelation") == "克":
            return copy(_COPY["day_conflict"], _COPY["policy_harmony_2"])
    if "timing-rating-relief" in clauses:
        return copy(_COPY["prior_help"], _COPY["prior_help_2"])
    if basis_only and (window.get("monthReview") or {}).get("state") == "uniform":
        return _COPY["timing_window_reading_5"].format(strength['value'])
    return window_reading(window, evidence, basis_only=basis_only)


def customer_reading(view: dict[str, Any]) -> dict[str, Any]:
    """Read the same rules and facts for the host, model, and local browser."""
    use, timing = view.get("useAnalysis"), view.get("timing") or {}
    facts = (timing.get("evidence") or {}).get("timing.conditions", {}).get("facts") or {}
    event = (facts.get("scene") or {}).get("event_condition")
    windows = timing.get("windows", {})
    grades_by_span: dict[tuple[str, str], set[str | None]] = {}
    for window in windows.values():
        if window["deadline"]["status"] == "within":
            span = window["startAt"], window["endExclusive"]
            grades_by_span.setdefault(span, set()).add(window["strength"]["value"])
    grades = {
        grade for values in grades_by_span.values()
        if len(values) == 1 and (grade := next(iter(values))) is not None
    }
    primary = windows.get(timing.get("primaryWindowId"))
    grade = primary["strength"]["value"] if primary else None
    if grade:
        time_copy = (
            _COPY["customer_reading"].format(event, grade)
            if event else _COPY["customer_reading_2"].format(grade)
        )
    elif grades & FAVORABLE:
        time_copy = _COPY["customer_reading_3"]
    elif grades == {"一般"}:
        time_copy = _COPY["customer_reading_4"]
    elif "不利" in grades:
        time_copy = _COPY["customer_reading_5"]
    elif windows and all(w["deadline"]["status"] == "outside" for w in windows.values()):
        time_copy = _COPY["customer_reading_6"]
    else:
        time_copy = None
    missing = missing_input_copy(use) if use else ""
    if use is None and timing.get("status") == "needs_input":
        missing = f"请补充{INPUT_COPY['consultation']}、{INPUT_COPY['scene']}。"
    matter = _matter_copy(use, event, grades) if use else None
    use_copy, relation, _ = (
        _evolution_copy(use, view["plate"], matter, bool(grades & FAVORABLE), primary)
        if use else (None, None, "")
    )
    return {
        "conclusion": matter,
        "useConclusion": use_copy,
        "relationshipConclusion": relation,
        "missingInput": missing or None,
        "timing": time_copy,
        "timingEvent": event,
        "windows": {
            wid: copy for wid, window in windows.items()
            if (copy := timing_window_reading(window, timing.get("evidence", {})))
        },
    }


def calendar_date_text(value: date, *, show_year: bool = True) -> str:
    year = f"{value.year}年" if show_year else ""
    return f"{year}{value.month}月{value.day}日"


def clock_text(value: datetime) -> str:
    clock = value.strftime("%H:%M")
    if value.second or value.microsecond:
        clock += value.strftime(":%S")
    if value.microsecond:
        clock += f".{value.microsecond:06d}".rstrip("0")
    return clock


def cast_time_text(cast: dict[str, Any]) -> str:
    moment = datetime.fromisoformat(cast["effectiveAt"])
    zone = cast["timezone"]
    if zone in {"Asia/Shanghai", "Asia/Chongqing", "Asia/Harbin", "PRC"}:
        zone = "北京时间"
    else:
        offset = moment.strftime("%z")
        zone = f"UTC{offset[:3]}:{offset[3:5]}"
        if offset[5:]:
            zone += f":{offset[5:]}"
    return f"{cast['methodLabel']}：{calendar_date_text(moment)} {clock_text(moment)}（{zone}）"


def target_time_text(target: dict[str, Any]) -> str | None:
    if target["kind"] == "date":
        return calendar_date_text(date.fromisoformat(target["date"]))
    if target["kind"] == "range":
        start = date.fromisoformat(target["startDate"])
        end = date.fromisoformat(target["endDate"])
        if start == end:
            return calendar_date_text(start)
        end_label = calendar_date_text(end, show_year=end.year != start.year)
        return f"{calendar_date_text(start)} 至 {end_label}"
    return target["display"]


def interval_text(interval: dict[str, Any], *, whole_days: bool = False) -> str:
    start, end = (datetime.fromisoformat(interval[key]) for key in ("startAt", "endExclusive"))
    dates_only = whole_days and start.time() == end.time() == time.min
    if dates_only:
        end -= timedelta(days=1)

    def stamp(value: datetime, *, show_year: bool = True) -> str:
        day = calendar_date_text(value, show_year=show_year)
        return day if dates_only else f"{day} {clock_text(value)}"

    if dates_only and start == end:
        return stamp(start)
    if start.date() == end.date():
        return f"{stamp(start)} 至 {stamp(end).partition(' ')[2]}"
    return f"{stamp(start)} 至 {stamp(end, show_year=end.year != start.year)}"


def primary_window_text(window: dict[str, Any]) -> str:
    return f"{interval_text(window)}（北京时间）"


def _main_time_reason(window: dict[str, Any], timing: dict[str, Any]) -> str:
    reason = window_reading(window, timing.get("evidence") or {})
    policy = window["strength"].get("productPolicy") or {}
    if (
        not reason and window["strength"]["value"] and policy.get("policyId") == DUAL_ADVANCE_POLICY
        and policy.get("stage") == "base_activated"
    ):
        return _COPY["main_time_reason"]
    return reason or ""


def hexagram_hint(view: dict[str, Any]) -> str | None:
    """Explain what the current hexagram implies for this question."""
    use = view.get("useAnalysis")
    if not use or use["event"]["target"]["status"] != "ready":
        return None
    reading = view.get("customerReading") or customer_reading(view)
    answer = reading["conclusion"]
    timing = view.get("timing") or {}
    primary = (timing.get("windows") or {}).get(timing.get("primaryWindowId"))
    plate = view["plate"]
    use_copy, _, reasons = _evolution_copy(use, plate, answer, bool(primary), primary)
    if not (answer or use_copy):
        return None

    original = plate["primary"]["name"]
    changed = plate["changed"]["name"]
    transition = f"{original}变{changed}。" if plate["movingLineIds"] else f"本卦为{original}。"
    policy = (primary["strength"].get("productPolicy") or {}) if primary else {}
    if policy.get("policyId") == DUAL_ADVANCE_POLICY and policy.get("stage") == "base_activated":
        refs = set(use["event"]["targetRefs"]) & set(plate["movingLineIds"])
        for line in plate["lines"]:
            if line["lineId"] in refs:
                begin, end = line["primary"], line["changed"]
                transition += (
                    f"{begin['displayName']}{begin['branchElement']}动而化{end['branchElement']}。"
                )
                break
    elif primary and (detail := _main_time_reason(primary, timing)):
        reasons += "主窗口内，" + detail.removeprefix("当天")

    # A settled relationship can be the only supported conclusion when there is no date.
    if not answer:
        return f"{use_copy}{transition}"
    return f"{answer}{transition}{reasons}"


def evolution_conclusion(view: dict[str, Any]) -> str | None:
    """Summarize the confirmed effects and their timing for the matter at hand."""
    use = view.get("useAnalysis")
    if not use or use["event"]["target"]["status"] != "ready":
        return None
    reading = view.get("customerReading") or customer_reading(view)
    answer = reading["conclusion"]
    timing = view.get("timing") or {}
    windows = timing.get("windows") or {}
    primary = windows.get(timing.get("primaryWindowId"))
    use_copy, _, reasons = _evolution_copy(use, view["plate"], answer, bool(primary), primary)
    if not answer:
        return use_copy

    parts = [answer]
    if use.get("consultation") == "self" and use["event"]["role"] == "世" and reasons:
        parts.append(_COPY["evolution_conclusion"])
    if reasons:
        parts.append(reasons)
    if primary and primary["strength"]["value"] in FAVORABLE:
        parts.append(_COPY["evolution_conclusion_2"].format(interval_text(primary)))
        policy = primary["strength"].get("productPolicy") or {}
        if policy.get("policyId") != DUAL_ADVANCE_POLICY:
            reason = _main_time_reason(primary, timing)
            if reason:
                parts.append("这段时间内，" + reason.removeprefix("当天"))
    else:
        tiers = (timing.get("priority") or {}).get("tiers", {})
        adverse = [period for period in tiers.get("within", ()) if period["rating"] == "不利"]
        if len(adverse) == 1:
            parts.append(_COPY["evolution_conclusion_3"].format(interval_text(adverse[0])))
    return "".join(parts)


def _static_timing_outside_day(
    view: dict[str, Any], windows: dict[str, dict[str, Any]], judgment: str,
) -> str | None:
    # Explain the rule only when it accounts for every window in this reading.
    if len(windows) != 2 or any(
        window["granularity"] != "day" or window["rule"] != TIMING_LABELS["timing-static"]
        for window in windows.values()
    ):
        return None
    by_trigger = {window["triggerLabel"]: window for window in windows.values()}
    if by_trigger.keys() != {"值日", "冲日"}:
        return None
    match, clash = by_trigger["值日"], by_trigger["冲日"]
    if match["lineId"] != clash["lineId"]:
        return None
    observation = view["timing"]["observation"]["effective"]
    start = min(datetime.fromisoformat(window["startAt"]) for window in windows.values())
    if start < datetime.fromisoformat(observation["endExclusive"]):
        return None

    use = view.get("useAnalysis") or {}
    self_role = use.get("consultation") == "self" and match["role"] == "世"
    line = "代表你的爻" if self_role else "代表所问事项的爻"
    support = use.get("factors", {}).get("externalSupport", {}).get("value") or {}
    cast_support = ""
    if {"日辰", "月建"} <= set(support.get("effectiveSources") or ()):
        cast_support = _COPY["static_timing_outside_day"]
    return (
        _COPY["static_timing_outside_day_2"].format(judgment, cast_support, line, match['triggerBranch'], clash['triggerBranch'], calendar_date_text(start), clock_text(start))
    )


def timing_conclusion(view: dict[str, Any]) -> str | None:
    """Explain the dated judgments in the timing page's conclusion card."""
    timing = view.get("timing") or {}
    windows = timing.get("windows") or {}
    priority = timing.get("priority") or {}
    primary = windows.get(timing.get("primaryWindowId"))
    if primary and primary["strength"]["value"] in FAVORABLE:
        reading = view.get("customerReading") or customer_reading(view)
        parts = [reading["conclusion"] or _COPY["timing_conclusion"]]
        if reason := _main_time_reason(primary, timing):
            parts.append("主窗口内，" + reason.removeprefix("当天").removeprefix("该时段"))
        runner_ids = ((priority.get("tieBreak") or {}).get("runnerUpWindowIds") or ())
        runners = [windows[wid] for wid in runner_ids if windows[wid]["strength"]["value"]]
        if len(runners) == 1:
            runner = runners[0]
            grade = runner["strength"]["value"]
            day = primary.get("dayDecision") or {}
            other_day = runner.get("dayDecision") or {}
            if (
                day.get("fill", {}).get("state") == "effective_for_day"
                and other_day.get("harmonyRelief", {}).get("state") == "effective_for_day"
            ):
                parts.append(
                    _COPY["timing_conclusion_2"].format(interval_text(runner), grade)
                )
            else:
                parts.append(_COPY["timing_conclusion_3"].format(interval_text(runner), grade))
        return "".join(parts)

    tiers = priority.get("tiers", {})
    rated = [
        group for state in ("within", "partial") for group in tiers.get(state, ())
        if group["rating"] and group["deadline"]["overlap"]
    ]
    if len(rated) == 1:
        group = rated[0]
        interval = interval_text(group["deadline"]["overlap"])
        grade = group["rating"]
        window = windows[group["windowIds"][0]]
        result = _COPY["timing_conclusion_4"].format(interval, grade)
        policy = window["strength"].get("productPolicy") or {}
        if grade == "不利" and policy.get("policyId") == STATIC_BREAK_HARMONY_POLICY:
            return result + "".join(RATED_POLICY_READINGS[STATIC_BREAK_HARMONY_POLICY]) + "。"
        return result + _main_time_reason(window, timing)
    if rated:
        named = "，".join(
            f"{interval_text(group['deadline']['overlap'])}评为{group['rating']}"
            for group in rated[:2]
        )
        more = "。其余已评时段可在时间窗口图查看。" if len(rated) > 2 else "。"
        return f"所问时段内（北京时间），{named}{more}"
    status = timing.get("status")
    if status in (None, "not_evaluated"):
        return None
    if status == "needs_observation_range":
        return "请告诉我们你想看哪一天，或从哪天到哪天。"
    if status == "needs_input":
        if not (timing.get("observation") or {}).get("effective"):
            return "请补充要判断的日期或日期范围。"
        reading = view.get("customerReading") or customer_reading(view)
        return reading["missingInput"] or "请先说清你想判断这件事的哪一方面。"
    if status == "observation_not_after_cast":
        return "你问的这段时间在起卦时已经过去，无法用这次卦象判断。"
    if status in ("calendar_unavailable", "calculation_unavailable"):
        return "这次无法推算你问的这段时间。"
    if status in ("use_unresolved", "unsupported", "conflict", "condition_insufficient"):
        return _COPY["timing_conclusion_5"]
    target = view["targetTime"]
    specific_day = target["kind"] == "date"
    scope = "你问的这段时间里"
    if specific_day:
        scope = f"{target_time_text(target)}当天"
    judgment = _COPY["timing_conclusion_6"].format(scope)
    if any(window["deadline"]["overlap"] for window in windows.values()):
        return _COPY["timing_conclusion_7"].format(scope)
    if windows:
        if specific_day and (detail := _static_timing_outside_day(view, windows, judgment)):
            return detail
        outside = "这一天之外" if specific_day else "你问的日期范围之外"
        return judgment + _COPY["timing_conclusion_8"].format(outside)
    facts = timing.get("evidence", {}).get("timing.conditions", {}).get("facts", {})
    targets = facts.get("targets")
    if targets and all(not item.get("selected_line_position") for item in targets):
        return _COPY["timing_conclusion_9"]
    return judgment


def timing_graph_summary(timing: dict[str, Any]) -> str | None:
    """Describe the rated periods plotted on the main time-window chart."""
    priority = timing.get("priority") or {}
    windows = timing["windows"]
    evidence = timing.get("evidence", {})
    if primary := windows.get(timing["primaryWindowId"]):
        grade = primary["strength"]["value"]
        text = f"最值得留意的是{interval_text(primary)}（北京时间），评为{grade}。"
        if reason := timing_window_reading(primary, evidence):
            text += reason
        tie = priority.get("tieBreak") or {}
        for wid in tie.get("runnerUpWindowIds", ()):
            runner = windows[wid]
            if runner_grade := runner["strength"]["value"]:
                text += f"次选为{interval_text(runner)}，评为{runner_grade}。"
                if reason := timing_window_reading(runner, evidence):
                    text += reason
        if tie.get("policyId") in (
            STATIC_BREAK_PRIORITY_POLICY, STATIC_BREAK_HARMONY_PRIORITY_POLICY,
        ):
            text += _COPY["timing_graph_summary"]
        return text

    tiers = priority.get("tiers") or {}
    rated = [
        group for state in ("within", "partial") for group in tiers.get(state, ())
        if group["rating"] and group["deadline"]["overlap"]
        and group["granularity"] == priority.get("comparisonGranularity")
    ]
    readings = []
    for group in rated:
        grade = group["rating"]
        interval = interval_text(group["deadline"]["overlap"])
        text = f"{interval}（北京时间）评为{grade}。"
        reason = timing_window_reading(windows[group["windowIds"][0]], evidence)
        readings.append(text + (reason or ""))
    return "".join(readings) or None


def overview_cards(view: dict[str, Any]) -> dict[str, Any]:
    """The three content bindings in the overview conclusion and time cards."""
    reading = view.get("customerReading") or customer_reading(view)
    timing = view.get("timing") or {}
    windows = timing.get("windows") or {}
    main = windows.get(timing.get("primaryWindowId"))
    judgment = reading["timing"]
    conclusion = reading["conclusion"]
    detail = _main_time_reason(main, timing) if main else ""
    result: dict[str, Any] = {}

    use = view.get("useAnalysis")
    if conclusion and use:
        _, _, reasons = _evolution_copy(use, view["plate"], conclusion, bool(main), main)
        if use.get("consultation") == "self" and use["event"]["role"] == "世" and reasons:
            reasons = _COPY["overview_cards"] + reasons
        policy_id = ((main or {}).get("strength", {}).get("productPolicy") or {}).get("policyId")
        if detail and policy_id != DUAL_ADVANCE_POLICY:
            reasons += "主窗口内，" + detail.removeprefix("当天")
        conclusion += reasons
    if conclusion:
        result["conclusion"] = conclusion

    key_time: dict[str, Any] = {}
    if main:
        key_time["window"] = {key: main[key] for key in ("startAt", "endExclusive", "timezone")}
        grade = main["strength"]["value"]
        if (
            grade and reading["timingEvent"] == "本人抵达目的地"
            and use and use["consultation"] == "self"
        ):
            judgment = _COPY["overview_cards_2"].format(grade)
        judgment = (judgment or "") + detail
        tie_break = (timing.get("priority") or {}).get("tieBreak") or {}
        next_ids = tie_break.get("runnerUpWindowIds", ())
        alternatives = [windows[wid] for wid in next_ids if wid in windows]
        if alternatives and alternatives[0]["strength"]["value"]:
            alternate = alternatives[0]
            alt_grade = alternate["strength"]["value"]
            judgment += _COPY["overview_cards_3"].format(interval_text(alternate), alt_grade)
    elif judgment:
        rated = {
            (window["startAt"], window["endExclusive"], window["strength"]["value"]): window
            for window in windows.values()
            if window["deadline"]["status"] == "within" and window["strength"]["value"]
        }
        if len(rated) == 1:
            item = next(iter(rated.values()))
            grade = item["strength"]["value"]
            judgment = _COPY["timing_conclusion_4"].format(interval_text(item), grade)
            judgment += _main_time_reason(item, timing)
    if judgment:
        key_time["judgment"] = judgment
    if key_time:
        result["keyTime"] = key_time
    return result


def project_overview(view: dict[str, Any]) -> dict[str, Any]:
    """An allowlist for the prototype overview, independent of the full analysis view."""
    plate = view["plate"]
    indexed = {line["lineId"]: line for line in plate["lines"]}
    lines = []
    for line_id in plate["displayLineIds"]:
        line = indexed[line_id]
        cells = {
            side: {key: line[side][key] for key in ("displayName", "glyph")}
            for side in ("primary", "changed")
        }
        item = {"lineId": line_id, **cells}
        if line["moving"]:
            item["movement"] = {
                "relative": line["primary"]["relativeDisplay"],
                "direction": line["polarityChange"]["label"],
            }
        lines.append(item)
    roles = {}
    for role in ("shi", "ying"):
        line_id = plate["roles"][role]["lineId"]
        line = indexed[line_id]["primary"]
        roles[role] = {
            "lineId": line_id, "display": f"{line['displayName']}（{line['relativeDisplay']}）",
        }
    use_target = (view["overview"]["useTarget"]["value"] or {}).get("display")
    chart = {
        "primaryName": plate["primary"]["name"], "changedName": plate["changed"]["name"],
        "lines": lines, **roles,
    }
    if use_target:
        chart["useTarget"] = use_target
    source = view["question"]["source"]["value"] or {}
    question = {
        key: value for key, value in (
            ("text", view["question"]["text"]["value"]), ("source", source.get("label")),
            ("cast", view["cast"]["display"]), ("targetTime", view["targetTime"]["display"]),
        ) if value
    }
    reading = view.get("customerReading") or customer_reading(view)
    if reading["missingInput"]:
        question["followup"] = reading["missingInput"]
    result = {
        "schemaVersion": "liuyao_frontend_overview_v1",
        "resultId": view["resultId"], "chartSha256": view["chartSha256"],
        "overview": {"question": question, "chart": chart, **overview_cards(view)},
    }
    profile = {key: slot["value"] for key, slot in view["profile"].items() if slot["value"]}
    if profile:
        result["profile"] = profile
    return result
