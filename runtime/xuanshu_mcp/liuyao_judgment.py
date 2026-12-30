"""Resolve subject roles and timing candidates without deciding outcomes."""

from __future__ import annotations

from liuyao.assets import load_json, reading_copy
from liuyao.timing_labels import TIMING_LABELS

from typing import Any

from .liuyao_analysis import (
    BRANCH_ELEMENT,
    CONTROLS,
    GENERATES,
    LIFE_PHASES,
    OPPOSITE,
    ZHI,
)

_COPY = reading_copy("judgment")

SHORT_FULL = {"父": "父母", "官": "官鬼", "兄": "兄弟", "妻": "妻财", "子": "子孙"}
FULL_SHORT = {full: short for short, full in SHORT_FULL.items()}
ELEMENT_BRANCHES = {
    "木": "寅卯",
    "火": "巳午",
    "土": "辰戌丑未",
    "金": "申酉",
    "水": "子亥",
}
SIX_HARMONY_OF = dict(zip(ZHI, "丑子亥戌酉申未午巳辰卯寅", strict=True))
PHASE_BRANCHES = {
    element: {phase: branch for branch, phase in phases.items()}
    for element, phases in LIFE_PHASES.items()
}

_EXCERPTS = load_json("literature/judgment-excerpts.json")
_COMMENTARY = load_json("annotations/judgment-notes.json")
_SOURCES = _COMMENTARY["sources"]
_NOTES = _COMMENTARY["notes"]
_PERIODS = {key: _EXCERPTS["periods"][label] for key, label in TIMING_LABELS.items()}

# Keep keyword matching independent of the quoted text.
CATEGORY_RULES: list[dict[str, Any]] = [
    {
        "六亲": "父",
        "类别": [
            "父母", "祖父母", "师长", "师傅", "师父", "岳父母",
            "天地", "城池", "墙垣", "宅舍", "房屋", "房产", "屋宇", "舟车", "车",
            "衣服", "雨具", "绸缎", "布匹", "文书", "文契", "合同", "书馆", "章奏", "奏章",
        ],
        "原文": (
            _EXCERPTS["categories"]["父"]
        ),
    },
    {
        "六亲": "官",
        "类别": [
            "功名", "官职", "官运", "升官", "官府", "官司", "官非", "诉讼",
            "雷霆", "鬼神", "邪祟", "盗", "贼", "乱臣", "丈夫", "夫",
        ],
        "原文": _EXCERPTS["categories"]["官"],
    },
    {
        "六亲": "兄",
        "类别": [
            "兄弟", "姐妹", "姊妹", "族中兄弟", "表兄", "堂兄", "结拜", "朋友", "同辈",
        ],
        "原文": _EXCERPTS["categories"]["兄"],
    },
    {
        "六亲": "妻",
        "类别": [
            "妻", "妾", "财", "财运", "求财", "赚钱", "钱", "货款", "欠款", "债",
            "货财", "珠宝", "仓库", "货物", "生意", "买卖",
        ],
        "原文": (
            _EXCERPTS["categories"]["妻"]
        ),
    },
    {
        "六亲": "子",
        "类别": [
            "子孙", "子女", "儿子", "女儿", "孩子", "女婿", "侄", "甥", "门生", "学生",
            "医药", "药", "僧", "道", "兵", "六畜", "禽兽", "宠物", "解忧", "喜事",
        ],
        "原文": (
            _EXCERPTS["categories"]["子"]
        ),
    },
    {
        "六亲": "世",
        "类别": ["姊丈", "妹夫"],
        "原文": _EXCERPTS["categories"]["世"],
    },
]
DUAL_RULES = _NOTES["dual"]

PERIOD_SOURCE = _SOURCES["period"]
YONGSHEN_SELECTION_RULESET = "liuyao_zengshan_buyi_yongshen_selection_v4"
EFFECTIVENESS_RULESET = "liuyao_zengshan_buyi_effectiveness_facts_v3"
EFFECTIVENESS_SOURCE = _SOURCES["effectiveness"]
HIDDEN_RULESET = "liuyao_zengshan_buyi_hidden_spirit_facts_v1"
HIDDEN_SOURCE = _SOURCES["hidden"]
ROLE_INTERACTION_RULESET = "liuyao_zengshan_buyi_role_interactions_v2"
ROLE_INTERACTION_SOURCE = _SOURCES["role_interaction"]


def _source_fact(rule: str, fact: str, source: str) -> dict[str, str]:
    return {"规则": rule, "事实": fact, "出处": source}


def resolve_yongshen(value: str) -> dict[str, Any]:
    """把调用方传入的六亲名或占类词解析为用神六亲（短名）。"""

    value = value.strip()
    if value in SHORT_FULL:
        return {"六亲": value, "占类": None, "说明": SHORT_FULL[value]}
    if value in FULL_SHORT:
        return {"六亲": FULL_SHORT[value], "占类": None, "说明": value}
    if value in DUAL_RULES:
        return {"六亲": value, "占类": value, "说明": DUAL_RULES[value]}
    if "婚" in value or "姻" in value:
        return {"六亲": "财官", "占类": "婚姻", "说明": DUAL_RULES["财官"]}
    # Specific kinship terms take precedence over a substring match.
    for keyword in ("姊丈", "妹夫"):
        if keyword in value:
            return {"六亲": "世", "占类": keyword, "说明": _EXCERPTS["categories"]["世"]}
    matches: list[tuple[dict[str, Any], str]] = []
    for rule in CATEGORY_RULES:
        keywords = [keyword for keyword in rule["类别"] if keyword in value]
        if keywords:
            matches.append((rule, max(keywords, key=len)))
    matched_relatives = {rule["六亲"] for rule, _ in matches}
    if len(matched_relatives) > 1:
        labels = "、".join(sorted(matched_relatives))
        raise ValueError(f"占类同时命中多个用神（{labels}）；请明确指定六亲或拆分问题")
    if matches:
        rule, keyword = matches[0]
        return {
            "六亲": rule["六亲"],
            "占类": keyword,
            "说明": rule["原文"],
        }
    raise ValueError(
        f"无法识别的用神/占类：{value}；可用六亲名（父/官/兄/妻/子）或占类词，{_NOTES['lookup_hint']}"
    )


def _line_targets(target: str) -> list[str]:
    if target == "财官" or target == "官财":
        return ["妻", "官"]
    if target == "世":
        return ["世"]
    return [target]


def _fact_lines_by_position(chart: dict[str, Any]) -> dict[int, dict[str, Any]]:
    facts = chart.get("断卦事实")
    if isinstance(facts, dict):
        lines = facts.get("爻")
        if isinstance(lines, list):
            return {
                int(line["爻位"]): line
                for line in lines
                if isinstance(line, dict) and type(line.get("爻位")) is int
            }

    basic = chart.get("基础关系事实")
    primary = chart.get("本卦")
    if not isinstance(basic, dict) or not isinstance(primary, dict):
        return {}
    audited_lines = basic.get("爻")
    if not isinstance(audited_lines, list):
        return {}
    najia = primary.get("納甲")
    relatives = primary.get("六親用神")
    if not isinstance(najia, list) or not isinstance(relatives, list):
        return {}
    normalized: dict[int, dict[str, Any]] = {}
    for item in audited_lines:
        if not isinstance(item, dict) or type(item.get("爻位")) is not int:
            continue
        position = int(item["爻位"])
        if position > len(najia) or position > len(relatives):
            continue

        def flag(field: str, line_item: dict[str, Any] = item) -> bool:
            value = line_item.get(field)
            return bool(value.get("成立")) if isinstance(value, dict) else False

        strength = item.get("旺衰")
        normalized[position] = {
            "爻位": position,
            "纳甲": najia[position - 1],
            "六亲": relatives[position - 1],
            "地支": item.get("地支"),
            "五行": item.get("五行"),
            "旺衰": strength.get("值") if isinstance(strength, dict) else None,
            "发动": item.get("动静") == "moving",
            "暗动": flag("暗动候选"),
            "旬空": flag("旬空"),
            "月破": flag("月破"),
            "日破": flag("日破"),
        }
    return normalized


def _calendar_selection_facts(chart: dict[str, Any]) -> dict[str, Any]:
    legacy = chart.get("断卦事实")
    if isinstance(legacy, dict):
        return legacy
    basic = chart.get("基础关系事实")
    if not isinstance(basic, dict):
        return {}
    environment = basic.get("日月")
    if not isinstance(environment, dict):
        return {}
    month = environment.get("月建")
    day = environment.get("日辰")
    if not isinstance(month, dict) or not isinstance(day, dict):
        return {}
    return {
        "月建": month.get("地支"),
        "日辰": day.get("干支"),
        "爻": list(_fact_lines_by_position(chart).values()),
    }


