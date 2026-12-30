"""空破的条件性解释。只取原盘事实，不生成事件日期或改写角色裁决。"""


from .liuyao_day_clash import dark_actions, day_clashes
from liuyao.assets import reading_copy

_COPY = reading_copy("void_break")


def _hit(row, key):
    return (row.get(key) or {}).get("成立") is True


def _recovery(row, flags, limits, calendar):
    items = []
    for flag in flags:
        if flag == "旬空":
            checks = ["出旬", "逢值填实"]
            if _hit(row, "日冲"):
                checks.append(_COPY["recovery"])
            else:
                checks.append(_COPY["recovery_2"])
            nodes = [key for key in ("出空", "填实") if (row.get(key) or {}).get("状态") == "candidate"]
        else:
            checks = [_COPY["recovery_3"], _COPY["recovery_4"]]
            nodes = ["出月"] if calendar.get("下一交节UTC微秒") else []
        items.append({"flag": flag, "checks": checks, "timing_conditions": nodes,
                      "recheck": [other for other in flags if other != flag] + limits})
    return items


def _evaluate(row, layer, flags, basic, conditions, clashes):
    pos = row["爻位"]
    strength = (row.get("旺衰") or {}).get("值")
    activity = "changed" if layer == "变爻" else row.get("动静")
    support, limits, potential = [], [], []
    known = strength in ("旺", "相", "休", "囚", "死") and activity in ("static", "moving", "changed")
    if strength in ("旺", "相"):
        support.append("月令" + strength)
    for name in ("月建", "日辰"):
        rel = (row.get(name + "作用") or {}).get("关系")
        if rel == "生":
            support.append(name + "生扶")
        elif rel == "克":
            limits.append(name + "克制")
        elif rel not in ("同行", "受生", "受克"):
            known = False
    if row.get("地支") and row["地支"] == (row.get("日辰作用") or {}).get("源地支"):
        support.append("临日辰")
    clash = clashes.get(pos) if layer == "本爻" else None
    if clash:
        potential.append(clash["note"])
    elif _hit(row, "日破"):
        limits.append("日破")
    if not clash and _hit(row, "暗动候选"):
        potential.append("暗动候选")
    if layer == "本爻":
        potential.extend(dark_actions(clashes, pos))
        for edge in basic.get("动静生克") or []:
            pair = edge.get("参与爻") or []
            if len(pair) != 2 or pair[1] != pos or edge.get("源动静") != "moving":
                continue
            relation = edge.get("关系")
            if relation in ("生", "克"):
                label = f"{pair[0]}爻动{relation}"
                if relation == "生":
                    potential.append(label)
                else:
                    limits.append(label + "待核")
        for condition in conditions:
            relation = condition.get("relation") or ""
            if condition.get("binding"):
                limits.append(_COPY["evaluate"])
            if relation == "回头生":
                potential.append(relation)
            elif "墓" in relation or relation in ("回头克", "化退神", "化绝"):
                limits.append(relation + "待核")
    limits = list(dict.fromkeys(limits))
    if not known:
        status, note = "unknown", _COPY["evaluate_2"]
    elif clash:
        status, note = "restricted", clash["note"]
    elif support and not limits and flags == ["旬空"]:
        status, note = "supported", _COPY["evaluate_3"]
    elif activity == "moving" and not limits and flags == ["旬空"]:
        status, note = "moving_void", _COPY["evaluate_4"]
    elif support or activity == "moving" or potential:
        status, note = "restricted", _COPY["evaluate_5"]
    elif activity == "changed":
        status, note = "pending", _COPY["evaluate_6"]
    else:
        status, note = "weak", _COPY["evaluate_7"]
    if layer == "变爻":
        note += _COPY["evaluate_8"]
    review = list(limits)
    if strength in ("休", "囚", "死") and not support:
        review.append(_COPY["evaluate_9"])
    if not known:
        review.append(_COPY["evaluate_10"])
    if potential:
        review.append("复核" + "、".join(potential) + "能否成立")
    return dict(layer=layer, position=pos, branch=row.get("地支"), flags=flags,
                strength=strength, activity=activity, support=support, potential=potential,
                limits=limits, status=status, note=note, recovery=_recovery(row, flags, review, basic.get("日月") or {}),
                after_release=_COPY["evaluate_11"] if review or not known else _COPY["evaluate_12"])


def void_break_effects(portable_chart, result, conditions_for, clashes=None):
    if clashes is None:
        clashes = day_clashes(portable_chart, result)
    digest = (result.get("actual_input") or {}).get("chart_sha256")
    if digest and digest != portable_chart.get("chart_sha256"):
        return []
    chart = portable_chart.get("chart") or {}
    basic = chart.get("基础关系事实") or {}
    graph = (chart.get("高级关系事实") or {}).get("关系图") or {}
    effects = []
    for layer, key in (("本爻", "爻"), ("变爻", "变爻")):
        for row in basic.get(key) or []:
            flags = [f for f in ("旬空", "月破") if _hit(row, f)]
            pos = row.get("爻位")
            if flags and type(pos) is int and 1 <= pos <= 6:
                effects.append(_evaluate(row, layer, flags, basic, conditions_for(graph, pos), clashes))
    return effects
