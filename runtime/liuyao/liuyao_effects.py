"""从同一张盘的取用、旺衰裁决生成逐爻说明，保留供应商原始结果。"""
import json
import logging

from .liuyao_comparison import compare_candidates
from .liuyao_day_clash import dark_actions, day_clashes
from .liuyao_hidden import hidden_effects
from .liuyao_moving import moving_effects
from .liuyao_timing import timing_effects
from .liuyao_void_break import void_break_effects
from liuyao.assets import reading_copy

_COPY = reading_copy("effects")

logger = logging.getLogger(__name__)

_RULE_FIELDS = {
    "LY1": ("focus_decision",),
    "LY2": ("candidate_comparisons",),
    "LY3": ("role_effects",),
    "LY4": ("void_break_effects",),
    "LY5": ("day_clash_effects",),
    "LY6": ("moving_effects",),
    "LY7": ("hidden_effects",),
    "LY8": ("timing_effects", "timing_annotations"),
}

ROLES = ("元神", "忌神", "仇神")
LABELS = _COPY["labels"]


def _targets(analyses):
    strength = (analyses.get("strength_factors") or {}).get("strength") or {}
    for scope in ("subject", "event"):
        for item in strength.get(scope) or []:
            for target in (item.get("analysis") or {}).get("目标") or []:
                yield scope, item.get("role"), target, False

    # 供应商把条件分支平铺在一起。按完整候选及角色匹配，不能仅凭六亲串用。
    for name in ("use_candidates", "strength_factors", "timing_candidates"):
        candidates = (analyses.get(name) or {}).get("candidates")
        if not isinstance(candidates, dict):
            continue
        branches = (candidates.get("traditional_readings") or {}).get("branches") or []
        for scope in ("subject", "event"):
            for item in candidates.get(scope) or []:
                for selection in (item.get("selection") or {}).get("目标") or []:
                    for branch in branches:
                        candidate = branch.get("candidate") or {}
                        if branch.get("role") != item.get("role") or candidate not in (selection.get("候选") or []):
                            continue
                        for target in (branch.get("conditional_role_facts") or {}).get("目标") or []:
                            if target.get("用神爻位") == candidate.get("爻位"):
                                yield scope, item["role"], target, True


def _conditions(graph, pos):
    conditions = []
    for category in ("合住冲开", "墓绝", "动变"):
        owner = f"本卦{pos}爻" if category == "动变" else f"{pos}爻"
        for edge in graph.get(category) or []:
            if (edge.get("参与方") or [])[:1] != [owner]:
                continue
            condition = edge.get("条件") or {}
            if condition.get("状态") not in (None, "matched"):
                continue
            conditions.append({
                "relation": edge.get("关系"), "binding": condition.get("合源", []),
                "opening": condition.get("冲开源", []),
                "qualification": (edge.get("资格") or {}).get("状态"),
                "order": (edge.get("顺序") or {}).get("状态"),
            })
    return conditions


def _effect(role, row, facts, paths, basic, graph):
    pos = row["爻位"]
    qualification = row.get("作用资格") or {}
    ability = qualification.get("作用状态")
    routes = []
    for path in paths:
        if path.get("源") != f"{role}爻{pos}":
            continue
        dest = path.get("目标")
        state = path.get("状态")
        if dest in ROLES and not facts.get(dest):
            state = "missing_target"
        routes.append({"target": dest, "relation": path.get("关系"), "status": state,
                       "limits": path.get("中断点", []), "source": path.get("出处")})

    states = {route["status"] for route in routes}
    if "redirected_continuous_generation" in states:
        status = "redirected_continuous_generation"
    elif "blocked" in states:
        status = "blocked"
    elif states == {"missing_target"}:
        status = "missing_target"
    elif ability == "mixed_unresolved":
        status = ability
    elif ability == "ineffective":
        status = "inactive"
    elif ability == "relational_only":
        status = ability
    elif ability == "effective" and "effective" in states:
        status = "effective"
    else:
        status = "unresolved"

    summary = row.get("状态摘要") or {}
    conditions = _conditions(graph, pos)
    note = LABELS[status]
    pending = []
    if any(c["binding"] and (c["qualification"] != "effective" or c["order"] == "unresolved")
           for c in conditions):
        pending.append("合绊或冲开")
    # Preserve the original verdict when adding structural facts.
    for c in conditions:
        relation = c["relation"] or ""
        if ("墓" in relation or relation == "回头克") and relation not in pending:
            pending.append(relation)
    if "墓" in (summary.get("墓绝") or []) and not any("墓" in r for r in pending):
        pending.append("入墓")
    if pending:
        if status == "effective":
            status, note = "conditional", _COPY["effect"]
        note += "，" + "、".join(pending) + "待核"
    if status == "redirected_continuous_generation" and ability != "effective":
        note += _COPY["effect_2"]
    return {
        "role": role, "position": pos, "branch": row.get("地支"), "element": row.get("五行"),
        "strength": (basic.get(pos, {}).get("旺衰") or {}).get("值"),
        "activity": row.get("活动状态"), "root": summary.get("根气"),
        "flags": [key for key in ("旬空", "月破", "日破") if summary.get(key)],
        "tomb_or_extinction": summary.get("墓绝", []), "conditions": conditions,
        "support": [f["事实"] for f in row.get("有力事实") or [] if f.get("事实")],
        "restraint": [f["事实"] for f in row.get("无力事实") or [] if f.get("事实")],
        "qualification": ability, "for": qualification.get("有力条款", []),
        "against": qualification.get("无力条款", []), "limits": qualification.get("中断点", []),
        "paths": routes, "status": status, "note": note,
    }