def _visible_candidate(
    target: str,
    position: int,
    source: str,
    fact: dict[str, Any] | None,
) -> dict[str, Any]:
    fact = fact or {}
    return {
        "目标六亲": target,
        "爻位": position,
        "来源层": source,
        "发动": bool(fact.get("发动")),
        "暗动": bool(fact.get("暗动")),
        "旬空": bool(fact.get("旬空")),
        "月破": bool(fact.get("月破")),
        "旺衰": fact.get("旺衰"),
    }


_CANDIDATE_LAYERS = ("本卦明现", "实际变爻", "日月代用", "本宫伏神")
_SELECTED_TARGET_STATUSES = {"single_visible_selected", "calendar_substitute_selected"}


def _relative_for_element(element: str, palace_element: str) -> str:
    offset = ("木火土金水".index(element) - "木火土金水".index(palace_element)) % 5
    return "兄子妻官父"[offset]


def _target_element(primary: dict[str, Any], target: str) -> str | None:
    if target not in SHORT_FULL:
        return None
    palace = str(primary.get("六亲基准宫") or "")
    palace_elements = dict(zip("乾兌離震巽坎艮坤", "金金火木木水土土", strict=True))
    palace_element = palace_elements.get(palace)
    if palace_element is None:
        elements = primary.get("五行")
        relatives = primary.get("六親用神")
        if not isinstance(elements, list) or not isinstance(relatives, list):
            return None
        possible = [
            candidate
            for candidate in "木火土金水"
            if all(
                element in "木火土金水"
                and relative in SHORT_FULL
                and _relative_for_element(str(element), candidate) == relative
                for element, relative in zip(elements, relatives, strict=False)
            )
        ]
        if len(possible) != 1:
            return None
        palace_element = possible[0]
    offset = "兄子妻官父".index(target)
    return "木火土金水"[("木火土金水".index(palace_element) + offset) % 5]


def _changed_value(changed: dict[str, Any], field: str, position: int) -> Any:
    values = changed.get(field)
    if not isinstance(values, list) or position > len(values):
        return None
    return values[position - 1]


def _finalize_target_result(
    result: dict[str, Any], *, evaluated_layers: list[tuple[str, int]], stop_layer: str
) -> dict[str, Any]:
    evaluated = {layer: count for layer, count in evaluated_layers}
    trace = []
    stopped = False
    for layer in _CANDIDATE_LAYERS:
        if stopped or layer not in evaluated:
            state = "not_evaluated_due_to_precedence"
            count = None
        else:
            count = evaluated[layer]
            state = "matched" if count else "no_candidate"
        trace.append({"层": layer, "状态": state, "候选数": count})
        if layer == stop_layer:
            stopped = True

    status = str(result["状态"])
    if status in _SELECTED_TARGET_STATUSES:
        final_state = "selected"
    elif status == "missing":
        final_state = "missing"
    else:
        final_state = "unresolved"
    recast_recommended = status == "missing" or status.startswith("hidden_candidate_")
    result["最终裁决"] = {
        "状态": final_state,
        "停止层": stop_layer,
        "可进入04C": status in _SELECTED_TARGET_STATUSES,
    }
    result["决策轨迹"] = trace
    result["另占条件"] = {
        "状态": "recommended" if recast_recommended else "not_required_by_04b",
        "必须用户明确授权": recast_recommended,
        "允许自动另占": False,
        "原因": (
            _COPY["finalize_target_result"]
            if recast_recommended
            else "当前状态不触发04B另占建议"
        ),
    }
    return result


def _month_strength(month_element: str, element: str) -> str:
    if element == month_element:
        return "旺"
    if GENERATES[month_element] == element:
        return "相"
    if GENERATES[element] == month_element:
        return "休"
    if CONTROLS[element] == month_element:
        return "囚"
    return "死"


def _hidden_candidate_assessment(
    candidate: dict[str, Any],
    facts: dict[str, Any],
) -> dict[str, Any]:
    """Apply the six usable and five unusable hidden-spirit conditions as facts."""

    month_branch = str(facts.get("月建") or "")
    day_pillar = str(facts.get("日辰") or "")
    day_branch = day_pillar[1] if len(day_pillar) >= 2 else ""
    xunkong = set(facts.get("旬空") or [])
    hidden_branch = str(candidate.get("地支") or "")
    hidden_element = str(candidate.get("五行") or "")
    raw_flying = candidate.get("飞神")
    flying: dict[str, Any] = raw_flying if isinstance(raw_flying, dict) else {}
    flying_branch = str(flying.get("地支") or "")
    flying_element = str(flying.get("五行") or "")
    raw_lines = facts.get("爻")
    lines: list[Any] = raw_lines if isinstance(raw_lines, list) else []
    position = candidate.get("爻位")
    flying_line = next(
        (
            line
            for line in lines
            if isinstance(line, dict) and line.get("爻位") == position
        ),
        {},
    )
    usable: list[dict[str, str]] = []
    unusable: list[dict[str, str]] = []

    if not all(
        value in BRANCH_ELEMENT or value in GENERATES
        for value in (month_branch, day_branch, hidden_branch, hidden_element)
    ):
        return {
            "规则集": HIDDEN_RULESET,
            "状态": "insufficient_evidence",
            "有用事实": usable,
            "无用事实": unusable,
            "说明": _COPY["hidden_candidate_assessment"],
        }

    month_element = BRANCH_ELEMENT[month_branch]
    day_element = BRANCH_ELEMENT[day_branch]
    hidden_strength = _month_strength(month_element, hidden_element)

    for label, source_element in (("月建", month_element), ("日辰", day_element)):
        if GENERATES[source_element] == hidden_element:
            usable.append(
                _source_fact(
                    "伏神得日月生",
                    f"{label}{source_element}生{hidden_element}",
                    HIDDEN_SOURCE,
                )
            )
    if hidden_strength in {"旺", "相"}:
        usable.append(_source_fact("伏神旺相", f"月令旺衰={hidden_strength}", HIDDEN_SOURCE))
    else:
        unusable.append(_source_fact("伏神休囚无气", f"月令旺衰={hidden_strength}", HIDDEN_SOURCE))

    if flying_element in GENERATES and GENERATES[flying_element] == hidden_element:
        usable.append(
            _source_fact("飞神生伏", f"{flying_element}生{hidden_element}", HIDDEN_SOURCE)
        )

    moving_support = [
        str(line.get("爻位"))
        for line in lines
        if isinstance(line, dict)
        and line.get("发动")
        and line.get("五行") in GENERATES
        and GENERATES[str(line["五行"])] == hidden_element
    ]
    if moving_support:
        usable.append(
            _source_fact("动爻生伏", f"生扶动爻={','.join(moving_support)}", HIDDEN_SOURCE)
        )

    flying_attacked_by: list[str] = []
    if flying_element in GENERATES and flying_branch in BRANCH_ELEMENT:
        for label, source_branch, source_element in (
            ("月建", month_branch, month_element),
            ("日辰", day_branch, day_element),
        ):
            if (
                OPPOSITE[source_branch] == flying_branch
                or CONTROLS[source_element] == flying_element
            ):
                flying_attacked_by.append(label)
        flying_attacked_by.extend(
            f"动爻{line.get('爻位')}"
            for line in lines
            if isinstance(line, dict)
            and line.get("发动")
            and (
                line.get("地支") == OPPOSITE[flying_branch]
                or CONTROLS.get(str(line.get("五行"))) == flying_element
            )
        )
    if flying_attacked_by:
        usable.append(
            _source_fact(
                "日月动爻冲克飞神",
                f"来源={','.join(flying_attacked_by)}",
                HIDDEN_SOURCE,
            )
        )

    flying_weakness: list[str] = []
    if flying_line.get("旬空"):
        flying_weakness.append("空")
    if flying_line.get("月破"):
        flying_weakness.append("破")
    if flying_line.get("旺衰") in {"休", "囚", "死"}:
        flying_weakness.append(str(flying_line["旺衰"]))
    if flying_line.get("日生旺墓绝") in {"墓", "绝"}:
        flying_weakness.append(str(flying_line["日生旺墓绝"]))
    if flying_weakness:
        usable.append(
            _source_fact(
                "飞神衰空破墓绝",
                f"飞神状态={','.join(flying_weakness)}",
                HIDDEN_SOURCE,
            )
        )

    hidden_attacked_by: list[str] = []
    for label, source_branch, source_element in (
        ("月建", month_branch, month_element),
        ("日辰", day_branch, day_element),
    ):
        if OPPOSITE[source_branch] == hidden_branch or CONTROLS[source_element] == hidden_element:
            hidden_attacked_by.append(label)
    if hidden_attacked_by:
        unusable.append(
            _source_fact(
                "伏神被日月冲克",
                f"来源={','.join(hidden_attacked_by)}",
                HIDDEN_SOURCE,
            )
        )

    flying_strength = flying_line.get("旺衰")
    if (
        flying_element in CONTROLS
        and CONTROLS[flying_element] == hidden_element
        and flying_strength in {"旺", "相"}
    ):
        unusable.append(_source_fact("旺相飞神克伏", f"飞神旺衰={flying_strength}", HIDDEN_SOURCE))

    tomb_or_extinct: list[str] = []
    phase_table = LIFE_PHASES[hidden_element]
    for label, branch in (("月建", month_branch), ("日辰", day_branch), ("飞神", flying_branch)):
        phase = phase_table.get(branch)
        if phase in {"墓", "绝"}:
            tomb_or_extinct.append(f"{label}{phase}")
    if tomb_or_extinct:
        unusable.append(
            _source_fact(
                "伏神墓绝于日月飞爻",
                f"状态={','.join(tomb_or_extinct)}",
                HIDDEN_SOURCE,
            )
        )

    if hidden_branch in xunkong:
        unusable.append(_source_fact("伏神值空", f"地支={hidden_branch}", HIDDEN_SOURCE))
    if hidden_branch == OPPOSITE[month_branch]:
        unusable.append(_source_fact("伏神月破", f"地支={hidden_branch}", HIDDEN_SOURCE))

    if usable and unusable:
        status = "mixed_unresolved"
        note = _COPY["hidden_candidate_assessment_2"]
    elif usable:
        status = "usable_recast_preferred"
        note = _NOTES["recast"]
    elif unusable:
        status = "unusable"
        note = _COPY["hidden_candidate_assessment_3"]
    else:
        status = "insufficient_evidence"
        note = _COPY["hidden_candidate_assessment_4"]
    return {
        "规则集": HIDDEN_RULESET,
        "状态": status,
        "月令旺衰": hidden_strength,
        "有用事实": usable,
        "无用事实": unusable,
        "说明": note,
    }


