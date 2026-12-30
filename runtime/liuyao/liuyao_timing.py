"""六爻应期窗口的归属和阶段。沿用供应商历法及取用裁决，不由触发日期反推结果。"""

from liuyao.timing_labels import TIMING_LABELS
from datetime import datetime

_RELEASE = {TIMING_LABELS["timing-void"]: "旬空", TIMING_LABELS["timing-month-break"]: "月破", TIMING_LABELS["timing-tomb"]: "入墓",
            TIMING_LABELS["timing-harmony"]: "合绊", TIMING_LABELS["timing-shi-void"]: "旬空"}
_RESULT_RULES = {TIMING_LABELS["timing-static"], TIMING_LABELS["timing-moving"], TIMING_LABELS["timing-changed"]}


def _windows(timing, view):
    windows = view.get("windows") or {}
    if windows:
        for key, w in windows.items():
            deadline = w.get("deadline") or {}
            yield dict(window_id=key, role=w.get("role"), position=w.get("position"),
                       line_id=w.get("lineId"), rule=w.get("rule"), trigger=w.get("triggerLabel"),
                       start=w.get("startAt"), end_exclusive=w.get("endExclusive"),
                       manifestation=(w.get("possibleManifestation") or {}).get("value"),
                       deadline=deadline.get("status"), overlap=deadline.get("overlap"),
                       current=(w.get("conditions") or {}).get("current") or {})
    else:
        for index, w in enumerate(timing.get("candidates") or []):
            yield dict(window_id=f"timing.candidates/{index}", role=w.get("role"),
                       position=w.get("selected_line_position"), line_id=None,
                       rule=w.get("rule"), trigger=w.get("trigger"), start=w.get("window_start"),
                       end_exclusive=w.get("window_end_exclusive"), overlap=None,
                       deadline={"within_observation_window": "within", "outside_observation_deadline": "outside"}
                       .get(w.get("deadline_state")), current=w.get("current_condition") or {})


def _bounds(window, observation):
    # 供应商窗口右开。只使用观察期内的交集，不把跨界的完整窗口推给解读层。
    try:
        start, end = (datetime.fromisoformat(window[k]) for k in ("start", "end_exclusive"))
        if not start.tzinfo or not end.tzinfo or window["deadline"] not in ("within", "partial"):
            return None
        for bound in (observation, window["overlap"]):
            if bound:
                start = max(start, datetime.fromisoformat(bound["startAt"]))
                end = min(end, datetime.fromisoformat(bound["endExclusive"]))
        if start < end and (window["deadline"] != "partial" or observation or window["overlap"]):
            return [start.isoformat(), end.isoformat()]
    except (KeyError, TypeError, ValueError):
        return None


def _restrictions(chart, pos, layer):
    key = {"本卦明爻": "爻", "本卦世爻": "爻", "本卦应爻": "爻", "实际变爻": "变爻"}.get(layer)
    rows = (chart.get("基础关系事实") or {}).get(key) or []
    row = next((r for r in rows if r.get("爻位") == pos), None)
    if not row:
        return ["爻位或来源层待核"]
    limits = [k for k in ("旬空", "月破", "日破") if (row.get(k) or {}).get("成立")]
    if any(type((row.get(k) or {}).get("成立")) is not bool for k in ("旬空", "月破")):
        limits.append("空破资料待核")
    if key == "爻":
        graph = (chart.get("高级关系事实") or {}).get("关系图") or {}
        for edge in graph.get("动变") or []:
            if (edge.get("参与方") == [f"本卦{pos}爻", f"之卦{pos}爻"]
                    and (edge.get("条件") or {}).get("状态") == "matched"
                    and edge.get("关系") in ("回头克", "化墓", "化绝", "回头合")):
                limits.append(edge["关系"])
        for category in ("合住冲开", "墓绝"):
            for edge in graph.get(category) or []:
                condition = edge.get("条件") or {}
                if (edge.get("参与方") or [])[:1] != [f"{pos}爻"] or condition.get("状态") != "matched":
                    continue
                if condition.get("合源"):
                    limits.append("合绊")
                if "墓" in (edge.get("关系") or ""):
                    limits.append("入墓")
    return list(dict.fromkeys(limits))


def _observation(view, scene, context):
    """Intersect all declared intervals. Never extend an operator's deadline."""
    effective = (view.get("observation") or {}).get("effective") or {}
    stated = (context.get("timing") or {}).get("stated_timeframe") or {}
    try:
        starts = [datetime.fromisoformat(x) for x in (
            effective.get("startAt"), scene.get("question_proposed_at"), stated.get("start")) if x]
        ends = [datetime.fromisoformat(x) for x in (
            effective.get("endExclusive"), scene.get("observation_deadline"), stated.get("end"),
            (context.get("timing_request") or {}).get("window_end")) if x]
        if all(x.tzinfo for x in starts + ends) and max(starts) < min(ends):
            return {"startAt": max(starts).isoformat(), "endExclusive": min(ends).isoformat()}
    except (TypeError, ValueError):
        pass
    return None


