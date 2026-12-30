"""按原盘爻位汇总动变信息。"""
from liuyao.assets import reading_copy

_COPY = reading_copy("moving")

_RETURN = ("回头生", "回头克")
_TREND = ("化进神", "化退神")


def _side(row, identity):
    return {
        "branch": row.get("地支"), "element": row.get("五行"), "relative": identity.get("六亲"),
        "strength": (row.get("旺衰") or {}).get("值"),
        "month": (row.get("月建作用") or {}).get("关系"),
        "day": (row.get("日辰作用") or {}).get("关系"),
        "flags": [k for k in ("旬空", "月破", "日破") if (row.get(k) or {}).get("成立") is True],
    }


def _relations(edges, pos, original, changed):
    facts = {}
    for edge in edges:
        if edge.get("参与方") != [f"本卦{pos}爻", f"之卦{pos}爻"]:
            continue
        condition = edge.get("条件") or {}
        if condition.get("状态") != "matched":
            continue
        if (condition.get("原支", original["branch"]) != original["branch"]
                or condition.get("变支", changed["branch"]) != changed["branch"]):
            continue
        name = edge.get("关系")
        if name and name not in facts:
            facts[name] = {"relation": name, "source": edge.get("来源规则"),
                           "qualification": (edge.get("资格") or {}).get("状态"),
                           "order": (edge.get("顺序") or {}).get("状态")}
    return facts


def _contexts(groups, pos):
    contexts = []
    for group in groups:
        roles = [line["role"] for line in group["lines"] if line["position"] == pos]
        if group["position"] == pos:
            roles.insert(0, "用神")
        if roles:
            contexts.append({**{k: group[k] for k in ("scope", "role", "position", "conditional")},
                             "roles": roles})
    return contexts


def _interpret(original, changed, facts, complete):
    checks = []
    for label, side in (("本爻", original), ("变爻", changed)):
        if side["strength"] not in ("旺", "相", "休", "囚", "死"):
            checks.append(label + "旺衰待核")
        elif side["strength"] in ("休", "囚", "死"):
            checks.append(label + _COPY["interpret"])
        if side["day"] == "克" or side["month"] == "克":
            checks.append(label + _COPY["interpret_2"])
        for flag in side["flags"]:
            checks.append(label + flag + _COPY["interpret_3"])
    if not complete:
        checks.append(_COPY["interpret_4"])
    for name in ("化墓", "化绝", "回头合", "回头冲", "化伏吟", "化反吟"):
        if name in facts:
            checks.append(name + _COPY["interpret_5"])
    if "化进神" in facts:
        checks.append(_COPY["interpret_6"])
    if "化退神" in facts:
        if original["strength"] in ("旺", "相") and original["day"] in ("生", "同行"):
            checks.append(_COPY["interpret_7"])
        else:
            checks.append(_COPY["interpret_8"])
    if any(f["qualification"] != "effective" for f in facts.values()):
        checks.append(_COPY["interpret_9"])
    if len(facts) > 1 and any(f["order"] == "unresolved" for f in facts.values()):
        checks.append(_COPY["interpret_10"])
    if not complete:
        status = "incomplete"
    elif not facts:
        status = "no_match"
    elif all(f["qualification"] in ("inactive", "ineffective", "blocked") for f in facts.values()):
        status = "blocked"
    else:
        status = "conditional" if checks else "effective"
    return status, checks


def moving_effects(portable_chart, groups):
    chart = portable_chart.get("chart") or {}
    basic = chart.get("基础关系事实") or {}
    changes = (chart.get("高级关系事实") or {}).get("关系图") or {}
    changed = {r.get("爻位"): r for r in basic.get("变爻") or []}
    pairs = {r.get("爻位"): r for r in (chart.get("动变对应") or {}).get("爻") or []}
    effects = {}
    for base in basic.get("爻") or []:
        pos = base.get("爻位")
        if type(pos) is not int or not 1 <= pos <= 6 or pos in effects:
            continue
        if base.get("动静") != "moving" or base.get("爻值") not in (6, 9):
            continue
        if "动爻" in chart and pos not in (chart["动爻"] or []):
            continue
        pair = pairs.get(pos, {})
        if pair.get("发动") is False:
            continue
        original = _side(base, pair.get("本卦") or {})
        new = _side(changed.get(pos, {}), pair.get("之卦") or {})
        complete = bool(original["branch"] and new["branch"] and isinstance(changes.get("动变"), list))
        for label, side in (("本卦", original), ("之卦", new)):
            if (pair.get(label) or {}).get("地支", side["branch"]) != side["branch"]:
                complete = False
        facts = _relations(changes.get("动变") or [], pos, original, new) if complete else {}
        status, checks = _interpret(original, new, facts, complete)
        # Share constraints across relations at the same position.
        for fact in facts.values():
            fact["status"] = ("blocked" if fact["qualification"] in ("inactive", "ineffective", "blocked")
                              else status)
        effects[pos] = dict(position=pos, original=original, changed=new,
                            return_effect=[k for k in _RETURN if k in facts],
                            progression=[k for k in _TREND if k in facts],
                            other=[k for k in facts if k not in _RETURN + _TREND],
                            evidence=list(facts.values()), status=status, checks=checks,
                            contexts=_contexts(groups, pos))
    return [effects[p] for p in sorted(effects)]