def _select_one_target(chart: dict[str, Any], target: str) -> dict[str, Any]:
    primary = chart.get("本卦")
    if not isinstance(primary, dict):
        return _finalize_target_result(
            {"六亲": target, "状态": "missing", "候选": [], "选定爻位": []},
            evaluated_layers=[],
            stop_layer="本卦明现",
        )
    line_facts = _fact_lines_by_position(chart)
    if target in {"世", "应"}:
        label = "世" if target == "世" else "應"
        positions = [
            index + 1
            for index, line_label in enumerate(primary.get("世應爻") or [])
            if line_label == label
        ]
        candidates = [
            _visible_candidate(target, position, f"本卦{target}爻", line_facts.get(position))
            for position in positions
        ]
        status = "single_visible_selected" if len(candidates) == 1 else "missing"
        return _finalize_target_result(
            {
                "六亲": target,
                "状态": status,
                "候选": candidates,
                "选定爻位": positions if len(positions) == 1 else [],
                "说明": (
                    _COPY["select_one_target"]
                    if target == "世"
                    else _COPY["select_one_target_2"]
                ),
            },
            evaluated_layers=[("本卦明现", len(candidates))],
            stop_layer="本卦明现",
        )

    relatives = primary.get("六親用神") or []
    visible = [
        _visible_candidate(target, index + 1, "本卦明爻", line_facts.get(index + 1))
        for index, relative in enumerate(relatives)
        if relative == target
    ]
    if visible:
        if len(visible) == 1:
            return _finalize_target_result(
                {
                    "六亲": target,
                    "状态": "single_visible_selected",
                    "候选": visible,
                    "选定爻位": [visible[0]["爻位"]],
                    "说明": _COPY["select_one_target_3"],
                },
                evaluated_layers=[("本卦明现", 1)],
                stop_layer="本卦明现",
            )
        return _finalize_target_result(
            {
                "六亲": target,
                "状态": "multiple_visible_unresolved",
                "候选": visible,
                "选定爻位": [],
                "逐项比较": [
                    {
                        "爻位": item["爻位"],
                        "发动": item["发动"],
                        "暗动": item["暗动"],
                        "旬空": item["旬空"],
                        "月破": item["月破"],
                        "旺衰": item["旺衰"],
                    }
                    for item in visible
                ],
                "说明": _NOTES["multiple"],
            },
            evaluated_layers=[("本卦明现", len(visible))],
            stop_layer="本卦明现",
        )

    changed = chart.get("之卦")
    changed_chart: dict[str, Any] = changed if isinstance(changed, dict) else {}
    raw_changed_relatives = changed_chart.get("六親用神")
    changed_relatives = raw_changed_relatives if isinstance(raw_changed_relatives, list) else []
    changed_candidates = [
        {
            **_visible_candidate(target, position, "变爻", line_facts.get(position)),
            "规范来源层": "实际变爻",
            "变后": {
                "纳甲": _changed_value(changed_chart, "納甲", position),
                "地支": _changed_value(changed_chart, "地支", position),
                "五行": _changed_value(changed_chart, "五行", position),
                "六亲": changed_relatives[position - 1],
            },
        }
        for position, fact in line_facts.items()
        if fact.get("发动")
        and position <= len(changed_relatives)
        and changed_relatives[position - 1] == target
    ]
    if changed_candidates:
        return _finalize_target_result(
            {
                "六亲": target,
                "状态": "changed_visible_unresolved",
                "候选": changed_candidates,
                "选定爻位": [],
                "说明": _NOTES["changed_only"],
            },
            evaluated_layers=[("本卦明现", 0), ("实际变爻", len(changed_candidates))],
            stop_layer="实际变爻",
        )

    hidden_candidates = primary.get("伏神列表")
    hidden: list[dict[str, Any]] = []
    if isinstance(hidden_candidates, list):
        hidden = [
            {**dict(item), "目标六亲": target, "来源层": "本宫伏神"}
            for item in hidden_candidates
            if isinstance(item, dict) and item.get("六亲") == target
        ]
    legacy_hidden = primary.get("伏神")
    if not hidden and isinstance(legacy_hidden, dict):
        relative = str(legacy_hidden.get("伏神六親") or "")
        seat = legacy_hidden.get("伏神排爻數字")
        if relative == target:
            najia = str(legacy_hidden.get("伏神爻") or "")
            branch = next((item for item in najia if item in ZHI), "")
            hidden = [
                {
                    "目标六亲": target,
                    "爻位": seat + 1 if type(seat) is int and 0 <= seat < 6 else None,
                    "纳甲": najia,
                    "地支": branch,
                    "五行": BRANCH_ELEMENT.get(branch),
                    "六亲": relative,
                    "来源层": "本宫伏神",
                }
            ]
    calendar_facts = _calendar_selection_facts(chart)
    month_branch = str(calendar_facts.get("月建") or "")
    day_pillar = str(calendar_facts.get("日辰") or "")
    day_branch = day_pillar[1] if len(day_pillar) >= 2 else ""
    target_element = _target_element(primary, target)
    substitutes = [
        {
            "目标六亲": target,
            "来源层": source,
            "地支": branch,
            "五行": BRANCH_ELEMENT[branch],
            "目标五行": target_element,
        }
        for source, branch in (("月建代用", month_branch), ("日辰代用", day_branch))
        if target_element is not None
        and branch in BRANCH_ELEMENT
        and BRANCH_ELEMENT[branch] == target_element
    ]
    if substitutes:
        return _finalize_target_result(
            {
                "六亲": target,
                "状态": "calendar_substitute_selected",
                "候选": substitutes,
                "选定爻位": [],
                "选定来源": substitutes,
                "伏神备查": hidden,
                "说明": _NOTES["calendar_substitute"],
            },
            evaluated_layers=[
                ("本卦明现", 0),
                ("实际变爻", 0),
                ("日月代用", len(substitutes)),
            ],
            stop_layer="日月代用",
        )
    if hidden:
        hidden = [
            {**item, "有效性": _hidden_candidate_assessment(item, calendar_facts)}
            for item in hidden
        ]
    if hidden:
        states = {item["有效性"]["状态"] for item in hidden}
        if states == {"usable_recast_preferred"}:
            status = "hidden_candidate_usable_recast_preferred"
        elif states == {"unusable"}:
            status = "hidden_candidate_unusable"
        elif states == {"insufficient_evidence"}:
            status = "hidden_candidate_insufficient_evidence"
        else:
            status = "hidden_candidate_conflict_unresolved"
        return _finalize_target_result(
            {
                "六亲": target,
                "状态": status,
                "候选": hidden,
                "选定爻位": [],
                "说明": _NOTES["hidden"],
            },
            evaluated_layers=[
                ("本卦明现", 0),
                ("实际变爻", 0),
                ("日月代用", 0),
                ("本宫伏神", len(hidden)),
            ],
            stop_layer="本宫伏神",
        )
    return _finalize_target_result(
        {
            "六亲": target,
            "状态": "missing",
            "候选": [],
            "选定爻位": [],
            "说明": _COPY["select_one_target_4"],
        },
        evaluated_layers=[
            ("本卦明现", 0),
            ("实际变爻", 0),
            ("日月代用", 0),
            ("本宫伏神", 0),
        ],
        stop_layer="本宫伏神",
    )


