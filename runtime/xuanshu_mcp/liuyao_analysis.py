"""Deterministic Liuyao fact layer derived from an assembled Najia chart."""

from __future__ import annotations

import re
from typing import Any

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
BRANCH_ELEMENT = dict(zip(ZHI, "水土木木土火火土金金土水", strict=True))
GENERATES = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
CONTROLS = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
OPPOSITE = dict(zip(ZHI, "午未申酉戌亥子丑寅卯辰巳", strict=True))
SIX_HARMONIES = {frozenset(pair) for pair in ("子丑", "寅亥", "卯戌", "辰酉", "巳申", "午未")}
SIX_HARMS = {frozenset(pair) for pair in ("子未", "丑午", "寅巳", "卯辰", "申亥", "酉戌")}
PUNISHMENT_GROUPS = (
    frozenset("寅巳申"),
    frozenset("丑戌未"),
    frozenset("子卯"),
)
SELF_PUNISHMENTS = set("辰午酉亥")
THREE_HARMONIES = (
    ("申", "子", "辰", "水"),
    ("巳", "酉", "丑", "金"),
    ("寅", "午", "戌", "火"),
    ("亥", "卯", "未", "木"),
)
LIFE_PHASES = {
    "金": {"巳": "长生", "酉": "帝旺", "丑": "墓", "寅": "绝"},
    "木": {"亥": "长生", "卯": "帝旺", "未": "墓", "申": "绝"},
    "水": {"申": "长生", "子": "帝旺", "辰": "墓", "巳": "绝"},
    "土": {"申": "长生", "子": "帝旺", "辰": "墓", "巳": "绝"},
    "火": {"寅": "长生", "午": "帝旺", "戌": "墓", "亥": "绝"},
}
ADVANCE = {
    "亥": "子",
    "寅": "卯",
    "巳": "午",
    "申": "酉",
    "丑": "辰",
    "辰": "未",
    "未": "戌",
    "戌": "丑",
}
RETREAT = {target: source for source, target in ADVANCE.items()}


def _pillars(date_text: str) -> tuple[str, str]:
    match = re.fullmatch(r"(..)年(..)月(..)日(..)時", date_text)
    if not match:
        raise ValueError(f"无法从日期字段读取干支：{date_text}")
    return match.group(2), match.group(3)


def _xunkong(day_pillar: str) -> list[str]:
    gan_index = GAN.index(day_pillar[0])
    zhi_index = ZHI.index(day_pillar[1])
    xun_start = (zhi_index - gan_index) % 12
    return [ZHI[(xun_start - 2) % 12], ZHI[(xun_start - 1) % 12]]


def _wangshuai(month_element: str, line_element: str) -> str:
    if line_element == month_element:
        return "旺"
    if GENERATES[month_element] == line_element:
        return "相"
    if GENERATES[line_element] == month_element:
        return "休"
    if CONTROLS[line_element] == month_element:
        return "囚"
    return "死"


def _change_facts(original: str, changed: str) -> list[str]:
    """Return non-interpretive moving-line relationships from branch to branch."""

    facts: list[str] = []
    if ADVANCE.get(original) == changed:
        facts.append("化进神")
    if RETREAT.get(original) == changed:
        facts.append("化退神")
    if original == changed:
        facts.append("化伏吟")
    if OPPOSITE[original] == changed:
        facts.append("回头冲")
    if frozenset((original, changed)) in SIX_HARMONIES:
        facts.append("回头合")

    original_element = BRANCH_ELEMENT[original]
    changed_element = BRANCH_ELEMENT[changed]
    if GENERATES[changed_element] == original_element:
        facts.append("回头生")
    if CONTROLS[changed_element] == original_element:
        facts.append("回头克")
    phase = LIFE_PHASES[original_element].get(changed)
    if phase:
        facts.append(f"化{phase}")
    return facts


def _branch_relations(first: str, second: str) -> list[str]:
    relations: list[str] = []
    pair = frozenset((first, second))
    if pair in SIX_HARMONIES:
        relations.append("合")
    if OPPOSITE[first] == second:
        relations.append("冲")
    if pair in SIX_HARMS:
        relations.append("害")
    if (
        (first == second and first in SELF_PUNISHMENTS)
        or any(first in group and second in group for group in PUNISHMENT_GROUPS)
    ):
        relations.append("刑")
    return relations


def _hexagram_relations(branches: list[str]) -> list[str]:
    pairs = ((branches[index], branches[index + 3]) for index in range(3))
    relations = [set(_branch_relations(first, second)) for first, second in pairs]
    facts: list[str] = []
    if all("合" in relation for relation in relations):
        facts.append("六合卦")
    if all("冲" in relation for relation in relations):
        facts.append("六冲卦")
    return facts


def _three_harmony_groups(branches: list[str]) -> list[str]:
    """Return complete three-harmony groups (三合局) present in six branches."""

    present = set(branches)
    return [
        f"{first}{second}{third}{element}局"
        for first, second, third, element in THREE_HARMONIES
        if {first, second, third} <= present
    ]


