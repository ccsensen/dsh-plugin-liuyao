"""用神两现的条件对照。只读本次原盘与供应商裁决，独立保存解释依据。"""
from __future__ import annotations

from itertools import combinations

from .liuyao_day_clash import dark_actions, day_clashes
from liuyao.assets import reading_copy

_COPY = reading_copy("comparison")


def _line(candidate, basic, changes):
    position = candidate["爻位"]
    row = next((r for r in basic.get("爻", []) if r.get("爻位") == position), {})
    support, restraint = [], []
    known = True
    for name in ("月建", "日辰"):
        relation = row.get(name + "作用", {}).get("关系")
        if relation == "生":
            support.append(name + "生")
        elif relation == "克":
            restraint.append(name + "克")
        elif relation not in ("同行", "受生", "受克"):
            known = False
    # Keep relation counts separate from the decision.
    potential = []
    for edge in basic.get("动静生克", []):
        pair = edge.get("参与爻", [])
        if (len(pair) == 2 and pair[1] == position and edge.get("源动静") == "moving"
                and edge.get("关系") in ("生", "克")):
            potential.append(f"{pair[0]}爻动{edge['关系']}")
    for edge in changes:
        if (edge.get("参与方") == [f"本卦{position}爻", f"之卦{position}爻"]
                and edge.get("关系") in ("回头生", "回头克")):
            potential.append(edge["关系"])
    notes = []
    if candidate.get("旬空"):
        notes.append(_COPY["line"])
        if candidate.get("发动") or candidate.get("旺衰") in ("旺", "相"):
            notes.append(_COPY["line_2"])
    if candidate.get("月破"):
        notes.append(_COPY["line_3"])
    return {
        "position": position, "branch": row.get("地支"), "element": row.get("五行"),
        "strength": candidate.get("旺衰"), "moving": candidate.get("发动"),
        "dark_moving": candidate.get("暗动"), "void": candidate.get("旬空"),
        "month_break": candidate.get("月破"), "day_break": row.get("日破", {}).get("成立"),
        "supported_by": support if known else None, "controlled_by": restraint if known else None,
        "conditional_relations": potential, "notes": notes,
    }


def _advantages(a, b):
    """返回双方各自有利的条件，不计分、不按爻位先后破同分。"""
    left, right = [], []
    for key, preferred, reason in (
        ("moving", True, "明动"), ("void", False, "不旬空"),
        ("month_break", False, "不月破"), ("day_break", False, "不日破"),
    ):
        if type(a[key]) is bool and type(b[key]) is bool and a[key] != b[key]:
            (left if a[key] == preferred else right).append(reason)
    strength = {"旺": True, "相": True, "休": False, "囚": False, "死": False}
    sa, sb = strength.get(a["strength"]), strength.get(b["strength"])
    if sa is not None and sb is not None and sa != sb:
        (left if sa else right).append("旺相")
    for key, preferred, reason in (("supported_by", True, "得日月生"),
                                   ("controlled_by", False, _COPY["advantages"])):
        if a[key] is not None and b[key] is not None and bool(a[key]) != bool(b[key]):
            (left if bool(a[key]) == preferred else right).append(reason)
    return left, right


def _compare(scope, role, target, basic, changes, clashes):
    candidates = target.get("候选") or []
    if len(candidates) < 2 or not all(
        c.get("来源层") == "本卦明爻" and c.get("目标六亲") == role
        and type(c.get("爻位")) is int and 1 <= c["爻位"] <= 6 for c in candidates
    ):
        return None
    lines = [_line(c, basic, changes) for c in candidates]
    for line in lines:
        line["conditional_relations"].extend(dark_actions(clashes, line["position"]))
        clash = clashes.get(line["position"])
        if clash:
            status = clash["status"]
            line["dark_moving"] = None if status == "pending" else status == "dark_moving"
            line["day_break"] = None if status == "pending" else status == "day_break"
            line["notes"].append(clash["note"])
        elif line["dark_moving"]:
            line["notes"].append(_COPY["compare"])
    positions = {line["position"] for line in lines}
    if len(positions) != len(lines):
        return None
    selected = target.get("选定爻位") or []
    possible = positions.copy()
    for a, b in combinations(lines, 2):
        left, right = _advantages(a, b)
        for current, other, reasons in ((a, b, left), (b, a, right)):
            if reasons:
                current["notes"].append(f"相对{other['position']}爻：" + "、".join(reasons))
                possible.discard(other["position"])
    complete = all(
        line["strength"] in ("旺", "相", "休", "囚", "死")
        and all(type(line[k]) is bool for k in ("moving", "dark_moving", "void", "month_break", "day_break"))
        and line["supported_by"] is not None for line in lines
    )
    preferred = None
    if selected:
        reason = _COPY["compare_2"]
    elif not complete:
        reason = _COPY["compare_3"]
    elif len(possible) != 1:
        reason = _COPY["compare_4"]
    elif any(line["conditional_relations"] or line["dark_moving"] for line in lines):
        reason = _COPY["compare_5"]
    else:
        preferred = next(iter(possible))
        reason = _COPY["compare_6"].format(preferred)
    for line in lines:
        pos = line["position"]
        line["disposition"] = ("原盘选定" if pos in selected else "优先参考" if pos == preferred
                               else "对照" if selected else "保留")
        if pos in selected:
            line["notes"].append(target.get("说明") or "原盘已选定")
        elif not line["notes"]:
            line["notes"].append(_COPY["compare_7"] if complete else _COPY["compare_8"])
    return {"scope": scope, "role": role, "provider_status": target.get("状态"),
            "selected_positions": selected, "preferred_position": preferred, "reason": reason,
            "provider_note": target.get("说明"), "lines": lines}


def compare_candidates(portable_chart: dict, result: dict, clashes=None) -> list[dict]:
    """同一分析中取用、旺衰常重复返回同组候选，主体与事项则须分别处理。"""
    chart = portable_chart.get("chart") or {}
    digest = (result.get("actual_input") or {}).get("chart_sha256")
    if not chart or (digest and digest != portable_chart.get("chart_sha256")):
        return []
    if clashes is None:
        clashes = day_clashes(portable_chart, result)
    basic = chart.get("基础关系事实") or {}
    changes = (chart.get("高级关系事实") or {}).get("关系图", {}).get("动变", [])
    analyses = (result.get("data") or {}).get("analyses") or {}
    groups = []
    for name in ("use_candidates", "strength_factors", "timing_candidates"):
        candidates = (analyses.get(name) or {}).get("candidates")
        if not isinstance(candidates, dict):
            continue
        for scope in ("subject", "event"):
            for item in candidates.get(scope) or []:
                for target in (item.get("selection") or {}).get("目标") or []:
                    role = target.get("六亲")
                    if role not in ("父", "兄", "子", "妻", "官") or role != item.get("role"):
                        continue
                    group = _compare(scope, role, target, basic, changes, clashes)
                    if group and group not in groups:
                        groups.append(group)
    return groups