def _select_yongshen_lines(chart: dict[str, Any], target: str) -> dict[str, Any]:
    """Return source-layered candidates and select only an unambiguous visible line."""

    target_results = [_select_one_target(chart, item) for item in _line_targets(target)]
    candidates = [item for result in target_results for item in result["候选"]]
    candidate_positions = sorted(
        position
        for item in candidates
        if type(position := item.get("爻位")) is int
    )
    selected_positions = sorted(
        position for result in target_results for position in result["选定爻位"]
    )
    hidden = [item for item in candidates if item.get("来源层") == "本宫伏神"]
    if len(target_results) == 1:
        status = target_results[0]["状态"]
        note = target_results[0]["说明"]
    elif all(result["状态"] in _SELECTED_TARGET_STATUSES for result in target_results):
        status = "all_targets_selected"
        note = _COPY["select_yongshen_lines"]
    else:
        status = "partial_unresolved"
        note = _COPY["select_yongshen_lines_2"]
    all_selected = all(result["状态"] in _SELECTED_TARGET_STATUSES for result in target_results)
    recast_targets = [
        result["六亲"]
        for result in target_results
        if result["另占条件"]["状态"] == "recommended"
    ]
    return {
        "规则集": YONGSHEN_SELECTION_RULESET,
        "候选层优先级": list(_CANDIDATE_LAYERS),
        "裁决状态": status,
        "最终裁决": {
            "状态": "selected" if all_selected else "unresolved",
            "可进入04C": all_selected,
            "选定爻位": selected_positions,
            "选定日月来源": [
                item
                for result in target_results
                for item in result.get("选定来源", [])
            ],
        },
        "目标": target_results,
        "候选": candidates,
        "爻位": candidate_positions,
        "选定爻位": selected_positions,
        "伏神代用": bool(hidden),
        "伏神": hidden or None,
        "不确定": not all_selected,
        "另占条件": {
            "状态": "recommended" if recast_targets else "not_required_by_04b",
            "目标": recast_targets,
            "必须用户明确授权": bool(recast_targets),
            "允许自动另占": False,
            "新卦要求": "explicit_recast=true并生成新cast_id",
        },
        "可回放": True,
        "说明": note,
    }


def _branch_candidate(label: str, branch: str) -> dict[str, str]:
    return {"类别": label, "支": branch, "五行": BRANCH_ELEMENT[branch]}


def _period_items(
    line: dict[str, Any],
    branch: str,
    changed_branch: str | None,
    month_branch: str,
    day_branch: str,
    xunkong: list[str],
) -> list[dict[str, Any]]:
    'Generate candidate timing conditions for the current line.'

    element = line["五行"]
    moving = bool(line["发动"])
    items: list[dict[str, Any]] = []
    opposite = OPPOSITE[branch]
    partner = SIX_HARMONY_OF[branch]

    def add(rule: str, quote: str, candidates: list[dict[str, str]], note: str = "") -> None:
        items.append(
            {
                "规则": rule,
                "出处": PERIOD_SOURCE,
                "条款": quote,
                "候选": candidates,
                "说明": note,
            }
        )

    if not moving:
        add(
            TIMING_LABELS["timing-static"],
            _PERIODS["timing-static"],
            [_branch_candidate("值日", branch), _branch_candidate("冲日", opposite)],
            note=(
                _NOTES["dark_motion"]
                if line.get("暗动")
                else ""
            ),
        )
    else:
        add(
            TIMING_LABELS["timing-moving"],
            _PERIODS["timing-moving"],
            [_branch_candidate("合日", partner), _branch_candidate("值日", branch)],
        )

    if line.get("旬空"):
        add(
            TIMING_LABELS["timing-void"],
            _PERIODS["timing-void"],
            [_branch_candidate("出空填实", branch), _branch_candidate("冲空", opposite)],
            note=_NOTES["void"],
        )
    if line.get("月破"):
        add(
            TIMING_LABELS["timing-month-break"],
            _PERIODS["timing-month-break"],
            [_branch_candidate(_NOTES["month_break_match"], partner), _branch_candidate("值月填实", branch)],
        )
    day_phase = line.get("日生旺墓绝")
    if day_phase == "墓":
        tomb = PHASE_BRANCHES[element]["墓"]
        add(
            TIMING_LABELS["timing-tomb"],
            _PERIODS["timing-tomb"],
            [_branch_candidate("冲墓日", OPPOSITE[tomb])],
        )
    changes = line.get("变化事实") or []
    if "化进神" in changes:
        add(
            TIMING_LABELS["timing-advance"],
            _PERIODS["timing-advance"],
            [_branch_candidate("值日", branch), _branch_candidate("合日", partner)],
        )
    if "化退神" in changes and changed_branch:
        add(
            TIMING_LABELS["timing-retreat"],
            _PERIODS["timing-retreat"],
            [
                _branch_candidate("退神值日", changed_branch),
                _branch_candidate("退神冲日", OPPOSITE[changed_branch]),
            ],
            note=_NOTES["retreat"],
        )
    if moving and changed_branch:
        add(
            TIMING_LABELS["timing-changed"],
            _PERIODS["timing-changed"],
            [_branch_candidate("本爻值日", branch), _branch_candidate("变爻值日", changed_branch)],
        )
    if line.get("旺衰") == "旺" and (
        day_branch in ELEMENT_BRANCHES[element]
        or BRANCH_ELEMENT[day_branch] in GENERATES
        and GENERATES[BRANCH_ELEMENT[day_branch]] == element
    ):
        tomb = PHASE_BRANCHES[element]["墓"]
        add(
            TIMING_LABELS["timing-strong"],
            _PERIODS["timing-strong"],
            [_branch_candidate("太旺逢冲", opposite), _branch_candidate("太旺入墓", tomb)],
            note=_NOTES["strength"],
        )
    if line.get("旺衰") in {"休", "囚", "死"} or day_phase == "绝":
        parent_elements = [e for e, child in GENERATES.items() if child == element]
        parent_branches = [
            branch for e in parent_elements for branch in ELEMENT_BRANCHES[e]
        ]
        add(
            TIMING_LABELS["timing-weak"],
            _PERIODS["timing-weak"],
            [_branch_candidate("生神之日", b) for b in parent_branches],
            note=_NOTES["weakness"],
        )
    if "合" in (line.get("月建关系") or []) or "回头合" in changes:
        partner_branch = month_branch if "合" in (line.get("月建关系") or []) else changed_branch
        cands = [_branch_candidate("冲开本爻", opposite)]
        if partner_branch:
            cands.append(_branch_candidate("冲开合伴", OPPOSITE[partner_branch]))
        add(
            TIMING_LABELS["timing-harmony"],
            _PERIODS["timing-harmony"],
            cands,
        )
    return items


def _yuan_shen_branches(lines: list[dict[str, Any]], element: str) -> list[str]:
    return [
        line["地支"]
        for line in lines
        if line["五行"] in {e for e, child in GENERATES.items() if child == element}
    ]


def _martial_periods(
    lines: list[dict[str, Any]],
    line_index: int,
    branches: list[str],
    day_branch: str,
) -> list[dict[str, Any]]:
    'Evaluate support branches for the subject.'

    line = lines[line_index]
    element = line["五行"]
    yuan = _yuan_shen_branches(lines, element)
    moving_yuan = [
        b
        for b in yuan
        if any(line.get("地支") == b and (line.get("发动") or line.get("暗动")) for line in lines)
    ]
    out: list[dict[str, Any]] = []
    if line.get("旬空") and moving_yuan:
        out.append(
            {
                "规则": TIMING_LABELS["timing-shi-void"],
                "出处": PERIOD_SOURCE,
                "条款": _PERIODS["timing-shi-void"],
                "候选": [_branch_candidate("元神值日", b) for b in moving_yuan],
                "说明": _NOTES["moving_support"],
            }
        )
    static_yuan = [b for b in yuan if b not in moving_yuan]
    if line.get("旺衰") in {"休", "囚", "死"} and static_yuan:
        out.append(
            {
                "规则": TIMING_LABELS["timing-shi-weak"],
                "出处": PERIOD_SOURCE,
                "条款": _PERIODS["timing-shi-weak"],
                "候选": [_branch_candidate("元气逢冲", OPPOSITE[b]) for b in static_yuan],
                "说明": _NOTES["static_support"],
            }
        )
    return out


def _hua_ji_xiong(
    line: dict[str, Any],
    changed_relative: str | None,
    changed_branch: str | None,
    month_branch: str,
    day_branch: str,
    xunkong: list[str],
) -> dict[str, list[str]]:
    'Report mechanical change flags.'

    changes = line.get("变化事实") or []
    ji = []
    xiong = []
    if "回头生" in changes:
        ji.append("化回头生")
    if "化长生" in changes:
        ji.append("化长生")
    if "化帝旺" in changes:
        ji.append("化帝旺")
    if changed_relative == line.get("六亲"):
        ji.append("化扶助")
    if changed_branch in {month_branch, day_branch}:
        ji.append("化日月")
    if "回头克" in changes:
        xiong.append("化回头克")
    if "化墓" in changes:
        xiong.append("化墓")
    if "化绝" in changes:
        xiong.append("化绝")
    if changed_branch in xunkong:
        xiong.append("化空")
    if changed_relative == "官":
        xiong.append("化鬼")
    if "化退神" in changes:
        xiong.append("化退神")
    return {"化吉": ji, "化凶": xiong}