def role_effects(portable_chart, result, clashes=None):
    if clashes is None:
        clashes = day_clashes(portable_chart, result)
    chart = portable_chart.get("chart") or {}
    digest = (result.get("actual_input") or {}).get("chart_sha256")
    if not chart or (digest and digest != portable_chart.get("chart_sha256")):
        return []
    basic = {r["爻位"]: r for r in (chart.get("基础关系事实") or {}).get("爻") or [] if "爻位" in r}
    graph = (chart.get("高级关系事实") or {}).get("关系图") or {}
    groups = {}
    for scope, role, target, conditional in _targets((result.get("data") or {}).get("analyses") or {}):
        pos = target.get("用神爻位")
        key = (scope, role, pos)
        facts = target.get("角色事实")
        if type(pos) is not int or not 1 <= pos <= 6 or not facts or key in groups:
            continue
        decision = target.get("生克裁决") or {}
        lines = [_effect(r, row, facts, decision.get("作用路径") or [], basic, graph)
                 for r in ROLES for row in facts.get(r) or [] if row.get("爻位") in range(1, 7)]
        for line in lines:
            clash = clashes.get(line["position"])
            if clash:
                line["day_clash"] = clash["status"]
                line["note"] = clash["note"] + "。原路径" + line["note"]
                if clash["status"] != "dark_moving" and line["status"] == "effective":
                    line["status"] = "conditional"
        groups[key] = dict(scope=scope, role=role, position=pos, conditional=conditional,
                           root=decision.get("用神根气"), lines=lines, dark_actions=dark_actions(clashes, pos),
                           absent=[r for r in ROLES if facts.get(r) == []])
    return list(groups.values())


def analysis_supplements(chart, result, context=None):
    digest = (result.get("actual_input") or {}).get("chart_sha256")
    if digest and digest != chart.get("chart_sha256"):
        return {}
    clashes = day_clashes(chart, result)
    groups = role_effects(chart, result, clashes)
    return record_supplements({"timing_effects": timing_effects(chart, result, context or {}),
                               "day_clash_effects": list(clashes.values()),
                               "candidate_comparisons": compare_candidates(chart, result, clashes),
                               "role_effects": groups,
                               "moving_effects": moving_effects(chart, groups),
                               "hidden_effects": hidden_effects(chart, result, clashes),
                               "void_break_effects": void_break_effects(chart, result, _conditions, clashes)})


def _envelope(analysis, *, failed=False):
    if not analysis and not failed:
        return {}
    status = ("partial" if analysis else "failed") if failed else "success"
    return {"additional_analysis": {
        "schema_version": "1.0", "rule_version": "1.0", "status": status,
        "applied_rules": [rule for rule, fields in _RULE_FIELDS.items()
                          if any(analysis.get(field) for field in fields)],
        "analysis": analysis,
    }}


def safe_analysis_supplements(chart, result, context, timing_request, focus_decision=None):
    """只生成独立持久化字段。补充计算失败时仍保留已核实的取用依据。"""
    focus = {"focus_decision": focus_decision} if focus_decision else {}
    try:
        extra = analysis_supplements(chart, result, {**context, "timing_request": timing_request})
        json.dumps(extra, allow_nan=False)
        return _envelope({**focus, **extra})
    except Exception as exc:
        logger.warning("[LIUYAO][SUPPLEMENTS] skipped error=%s", type(exc).__name__)
        return _envelope(focus, failed=True)


def safe_timing_annotations(chart, table, binding):
    try:
        from .horary_timing.liuyao import timing_annotations
        annotations = timing_annotations(chart, table, binding)
        json.dumps(annotations, allow_nan=False)
        return _envelope({"timing_annotations": annotations}) if annotations else {}
    except Exception as exc:
        logger.warning("[LIUYAO][TIMING_ANNOTATIONS] skipped error=%s", type(exc).__name__)
        return _envelope({}, failed=True)


def record_supplements(row):
    """新记录只有一个分析块。旧版扁平字段仍可读，原始盘面不做二次计算。"""
    stored = row.get("additional_analysis")
    analysis = stored.get("analysis") if isinstance(stored, dict) else None
    source = analysis if isinstance(analysis, dict) else row
    official = ((row.get("context") or {}).get("timing") or {}).get("schedule_type") == "official_release"
    return {name: source[name] for rule, fields in _RULE_FIELDS.items() if not (official and rule == "LY8")
            for name in fields if source.get(name)}


def analysis_view(row):
    """为现有解读与前端保留同级读取路径。兼容视图不写回工具记录。"""
    analysis = record_supplements(row)
    stored = row.get("additional_analysis")
    if isinstance(stored, dict) and isinstance(stored.get("analysis"), dict):
        if any(k in stored["analysis"] and k not in analysis for k in _RULE_FIELDS["LY8"]):
            stored = {**stored, "analysis": analysis,
                      "status": "partial" if analysis else "skipped",
                      "applied_rules": [r for r in stored.get("applied_rules") or [] if r != "LY8"]}
        fields = {"additional_analysis": stored}
    else:
        fields = _envelope(analysis)
    return {**fields, **{k: v for k, v in analysis.items() if k != "timing_annotations"}}