def timing_effects(portable, result, context):
    if (context.get("timing") or {}).get("schedule_type") == "official_release":
        return {}
    # 页面会用整句提问填充展示字段，不能因此把缺少事件或期限的旧请求当成已授权。
    request = context.get("timing_request")
    if "timing_request" in context and not request:
        return {}
    analyses = (result.get("data") or {}).get("analyses") or {}
    front = analyses.get("frontend") or {}
    view = front.get("timing") or {}
    timing = (analyses.get("timing_candidates") or {}).get("timing") or {}
    digest = portable.get("chart_sha256")
    if not digest or not portable.get("chart") or not (timing or view.get("windows")):
        return {}
    if any(d and d != digest for d in (front.get("chartSha256"), view.get("chartSha256"),
                                       (result.get("actual_input") or {}).get("chart_sha256"))):
        return {}
    scene = timing.get("scene") or {}
    matter = context.get("matter") or ((front.get("question") or {}).get("text") or {}).get("value")
    params = (result.get("actual_input") or {}).get("parameters") or {}
    conditions = [c for c in ((request or {}).get("event_condition"), scene.get("event_condition"),
                  (params.get("timing_candidates") or {}).get("event_condition"),
                  (params.get("frontend") or {}).get("timingEventCondition")) if c]
    # A frontend fallback can be the entire question, never grant authority from it alone.
    event = scene.get("event_condition") or (params.get("timing_candidates") or {}).get("event_condition")
    if not isinstance(event, str) or not event.strip() or any(c != event for c in conditions):
        event = None
    uses = front.get("useAnalysis") or {}
    groups = {}
    for scope in ("subject", "event"):
        use = uses.get(scope) or {}
        target = ((use.get("target") or {}).get("value") or {})
        selected = target.get("sources") or []
        for src in selected or use.get("candidates") or []:
            pos, role = src.get("position"), use.get("role")
            if type(pos) is not int or not 1 <= pos <= 6 or not role:
                continue
            layer = src.get("layer")
            groups[scope, role, pos, layer] = dict(
                scope=scope, role=role, position=pos, layer=layer, branch=src.get("branch"),
                line_id=src.get("lineId"), selected=bool(selected),
                restrictions=_restrictions(portable["chart"], pos, layer), windows=[])
    if not groups and not uses:
        # 旧引擎只有目标爻位时不臆造主体/事项归属。
        for target in timing.get("targets") or []:
            pos, role = target.get("selected_line_position"), target.get("role")
            if type(pos) is int and 1 <= pos <= 6 and role:
                groups["unknown", role, pos, None] = dict(
                    scope="unknown", role=role, position=pos, layer=None, branch=None, line_id=None,
                    selected=pos in ((target.get("selection") or {}).get("选定爻位") or []),
                    restrictions=["来源层及事项待核"], windows=[])
    observation = _observation(view, scene, context)
    approved = ((timing.get("final_decision") or {}).get("can_enter_04e") is True
                and timing.get("status") != "not_evaluated")
    reasons = []
    if not approved:
        reasons.append("正式应期分析未获授权")
    if not event or not matter:
        reasons.append("具体事项或事件条件缺失或不一致")
    if not observation:
        reasons.append("缺少有效观察期限")
    selected_events = [g for g in groups.values() if g["scope"] == "event" and g["selected"]]
    refs = (uses.get("event") or {}).get("targetRefs")
    if (len(selected_events) != 1 or not selected_events[0]["line_id"]
            or refs != [selected_events[0]["line_id"]]):
        reasons.append("事项用神未唯一选定或爻位归属待核")
    event_uses = ((analyses.get("use_candidates") or {}).get("candidates") or {}).get("event") or []
    if len(selected_events) == 1:
        chosen = selected_events[0]
        if any((item.get("selection") or {}).get("不确定") is True
               or (item.get("selection") or {}).get("选定爻位", [chosen["position"]]) != [chosen["position"]]
               for item in event_uses if item.get("role") == chosen["role"]):
            reasons.append("原盘取用未决或与所选爻位不一致")
    authorized = not reasons
    omitted = 0
    for window in _windows(timing, view):
        bounds = _bounds(window, observation)
        matches = [g for g in groups.values() if g["selected"] and g["role"] == window["role"]
                   and g["position"] == window["position"]
                   and (not window["line_id"] or g["line_id"] == window["line_id"])]
        if len(matches) != 1 or not bounds or not approved or not observation:
            omitted += 1
            continue
        group, = matches
        current = window["current"]
        release = _RELEASE.get(window["rule"])
        checks = [k for k in group["restrictions"] if k != release]
        if window.get("manifestation") and window["manifestation"] != event:
            omitted += 1
            continue
        if timing.get("insufficient_conditions"):
            checks.append("应期条件仍不充分")
        if current.get("root_state") != "rooted":
            checks.append("用神根气待核")
        if current.get("unresolved_paths") or any(c.get("role") in (None, group["role"])
                                                 for c in timing.get("conflicts") or []):
            checks.append("生克路径或冲突待核")
        if release:
            stage = "条件解除"
        elif (not checks and authorized and group["scope"] == "event"
              and window.get("manifestation") == event and window["line_id"]
              and window["rule"] in _RESULT_RULES and window["deadline"] == "within"
              and all(datetime.fromisoformat(b) == datetime.fromisoformat(window[k])
                      for b, k in zip(bounds, ("start", "end_exclusive")))):
            stage = "可能结果"
        else:
            stage = "事项推进"
        group["windows"].append(dict(window_id=window["window_id"], rule=window["rule"],
                                     trigger=window["trigger"], start=bounds[0], end_exclusive=bounds[1],
                                     stage=stage, result_date_allowed=stage == "可能结果",
                                     release_candidate=release, recheck=checks))
    for group in groups.values():
        group["windows"].sort(key=lambda w: datetime.fromisoformat(w["start"]))
    allowed = any(w["result_date_allowed"] for g in selected_events for w in g["windows"])
    if authorized and not allowed:
        reasons.append("观察期内没有符合全部条件的结果窗口")
    return dict(chart_sha256=digest, matter=matter, event=event, scene=scene.get("scene"),
                status=timing.get("status") or ("evaluated" if approved else "not_evaluated"),
                timing_authorized=authorized, result_date_allowed=allowed, reasons=reasons,
                observation=observation, groups=list(groups.values()), excluded_count=omitted,
                note="仅列观察期内且归属明确的条件窗口。解除一项限制不等于事项完成，可能结果也非确定日期。")