def _evidence(rule: str, fact: str, source: str = EFFECTIVENESS_SOURCE) -> dict[str, str]:
    return {"规则": rule, "事实": fact, "出处": source}


def _evidence_verdict(
    positive: list[dict[str, str]], negative: list[dict[str, str]]
) -> tuple[str, str]:
    if positive and negative:
        return "mixed_unresolved", "有力无力并见"
    if positive:
        return "support_only", "有力"
    if negative:
        return "weakness_only", "无力"
    return "insufficient_evidence", "证据不足"


def _line_effectiveness_profile(
    line: dict[str, Any],
    role: str,
    changed_branch: str | None,
    month_branch: str,
    day_branch: str,
    xunkong: list[str],
) -> dict[str, Any]:
    """Return source-labelled strength facts without reducing conflicts to a score."""

    branch = str(line.get("地支") or "")
    element = str(line.get("五行") or "")
    month_element = BRANCH_ELEMENT[month_branch]
    day_element = BRANCH_ELEMENT[day_branch]
    positive: list[dict[str, str]] = []
    negative: list[dict[str, str]] = []

    if line.get("旺衰") in {"旺", "相"}:
        positive.append(_evidence("月令旺相", f"旺衰={line['旺衰']}"))
    elif line.get("旺衰") in {"休", "囚", "死"}:
        negative.append(_evidence("月令休囚无气", f"旺衰={line['旺衰']}"))

    if branch == month_branch:
        positive.append(_evidence("临月建", f"地支={branch}"))
    elif GENERATES.get(month_element) == element:
        positive.append(_evidence("月建生扶", f"{month_branch}{month_element}生{element}"))
    elif CONTROLS.get(month_element) == element:
        negative.append(_evidence("月建克制", f"{month_branch}{month_element}克{element}"))

    if branch == day_branch:
        positive.append(_evidence("临日辰", f"地支={branch}"))
    elif GENERATES.get(day_element) == element:
        positive.append(_evidence("日辰生扶", f"{day_branch}{day_element}生{element}"))
    elif CONTROLS.get(day_element) == element:
        negative.append(_evidence("日辰克制", f"{day_branch}{day_element}克{element}"))

    phase = line.get("日生旺墓绝")
    if phase in {"长生", "帝旺"}:
        positive.append(_evidence("日逢生旺", f"日生旺墓绝={phase}"))
    elif phase in {"墓", "绝"}:
        negative.append(_evidence("日逢墓绝", f"日生旺墓绝={phase}"))

    if line.get("旬空"):
        negative.append(_evidence("旬空待裁", "旬空=True", _SOURCES["void"]))
        if line.get("发动"):
            positive.append(_evidence("动不为空", "旬空且发动", _SOURCES["void"]))
        if line.get("旺衰") in {"旺", "相"}:
            positive.append(_evidence("旺不为空", "旬空且旺相", _SOURCES["void"]))
    if line.get("月破"):
        negative.append(_evidence("月破", "月破=True", _SOURCES["void"]))
    if line.get("日破"):
        negative.append(_evidence("日破", "日破=True"))

    changes = set(line.get("变化事实") or [])
    for marker in ("回头生", "化长生", "化帝旺"):
        if marker in changes:
            positive.append(_evidence("动化生旺", marker))
    for marker in ("回头克", "化墓", "化绝", "化退神"):
        if marker in changes:
            negative.append(_evidence("动化受损", marker))
    if line.get("发动") and changed_branch:
        changed_element = BRANCH_ELEMENT[changed_branch]
        if changed_branch in {month_branch, day_branch}:
            positive.append(_evidence("化日月", f"变支={changed_branch}"))
        if changed_element == element:
            positive.append(_evidence("化扶助", f"{element}化{changed_element}"))
        if changed_branch in xunkong:
            negative.append(_evidence("化空", f"变支={changed_branch}"))

    verdict, label = _evidence_verdict(positive, negative)
    activity = "moving" if line.get("发动") else "dark_moving" if line.get("暗动") else "static"
    direction = {
        "用神": "主事",
        "元神": "生扶用神",
        "忌神": "克制用神",
        "仇神": "克制元神并生扶忌神",
    }[role]
    if verdict == "support_only":
        root_state = "rooted"
    elif verdict == "weakness_only":
        root_state = "weak"
    elif verdict == "mixed_unresolved":
        root_state = "unresolved"
    else:
        root_state = "insufficient_evidence"
    damage_markers = {
        marker
        for marker in ("回头克", "化墓", "化绝", "化退神")
        if marker in set(line.get("变化事实") or [])
    }
    return {
        "角色": role,
        "爻位": line.get("爻位"),
        "纳甲": line.get("纳甲"),
        "地支": branch,
        "五行": element,
        "作用方向": direction,
        "活动状态": activity,
        "有力事实": positive,
        "无力事实": negative,
        "证据状态": verdict,
        "有力无力": label,
        "状态摘要": {
            "根气": root_state,
            "发动": bool(line.get("发动")),
            "安静": not bool(line.get("发动")) and not bool(line.get("暗动")),
            "暗动": bool(line.get("暗动")),
            "旬空": bool(line.get("旬空")),
            "月破": bool(line.get("月破")),
            "日破": bool(line.get("日破")),
            "墓绝": [
                marker
                for marker in ("墓", "绝")
                if line.get("日生旺墓绝") == marker
            ]
            + sorted(damage_markers & {"化墓", "化绝"}),
            "受制事实数": len(negative),
            "被救事实数": len(positive),
        },
    }


def _role_clause(rule: str, fact: str) -> dict[str, str]:
    return _evidence(rule, fact, ROLE_INTERACTION_SOURCE)


def _moving_sources(
    lines: list[dict[str, Any]],
    target_position: int,
    target_element: str,
    relation: dict[str, str],
) -> list[int]:
    return [
        int(source["爻位"])
        for source in lines
        if type(source.get("爻位")) is int
        and int(source["爻位"]) != target_position
        and source.get("发动")
        and relation.get(str(source.get("五行"))) == target_element
    ]


def _same_element_moving_sources(
    lines: list[dict[str, Any]], target_position: int, target_element: str
) -> list[int]:
    return [
        int(source["爻位"])
        for source in lines
        if type(source.get("爻位")) is int
        and int(source["爻位"]) != target_position
        and source.get("发动")
        and source.get("五行") == target_element
    ]


def _three_tomb_facts(
    line: dict[str, Any],
    changed_branch: str | None,
    lines: list[dict[str, Any]],
) -> list[str]:
    element = str(line.get("五行") or "")
    if element not in LIFE_PHASES:
        return []
    tomb_branch = next(
        branch for branch, phase in LIFE_PHASES[element].items() if phase == "墓"
    )
    facts: list[str] = []
    if line.get("日生旺墓绝") == "墓":
        facts.append("日墓")
    if changed_branch == tomb_branch and line.get("发动"):
        facts.append("化墓")
    moving_tombs = [
        str(source.get("爻位"))
        for source in lines
        if source.get("发动")
        and source.get("爻位") != line.get("爻位")
        and source.get("地支") == tomb_branch
    ]
    if moving_tombs:
        facts.append(f"动墓={','.join(moving_tombs)}")
    return facts


def _changed_damage_facts(
    line: dict[str, Any],
    changed_branch: str | None,
    month_branch: str,
    day_branch: str,
) -> list[str]:
    if not line.get("发动") or not changed_branch:
        return []
    changes = set(line.get("变化事实") or [])
    facts = [marker for marker in ("化绝", "回头克") if marker in changes]
    if changed_branch == OPPOSITE[month_branch]:
        facts.append("化破")
    if changed_branch == OPPOSITE[day_branch]:
        facts.append("变爻逢日冲")
    return facts


