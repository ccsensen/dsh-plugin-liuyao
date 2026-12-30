"""投影原盘的日冲裁决。"""
from liuyao.assets import reading_copy

_COPY = reading_copy("day_clash")


def _judge(row, edges):
    pos = row["爻位"]
    strength = (row.get("旺衰") or {}).get("值")
    support, limits, pending, potential = [], [], [], []
    for key in ("旬空", "月破"):
        value = (row.get(key) or {}).get("成立")
        if value is True:
            pending.append(_COPY["judge"] if key == "旬空" else _COPY["judge_2"])
        elif value is not False:
            pending.append(key + "资料不足")
    for name in ("月建", "日辰"):
        relation = (row.get(name + "作用") or {}).get("关系")
        if relation == "生":
            support.append(name + "生扶")
        elif relation == "克":
            limits.append(name + "克制")
        elif relation not in ("同行", "受克", "受生"):
            pending.append(name + "作用不明")
    for edge in edges:
        pair = edge.get("参与爻") or []
        relation = edge.get("关系")
        if (len(pair) != 2 or pair[1] != pos or pair[0] == pos
                or edge.get("源动静") != "moving" or relation not in ("生", "克")):
            continue
        label = f"{pair[0]}爻动{relation}"
        if edge.get("作用资格") == "effective":
            (support if relation == "生" else limits).append(label)
        elif edge.get("作用资格") not in ("inactive", "ineffective", "blocked"):
            (potential if relation == "生" else pending).append(label + "资格待核")
    if strength not in ("旺", "相", "休", "囚", "死"):
        pending.append(_COPY["judge_3"])
    strong = strength in ("旺", "相")
    if not (strong or support):
        pending.extend(potential)
    if (strong or support) and limits:
        pending.append(_COPY["judge_4"])
    if pending:
        status, note = "pending", "待判断，" + "、".join(pending)
    elif strong or support:
        status, note = "dark_moving", _COPY["judge_5"] + ("旺相" if strong else "得扶")
    else:
        status, note = "day_break", _COPY["judge_6"]
    # Keep direction and effectiveness separate.
    actions = []
    if status == "dark_moving":
        for edge in edges:
            pair = edge.get("参与爻") or []
            if (len(pair) == 2 and pair[0] == pos and pair[1] != pos
                    and edge.get("关系") in ("生", "克")):
                actions.append({"target": pair[1], "relation": edge["关系"]})
    return dict(position=pos, branch=row.get("地支"), strength=strength, status=status,
                note=note, support=support, limits=limits, pending=pending, potential=potential, actions=actions,
                provider_day_break=(row.get("日破") or {}).get("成立"),
                provider_dark_candidate=(row.get("暗动候选") or {}).get("成立"))


def day_clashes(portable_chart, result):
    digest = (result.get("actual_input") or {}).get("chart_sha256")
    if digest and digest != portable_chart.get("chart_sha256"):
        return {}
    basic = (portable_chart.get("chart") or {}).get("基础关系事实") or {}
    return {r["爻位"]: _judge(r, basic.get("动静生克") or [])
            for r in basic.get("爻") or []
            if type(r.get("爻位")) is int and 1 <= r["爻位"] <= 6 and r.get("动静") == "static"
            and (r.get("日冲") or {}).get("成立") is True}


def dark_actions(clashes, target):
    return [f"{pos}爻暗动{action['relation']}" for pos, clash in clashes.items()
            for action in clash["actions"] if action["target"] == target]
