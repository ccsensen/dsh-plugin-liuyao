"""汇总同位爻的独立裁决结果。"""
from liuyao.assets import reading_copy

_COPY = reading_copy("hidden")

_RELATIONS = {"生": "飞生伏", "克": "飞克伏", "受生": "伏生飞", "受克": "伏克飞", "同行": "飞伏比和"}
_LABELS = _COPY["labels"]
_CHECKS = _COPY["checks"]


def _candidates(analyses):
    for name in ("use_candidates", "strength_factors", "timing_candidates"):
        block = (analyses.get(name) or {}).get("candidates")
        if not isinstance(block, dict):
            continue
        for scope in ("subject", "event"):
            for item in block.get(scope) or []:
                for target in (item.get("selection") or {}).get("目标") or []:
                    backup = target.get("状态") == "calendar_substitute_selected"
                    for candidate in target.get("伏神备查" if backup else "候选") or []:
                        if candidate.get("来源层") == "本宫伏神" and candidate.get("六亲") == target.get("六亲"):
                            yield scope, item.get("role"), candidate, backup


def _project(candidate, backup, basic, graph, clashes):
    pos = candidate["爻位"]
    flying = candidate.get("飞神") or {}
    hidden_branch, flying_branch = candidate.get("地支"), flying.get("地支")
    line = next((r for r in basic.get("爻") or [] if r.get("爻位") == pos
                 and r.get("地支") == flying_branch), {})
    placement = next((c for edge in graph.get("飞伏") or []
                      if edge.get("关系") == "飞伏定位"
                      and (c := edge.get("条件") or {}).get("状态") == "matched"
                      and c.get("爻位") == pos and c.get("飞神地支") == flying_branch
                      and c.get("伏神地支") == hidden_branch), {})
    relation = _RELATIONS.get(placement.get("飞对伏五行"))
    assessment = {} if backup else candidate.get("有效性") or {}
    positive = assessment.get("有用事实") or []
    negative = assessment.get("无用事实") or []
    state = assessment.get("状态")
    checks = []
    if backup:
        status = "reference_only"
    elif not (line and relation and hidden_branch and flying_branch):
        status = "insufficient_evidence"
        checks.append(_COPY["project"])
    elif positive and negative:
        status = "mixed_unresolved"
    elif (state == "usable_recast_preferred" and positive) or (state == "unusable" and negative):
        status = state
    else:
        status = "insufficient_evidence"
    if not backup:
        for fact in negative + positive:
            check = _CHECKS.get(fact.get("规则"))
            if check and check not in checks:
                checks.append(check)
        flying_limited = any(f.get("规则") in ("日月动爻冲克飞神", "飞神衰空破墓绝") for f in positive)
        if relation == "飞生伏" and (flying_limited or (clashes.get(pos) or {}).get("status") in ("day_break", "pending")):
            checks.append(_COPY["project_2"])
            if status == "usable_recast_preferred":
                status = "conditional"
    return {
        "position": pos, "relation": relation, "branch_relations": placement.get("支关系", []),
        "hidden": {"branch": hidden_branch, "element": candidate.get("五行"),
                   "relative": candidate.get("六亲"), "strength": assessment.get("月令旺衰")},
        "flying": {"branch": flying_branch, "element": flying.get("五行"), "relative": flying.get("六亲"),
                   "strength": (line.get("旺衰") or {}).get("值"), "activity": line.get("动静"),
                   "day_clash": (clashes.get(pos) or {}).get("status"),
                   "flags": [k for k in ("旬空", "月破", "日冲") if (line.get(k) or {}).get("成立")]},
        "status": status, "note": _LABELS[status], "provider_status": state,
        "support": positive, "constraints": negative, "checks": checks,
    }


def hidden_effects(portable_chart, result, clashes):
    chart = portable_chart.get("chart") or {}
    basic = chart.get("基础关系事实") or {}
    graph = (chart.get("高级关系事实") or {}).get("关系图") or {}
    analyses = (result.get("data") or {}).get("analyses") or {}
    groups = {}
    for scope, role, candidate, backup in _candidates(analyses):
        pos = candidate.get("爻位")
        if type(pos) is not int or not 1 <= pos <= 6:
            continue
        key = (scope, role, pos, candidate.get("六亲"), candidate.get("地支"))
        previous = groups.get(key)
        if previous and (backup or previous["status"] not in ("insufficient_evidence", "reference_only")):
            continue
        groups[key] = dict(scope=scope, role=role, **_project(candidate, backup, basic, graph, clashes))
    return list(groups.values())