def _role_interaction_assessment(
    line: dict[str, Any],
    role: str,
    changed_branch: str | None,
    lines: list[dict[str, Any]],
    month_branch: str,
    day_branch: str,
    xunkong: list[str],
    moving_positions: dict[str, set[int]],
    yong_root_status: str,
) -> dict[str, Any]:
    """Execute chapter-ten role clauses without converting them to a score."""

    position = int(line["爻位"])
    element = str(line.get("五行") or "")
    branch = str(line.get("地支") or "")
    month_element = BRANCH_ELEMENT[month_branch]
    day_element = BRANCH_ELEMENT[day_branch]
    strong = line.get("旺衰") in {"旺", "相"}
    weak = line.get("旺衰") in {"休", "囚", "死"}
    moving = bool(line.get("发动"))
    changes = set(line.get("变化事实") or [])
    changed_empty = bool(changed_branch and changed_branch in xunkong)
    supporting_movers = _moving_sources(lines, position, element, GENERATES)
    peer_movers = _same_element_moving_sources(lines, position, element)
    attacking_movers = _moving_sources(lines, position, element, CONTROLS)
    calendar_support = (
        month_element == element
        or day_element == element
        or GENERATES[month_element] == element
        or GENERATES[day_element] == element
    )
    calendar_attack = CONTROLS[month_element] == element or CONTROLS[day_element] == element
    supported = calendar_support or bool(supporting_movers or peer_movers)
    attacked = calendar_attack or bool(attacking_movers)
    tombs = _three_tomb_facts(line, changed_branch, lines)
    changed_damage = _changed_damage_facts(
        line, changed_branch, month_branch, day_branch
    )
    positive: list[dict[str, str]] = []
    negative: list[dict[str, str]] = []

    if role == "仇神":
        path_eligible = moving and bool(moving_positions["忌神"])
        return {
            "规则集": ROLE_INTERACTION_RULESET,
            "作用状态": "effective" if path_eligible else "relational_only",
            "有力条款": [],
            "无力条款": [],
            "前提": ["仇神与忌神同动"] if path_eligible else [],
            "中断点": [] if path_eligible else [_COPY["role_interaction_assessment"]],
            "说明": _NOTES["opposition"],
        }

    if role == "元神":
        if strong or branch in {month_branch, day_branch} or supported:
            positive.append(
                _role_clause(
                    "元神有力一",
                    _COPY["source_supported"],
                )
            )
        if moving and ("回头生" in changes or "化进神" in changes):
            positive.append(_role_clause("元神有力二", _COPY["moving_advance"]))
        if line.get("日生旺墓绝") in {"长生", "帝旺"}:
            positive.append(
                _role_clause("元神有力三", f"日辰{line['日生旺墓绝']}")
            )
        if moving and moving_positions["忌神"]:
            positive.append(_role_clause("元神有力四", _COPY["support_chain"]))
        if strong and moving and (line.get("旬空") or changed_empty):
            positive.append(_role_clause("元神有力五", _COPY["moving_void"]))

        if weak and (not moving or attacked):
            negative.append(_role_clause("元神无力一", _COPY["weak_damaged"]))
        if weak and (line.get("旬空") or line.get("月破")):
            negative.append(_role_clause("元神无力二", _COPY["weak_void"]))
        if weak and moving and "化退神" in changes:
            negative.append(_role_clause("元神无力三", _COPY["weak_retreat"]))
        if weak and line.get("日生旺墓绝") == "绝":
            negative.append(_role_clause("元神无力四", "衰而又绝"))
        if tombs:
            negative.append(_role_clause("元神无力五", f"入三墓：{','.join(tombs)}"))
        if weak and changed_damage:
            negative.append(
                _role_clause("元神无力六", _COPY["weak_change"].format(','.join(changed_damage)))
            )
    elif role == "忌神":
        if moving and (strong or branch in {month_branch, day_branch} or supported):
            positive.append(
                _role_clause(
                    "忌神有力一",
                    _COPY["opponent_supported"],
                )
            )
        if moving and ("回头生" in changes or "化进神" in changes):
            positive.append(_role_clause("忌神有力二", _COPY["moving_advance"]))
        if strong and moving and (line.get("旬空") or changed_empty):
            positive.append(_role_clause("忌神有力三", _COPY["moving_void"]))
        if moving and line.get("日生旺墓绝") in {"长生", "帝旺"}:
            positive.append(
                _role_clause("忌神有力四", f"发动且日辰{line['日生旺墓绝']}")
            )
        if moving and moving_positions["仇神"]:
            positive.append(_role_clause("忌神有力五", _COPY["opponent_chain"]))
        if moving and weak and not attacked:
            positive.append(_role_clause("动静生克·动爻", _COPY["moving_control"]))
        if not moving and strong and yong_root_status in {"rootless", "weak_unresolved"}:
            positive.append(_role_clause("动静生克·旺静爻", _COPY["static_control"]))

        if weak and (not moving or attacked):
            negative.append(_role_clause("忌神无力一", _COPY["weak_damaged"]))
        if not moving and (line.get("旬空") or line.get("月破")):
            negative.append(_role_clause("忌神无力二", _COPY["static_void"]))
        if tombs:
            negative.append(_role_clause("忌神无力三", f"入三墓：{','.join(tombs)}"))
        if weak and moving and "化退神" in changes:
            negative.append(_role_clause("忌神无力四", _COPY["weak_moving_retreat"]))
        if weak and line.get("日生旺墓绝") == "绝":
            negative.append(_role_clause("忌神无力五", "衰而又绝"))
        if moving and changed_damage:
            negative.append(
                _role_clause("忌神无力六", _COPY["change_damage"].format(','.join(changed_damage)))
            )
        if moving and moving_positions["元神"]:
            negative.append(_role_clause("忌神无力七", _COPY["redirect"]))

    if positive and negative:
        status = "mixed_unresolved"
    elif positive:
        status = "effective"
    elif negative:
        status = "ineffective"
    else:
        status = "insufficient_evidence"
    return {
        "规则集": ROLE_INTERACTION_RULESET,
        "作用状态": status,
        "有力条款": positive,
        "无力条款": negative,
        "前提": [
            _COPY["role_interaction_assessment_2"],
            _COPY["role_interaction_assessment_3"],
        ],
        "中断点": (
            [_COPY["role_interaction_assessment_4"]]
            if status == "mixed_unresolved"
            else [_COPY["role_interaction_assessment_5"]]
            if status == "insufficient_evidence"
            else [_COPY["inactive_limit"]]
            if status == "ineffective"
            else []
        ),
        "说明": _COPY["role_interaction_assessment_7"],
    }


def _yong_root_assessment(profile: dict[str, Any]) -> dict[str, Any]:
    positive = profile.get("有力事实") or []
    negative = profile.get("无力事实") or []
    negative_rules = {str(fact.get("规则")) for fact in negative}
    exact_rootless = "月破" in negative_rules and bool(
        negative_rules & {"日辰克制", "日破", "月建克制"}
    )
    if exact_rootless:
        status = "rootless"
        note = _NOTES["unrooted"]
    elif positive and negative:
        status = "mixed_unresolved"
        note = _COPY["yong_root_assessment"]
    elif positive:
        status = "rooted"
        note = _COPY["yong_root_assessment_2"]
    elif negative:
        status = "weak_unresolved"
        note = _COPY["yong_root_assessment_3"]
    else:
        status = "insufficient_evidence"
        note = _COPY["yong_root_assessment_4"]
    return {
        "规则集": ROLE_INTERACTION_RULESET,
        "状态": status,
        "说明": note,
    }


def _yong_qualification(root: dict[str, Any]) -> dict[str, Any]:
    root_status = str(root["状态"])
    status = {
        "rooted": "effective",
        "rootless": "ineffective",
        "mixed_unresolved": "mixed_unresolved",
        "weak_unresolved": "unresolved",
        "insufficient_evidence": "insufficient_evidence",
    }[root_status]
    return {
        "规则集": ROLE_INTERACTION_RULESET,
        "作用状态": status,
        "前提": ["用神已由04B唯一选定", "根气事实已逐项登记"],
        "中断点": (
            [_COPY["rootless_pressure"]]
            if root_status == "rootless"
            else [_COPY["root_conflict"]]
            if root_status == "mixed_unresolved"
            else [_COPY["root_pending"]]
            if root_status in {"weak_unresolved", "insufficient_evidence"}
            else []
        ),
        "说明": _COPY["yong_qualification"],
    }


def _advanced_conditions_for_position(
    advanced_relations: dict[str, Any] | None, position: int
) -> list[dict[str, Any]]:
    if not isinstance(advanced_relations, dict):
        return []
    graph = advanced_relations.get("关系图")
    if not isinstance(graph, dict):
        return []
    marker = f"{position}爻"
    conditions: list[dict[str, Any]] = []
    for category, facts in graph.items():
        if not isinstance(facts, list):
            continue
        for fact in facts:
            if not isinstance(fact, dict):
                continue
            participants = fact.get("参与方")
            if not isinstance(participants, list) or not any(
                marker in str(participant) for participant in participants
            ):
                continue
            qualification = fact.get("资格")
            ordering = fact.get("顺序")
            conditions.append(
                {
                    "fact_id": fact.get("fact_id"),
                    "类别": category,
                    "关系": fact.get("关系"),
                    "条件状态": (fact.get("条件") or {}).get("状态")
                    if isinstance(fact.get("条件"), dict)
                    else None,
                    "资格状态": qualification.get("状态")
                    if isinstance(qualification, dict)
                    else None,
                    "顺序状态": ordering.get("状态")
                    if isinstance(ordering, dict)
                    else None,
                    "消费状态": "preserved_not_auto_consumed",
                }
            )
    return conditions