def _three_harmony_formation(
    branches: list[str],
    changed_branches: list[str],
    lines: list[dict[str, Any]],
) -> list[str]:
    """Evaluate the supported combinations using the given line states."""

    formations: list[str] = []
    for first, second, third, element in THREE_HARMONIES:
        trio = (first, second, third)
        trio_set = set(trio)
        present = [index for index in range(6) if branches[index] in trio_set]
        labels: list[str] = []

        # Single moving line.
        if len(present) == 2:
            for moving in present:
                if not lines[moving]["发动"]:
                    continue
                changed = changed_branches[moving]
                if changed in trio_set and changed != branches[moving]:
                    labels.append("一爻动成局")
                    break

        # Mixed activity.
        if len(present) == 3:
            moving_indices = [
                index
                for index in present
                if lines[index]["发动"] or lines[index]["暗动"]
            ]
            static = [index for index in present if index not in moving_indices]
            if len(moving_indices) >= 2 and static:
                labels.append("两爻动一爻静成局")

        # Inner positions.
        if lines[0]["发动"] and lines[2]["发动"] and not lines[1]["发动"]:
            changed_pair = {changed_branches[0], changed_branches[2]}
            middle = branches[1]
            if (
                len(changed_pair) == 2
                and changed_pair <= trio_set
                and middle in trio_set
                and middle not in changed_pair
            ):
                labels.append("内卦初三动成局")

        # Outer positions.
        if lines[3]["发动"] and lines[5]["发动"] and not lines[4]["发动"]:
            changed_pair = {changed_branches[3], changed_branches[5]}
            middle = branches[4]
            if (
                len(changed_pair) == 2
                and changed_pair <= trio_set
                and middle in trio_set
                and middle not in changed_pair
            ):
                labels.append("外卦四六动成局")

        for label in labels:
            formations.append(f"{first}{second}{third}{element}局·{label}")
    return formations


def add_fact_layer(chart: object) -> object:
    """Add mechanical calendar/line facts without producing a divinatory judgment."""

    if not isinstance(chart, dict):
        return chart
    date_text = chart.get("日期")
    primary = chart.get("本卦")
    changed_hexagram = chart.get("之卦")
    stalk = chart.get("大衍筮法")
    if (
        not isinstance(date_text, str)
        or not isinstance(primary, dict)
        or not isinstance(changed_hexagram, dict)
    ):
        return chart
    if not isinstance(stalk, (list, tuple)) or not stalk:
        return chart

    month_pillar, day_pillar = _pillars(date_text)
    month_branch = month_pillar[1]
    day_branch = day_pillar[1]
    month_break = OPPOSITE[month_branch]
    day_clash = OPPOSITE[day_branch]
    xunkong = _xunkong(day_pillar)
    raw_lines = str(stalk[0])

    branches = primary.get("地支", [])
    elements = primary.get("五行", [])
    najia = primary.get("納甲", [])
    relatives = primary.get("六親用神", [])
    beasts = primary.get("六獸", [])
    changed_branches = changed_hexagram.get("地支", [])
    changed_najia = changed_hexagram.get("納甲", [])
    if not all(
        len(values) == 6
        for values in (
            branches,
            elements,
            najia,
            relatives,
            beasts,
            changed_branches,
            changed_najia,
        )
    ):
        return chart

    lines: list[dict[str, Any]] = []
    for index in range(6):
        branch = branches[index]
        moving = len(raw_lines) == 6 and raw_lines[index] in "69"
        strength = _wangshuai(BRANCH_ELEMENT[month_branch], elements[index])
        day_opposed = branch == day_clash
        month_relations = _branch_relations(branch, month_branch)
        day_relations = _branch_relations(branch, day_branch)
        lines.append(
            {
                "爻位": index + 1,
                "纳甲": najia[index],
                "六亲": relatives[index],
                "六兽": beasts[index],
                "五行": elements[index],
                "旺衰": strength,
                "发动": moving,
                "旬空": branch in xunkong,
                "月破": branch == month_break,
                "日冲": day_opposed,
                "月建关系": month_relations,
                "日辰关系": day_relations,
                "日生旺墓绝": LIFE_PHASES[elements[index]].get(day_branch),
                "暗动": not moving and day_opposed and strength in {"旺", "相"},
                "日破": not moving and day_opposed and strength in {"休", "囚", "死"},
                "变爻": changed_najia[index] if moving else None,
                "变化事实": (
                    _change_facts(branch, changed_branches[index]) if moving else []
                ),
            }
        )

    line_relations = []
    for first_index in range(6):
        for second_index in range(first_index + 1, 6):
            relations = _branch_relations(branches[first_index], branches[second_index])
            if relations:
                line_relations.append(
                    {
                        "爻位": [first_index + 1, second_index + 1],
                        "地支": [branches[first_index], branches[second_index]],
                        "关系": relations,
                    }
                )

    primary_relations = _hexagram_relations(branches)
    changed_relations = _hexagram_relations(changed_branches)
    transition = [
        f"{source}变{target}"
        for source in primary_relations
        for target in changed_relations
        if source != target
    ]
    post_change_branches = [
        changed_branches[index]
        if len(raw_lines) == 6 and raw_lines[index] in "69"
        else branches[index]
        for index in range(6)
    ]

    chart["断卦事实"] = {
        "月建": month_branch,
        "日辰": day_pillar,
        "旬空": xunkong,
        "月破": month_break,
        "日冲": day_clash,
        "爻": lines,
        "爻间关系": line_relations,
        "本卦关系": primary_relations,
        "之卦关系": changed_relations,
        "卦变关系": transition,
        "三合局": {
            "本卦": _three_harmony_groups(branches),
            "之卦": _three_harmony_groups(changed_branches),
            "动变后": _three_harmony_groups(post_change_branches),
            "成局": _three_harmony_formation(branches, changed_branches, lines),
        },
        "规则集": "liuyao_zengshan_buyi_facts_v4",
        "说明": "仅为机械规则事实，不包含吉凶断语",
    }
    return chart