def _path_state(qualification: str, *, blocked: bool = False) -> str:
    if blocked:
        return "blocked"
    if qualification == "effective":
        return "effective"
    if qualification == "ineffective":
        return "inactive"
    return "unresolved"


def _interaction_chain(
    roles: dict[str, list[dict[str, Any]]],
    root: dict[str, Any],
    month_branch: str,
    day_branch: str,
    advanced_relations: dict[str, Any] | None = None,
) -> dict[str, Any]:
    yuan = roles["元神"]
    ji = roles["忌神"]
    chou = roles["仇神"]
    chains: list[dict[str, Any]] = []
    moving_yuan = [item for item in yuan if item["活动状态"] == "moving"]
    moving_ji = [item for item in ji if item["活动状态"] == "moving"]
    moving_chou = [item for item in chou if item["活动状态"] == "moving"]
    if moving_yuan and moving_ji:
        chains.append(
            {
                "类型": _COPY["interaction_chain"],
                "状态": "continuous_generation",
                "参与爻位": {
                    "忌神": [item["爻位"] for item in moving_ji],
                    "元神": [item["爻位"] for item in moving_yuan],
                },
                "出处": _SOURCES["strength"],
            }
        )
    if moving_ji and moving_chou:
        chains.append(
            {
                "类型": _COPY["interaction_chain_2"],
                "状态": "hostile_chain",
                "参与爻位": {
                    "仇神": [item["爻位"] for item in moving_chou],
                    "忌神": [item["爻位"] for item in moving_ji],
                },
                "出处": _SOURCES["roles"],
            }
        )

    yong_element = str(roles["用神"][0]["五行"])
    month_element = BRANCH_ELEMENT[month_branch]
    day_element = BRANCH_ELEMENT[day_branch]
    support_sources = [
        label
        for label, element in (("月建", month_element), ("日辰", day_element))
        if GENERATES[element] == yong_element
    ]
    control_sources = [
        label
        for label, element in (("月建", month_element), ("日辰", day_element))
        if CONTROLS[element] == yong_element
    ]
    continuous_generation = any(
        chain["状态"] == "continuous_generation" for chain in chains
    )
    hostile_chain = any(chain["状态"] == "hostile_chain" for chain in chains)
    support_sources.extend(
        f"元神爻{item['爻位']}"
        for item in yuan
        if item.get("作用资格", {}).get("作用状态") == "effective"
        or (continuous_generation and item["活动状态"] == "moving")
    )
    control_sources.extend(
        f"忌神爻{item['爻位']}"
        for item in ji
        if item.get("作用资格", {}).get("作用状态") == "effective"
        and not continuous_generation
    )
    paths: list[dict[str, Any]] = []
    for source in support_sources:
        if source in {"月建", "日辰"}:
            paths.append(
                {
                    "源": source,
                    "目标": "用神",
                    "关系": "生",
                    "状态": "effective",
                    "前提": [_COPY["calendar_support"]],
                    "中断点": [],
                    "出处": ROLE_INTERACTION_SOURCE,
                }
            )
    for source in control_sources:
        if source in {"月建", "日辰"}:
            paths.append(
                {
                    "源": source,
                    "目标": "用神",
                    "关系": "克",
                    "状态": "effective",
                    "前提": [_COPY["calendar_pressure"]],
                    "中断点": [],
                    "出处": ROLE_INTERACTION_SOURCE,
                }
            )

    rootless = root["状态"] == "rootless"
    for item in yuan:
        qualification = item.get("作用资格") or {}
        qualification_state = str(qualification.get("作用状态"))
        structural = _advanced_conditions_for_position(
            advanced_relations, int(item["爻位"])
        )
        paths.append(
            {
                "源": f"元神爻{item['爻位']}",
                "目标": "用神",
                "关系": "生",
                "状态": _path_state(qualification_state, blocked=rootless),
                "前提": list(qualification.get("前提") or []),
                "中断点": list(qualification.get("中断点") or [])
                + ([_COPY["interaction_chain_3"]] if rootless else [])
                + (
                    ["关联03C结构的资格/顺序仍未裁决，保留但不自动改写本路径"]
                    if structural
                    else []
                ),
                "结构条件": structural,
                "出处": ROLE_INTERACTION_SOURCE,
            }
        )
    for item in ji:
        qualification = item.get("作用资格") or {}
        qualification_state = str(qualification.get("作用状态"))
        redirected = continuous_generation and item["活动状态"] == "moving"
        structural = _advanced_conditions_for_position(
            advanced_relations, int(item["爻位"])
        )
        paths.append(
            {
                "源": f"忌神爻{item['爻位']}",
                "目标": "元神" if redirected else "用神",
                "关系": "生" if redirected else "克",
                "状态": (
                    "redirected_continuous_generation"
                    if redirected
                    else _path_state(qualification_state)
                ),
                "前提": list(qualification.get("前提") or []),
                "中断点": list(qualification.get("中断点") or [])
                + (
                    [_COPY["interaction_chain_4"]]
                    if redirected
                    else []
                )
                + (
                    ["关联03C结构的资格/顺序仍未裁决，保留但不自动改写本路径"]
                    if structural
                    else []
                ),
                "结构条件": structural,
                "出处": ROLE_INTERACTION_SOURCE,
            }
        )
    for item in chou:
        qualification = item.get("作用资格") or {}
        if qualification.get("作用状态") != "effective":
            continue
        for target, relation in (("忌神", "生"), ("元神", "克")):
            paths.append(
                {
                    "源": f"仇神爻{item['爻位']}",
                    "目标": target,
                    "关系": relation,
                    "状态": "effective",
                    "前提": list(qualification.get("前提") or []),
                    "中断点": [],
                    "结构条件": _advanced_conditions_for_position(
                        advanced_relations, int(item["爻位"])
                    ),
                    "出处": ROLE_INTERACTION_SOURCE,
                }
            )

    if root["状态"] == "rootless" and support_sources:
        balance = "rootless_support_cannot_raise"
    elif support_sources and control_sources:
        balance = "support_and_control_unresolved"
    elif support_sources:
        balance = "support_only"
    elif control_sources:
        balance = "control_only"
    else:
        balance = "no_effective_source"
    if continuous_generation and hostile_chain:
        balance = "competing_chains_unresolved"
    return {
        "规则集": ROLE_INTERACTION_RULESET,
        "用神根气": root,
        "关系链": chains,
        "作用路径": paths,
        "克处逢生": {
            "状态": balance,
            "生源": support_sources,
            "克源": control_sources,
            "生源数量": len(support_sources),
            "克源数量": len(control_sources),
            "数量用途": "inventory_only_not_weight_or_majority",
            "说明": "数量只作来源清单校验；生克并见、资格冲突或链路竞争均保持未决",
        },
    }


def _role_elements(yong_element: str) -> dict[str, list[str]]:
    yuan = [element for element, child in GENERATES.items() if child == yong_element]
    ji = [element for element, child in CONTROLS.items() if child == yong_element]
    chou = [
        element
        for element in GENERATES
        if any(GENERATES[element] == target for target in ji)
        and any(CONTROLS[element] == target for target in yuan)
    ]
    return {"用神": [yong_element], "元神": sorted(yuan), "忌神": sorted(ji), "仇神": sorted(chou)}


def _effectiveness_facts(
    selection: dict[str, Any],
    lines: list[dict[str, Any]],
    changed_branches: list[str],
    month_branch: str,
    day_branch: str,
    xunkong: list[str],
    advanced_relations: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build 用神/元神/忌神 fact tables for uniquely selected visible targets."""

    line_by_position = {
        int(line["爻位"]): line
        for line in lines
        if isinstance(line, dict) and type(line.get("爻位")) is int
    }
    targets: list[dict[str, Any]] = []
    unresolved: list[dict[str, str]] = []
    calendar_targets = 0
    for target in selection.get("目标") or []:
        positions = target.get("选定爻位") or []
        if target.get("状态") == "calendar_substitute_selected":
            sources = target.get("选定来源") or []
            element = sources[0].get("五行") if sources else None
            role_elements = _role_elements(str(element)) if element in GENERATES else None
            targets.append(
                {
                    "目标六亲": target.get("六亲"),
                    "用神爻位": None,
                    "用神五行": element,
                    "日月代用": sources,
                    "角色身份": role_elements,
                    "角色事实": {"用神": [], "元神": [], "忌神": [], "仇神": []},
                    "生克裁决": {
                        "规则集": ROLE_INTERACTION_RULESET,
                        "状态": "calendar_substitute_bounded",
                        "用神根气": {
                            "规则集": ROLE_INTERACTION_RULESET,
                            "状态": "calendar_substitute",
                            "说明": _COPY["effectiveness_facts"],
                        },
                        "关系链": [],
                        "作用路径": [
                            {
                                "源": source.get("来源层"),
                                "目标": "环境用神",
                                "关系": "代用",
                                "状态": "effective",
                                "前提": [_COPY["effectiveness_facts_2"]],
                                "中断点": [_COPY["effectiveness_facts_3"]],
                                "出处": _SOURCES["hidden_month"],
                            }
                            for source in sources
                        ],
                        "克处逢生": {
                            "状态": "not_applicable_without_line_target",
                            "生源": [],
                            "克源": [],
                            "数量用途": "inventory_only_not_weight_or_majority",
                            "说明": _COPY["effectiveness_facts_4"],
                        },
                        "中断点": [_COPY["effectiveness_facts_5"]],
                        "说明": _COPY["effectiveness_facts_6"],
                    },
                }
            )
            calendar_targets += 1
            continue
        if len(positions) != 1:
            unresolved.append({"六亲": str(target.get("六亲")), "状态": str(target.get("状态"))})
            continue
        position = int(positions[0])
        yong_line = line_by_position.get(position)
        if yong_line is None or yong_line.get("五行") not in GENERATES:
            unresolved.append({"六亲": str(target.get("六亲")), "状态": "missing_fact_line"})
            continue
        yong_element = str(yong_line["五行"])
        role_elements = _role_elements(yong_element)
        yuan_elements = set(role_elements["元神"])
        ji_elements = set(role_elements["忌神"])
        chou_elements = set(role_elements["仇神"])
        roles: dict[str, list[dict[str, Any]]] = {
            "用神": [],
            "元神": [],
            "忌神": [],
            "仇神": [],
        }
        raw_role_lines: dict[str, list[dict[str, Any]]] = {
            "用神": [],
            "元神": [],
            "忌神": [],
            "仇神": [],
        }
        for line in lines:
            if not isinstance(line, dict) or type(line.get("爻位")) is not int:
                continue
            line_position = int(line["爻位"])
            role = None
            if line_position == position:
                role = "用神"
            elif line.get("五行") in yuan_elements:
                role = "元神"
            elif line.get("五行") in ji_elements:
                role = "忌神"
            elif line.get("五行") in chou_elements:
                role = "仇神"
            if role is None:
                continue
            changed_branch = (
                changed_branches[line_position - 1]
                if line.get("发动") and line_position <= len(changed_branches)
                else None
            )
            profile = _line_effectiveness_profile(
                line, role, changed_branch, month_branch, day_branch, xunkong
            )
            roles[role].append(profile)
            raw_role_lines[role].append(line)
        moving_positions = {
            role: {
                int(line["爻位"])
                for line in role_lines
                if line.get("发动") and type(line.get("爻位")) is int
            }
            for role, role_lines in raw_role_lines.items()
        }
        root = _yong_root_assessment(roles["用神"][0])
        roles["用神"][0]["状态摘要"]["根气"] = root["状态"]
        roles["用神"][0]["作用资格"] = _yong_qualification(root)
        roles["用神"][0]["结构条件"] = _advanced_conditions_for_position(
            advanced_relations, position
        )
        for role in ("元神", "忌神", "仇神"):
            for profile, line in zip(roles[role], raw_role_lines[role], strict=True):
                line_position = int(line["爻位"])
                changed_branch = (
                    changed_branches[line_position - 1]
                    if line.get("发动") and line_position <= len(changed_branches)
                    else None
                )
                profile["作用资格"] = _role_interaction_assessment(
                    line,
                    role,
                    changed_branch,
                    lines,
                    month_branch,
                    day_branch,
                    xunkong,
                    moving_positions,
                    str(root["状态"]),
                )
                profile["结构条件"] = _advanced_conditions_for_position(
                    advanced_relations, line_position
                )
        interaction = _interaction_chain(
            roles,
            root,
            month_branch,
            day_branch,
            advanced_relations,
        )
        targets.append(
            {
                "目标六亲": target.get("六亲"),
                "用神爻位": position,
                "用神五行": yong_element,
                "角色身份": role_elements,
                "元神五行": sorted(yuan_elements),
                "忌神五行": sorted(ji_elements),
                "仇神五行": sorted(chou_elements),
                "角色事实": roles,
                "生克裁决": interaction,
            }
        )

    if targets and unresolved:
        status = "partial_targets_analyzed"
    elif targets and calendar_targets == len(targets):
        status = "calendar_substitute_analyzed"
    elif targets:
        status = "selected_targets_analyzed"
    else:
        status = "yongshen_unresolved"
    return {
        "规则集": EFFECTIVENESS_RULESET,
        "状态": status,
        "目标": targets,
        "未分析目标": unresolved,
        "说明": _NOTES["interaction_scope"],
    }


def add_duanyu_layer(chart: object, yongshen_value: str | None = None) -> object:
    """附加用神选择与候选应期；未给用神时只登记缺省说明。"""

    if not isinstance(chart, dict):
        return chart
    primary = chart.get("本卦")
    changed = chart.get("之卦")
    facts = chart.get("断卦事实")
    if (
        not isinstance(primary, dict)
        or not isinstance(changed, dict)
        or not isinstance(facts, dict)
    ):
        return chart

    if yongshen_value is None or not str(yongshen_value).strip():
        chart["用神"] = {
            "已指定": False,
            "说明": "未指定用神；可传 yongshen（父/官/兄/妻/子或占类词）启用断语层",
        }
        chart["断语"] = {
            "规则集": "liuyao_zengshan_buyi_duanyu_v1",
            "候选应期": [],
            "说明": "未指定用神，不生成候选",
        }
        return chart

    branches = primary.get("地支", [])
    changed_branches = changed.get("地支", [])
    changed_relatives = changed.get("六親用神", [])
    month_pillar = facts.get("月建")
    day_pillar = str(facts.get("日辰") or "")
    day_branch = day_pillar[1] if len(day_pillar) >= 2 else ZHI[0]
    xunkong = facts.get("旬空") or []
    month_branch = month_pillar if isinstance(month_pillar, str) else ZHI[0]

    lines = facts.get("爻") or []
    # 事实层各爻无“地支”键；先统一补齐，供元神/应期条款读取。
    for index, raw_line in enumerate(lines):
        if isinstance(raw_line, dict) and index < len(branches):
            raw_line["地支"] = branches[index]
    resolved = resolve_yongshen(str(yongshen_value))
    target = resolved["六亲"]
    selection = _select_yongshen_lines(chart, target)

    line_by_position = {int(line["爻位"]): line for line in lines if isinstance(line, dict)}
    shi_positions = [
        idx + 1 for idx, label in enumerate(primary.get("世應爻") or []) if label == "世"
    ]

    profile: list[dict[str, Any]] = []
    periods: list[dict[str, Any]] = []
    # A hidden candidate is not its flying line. Do not borrow the flying
    # line's strength, transformations or periods; 04C never borrows flying-line facts.
    positions = selection.get("选定爻位") or []
    for position in positions:
        line = line_by_position.get(int(position))
        if line is None:
            continue
        branch = branches[position - 1] if position - 1 < len(branches) else ""
        changed_branch = (
            changed_branches[position - 1] if position - 1 < len(changed_branches) else None
        )
        changed_relative = (
            changed_relatives[position - 1] if position - 1 < len(changed_relatives) else None
        )
        if not branch:
            continue
        profile.append(
            {
                "爻位": position,
                "纳甲": line.get("纳甲"),
                "六亲": line.get("六亲"),
                "地支": branch,
                "旺衰": line.get("旺衰"),
                "旬空": line.get("旬空"),
                "月破": line.get("月破"),
                "发动": line.get("发动"),
                "暗动": line.get("暗动"),
                "日生旺墓绝": line.get("日生旺墓绝"),
                "变化事实": line.get("变化事实") or [],
                "化吉化凶": _hua_ji_xiong(
                    line, changed_relative, changed_branch, month_branch, day_branch, xunkong
                ) if line.get("发动") else {"化吉": [], "化凶": []},
                "是否世爻": position in shi_positions,
            }
        )
        periods.extend(
            _period_items(line, branch, changed_branch, month_branch, day_branch, xunkong)
        )
        if position in shi_positions:
            periods.extend(_martial_periods(lines, position - 1, branches, day_branch))

    chart["用神"] = {
        "已指定": True,
        "指定": str(yongshen_value),
        "六亲": target,
        "占类": resolved.get("占类"),
        "说明": resolved.get("说明"),
        "选用": selection,
        "爻": profile,
        "作用事实": _effectiveness_facts(
            selection,
            lines,
            changed_branches,
            month_branch,
            day_branch,
            xunkong,
        ),
    }
    chart["断语"] = {
        "规则集": "liuyao_zengshan_buyi_duanyu_v1",
        "候选应期": periods,
        "伏神分析状态": "未实现，未借用飞神事实" if selection.get("伏神代用") else "不适用",
        "化吉化凶依据": _SOURCES["change"],
        "说明": _NOTES["candidate_scope"],
    }
    return chart
