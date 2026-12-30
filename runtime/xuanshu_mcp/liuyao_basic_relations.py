"""Audited mechanical month/day and line relations for Liuyao core charts."""

from __future__ import annotations
from . import calendar_input as host_time

import re
from datetime import date, datetime, timedelta
from typing import Any, cast

from .liuyao_source_policy import current_source_state

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
BRANCH_ELEMENT = dict(zip(ZHI, "水土木木土火火土金金土水", strict=True))
GENERATES = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
CONTROLS = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
OPPOSITE = dict(zip(ZHI, "午未申酉戌亥子丑寅卯辰巳", strict=True))

BASIC_RELATIONS_SCHEMA = "liuyao_basic_relations_v1"
BASIC_RELATIONS_RULESET = "liuyao_month_day_line_relations_v1"
SOURCE_STATE = "provisional_mechanical_pending_owner_freeze"
NO_CONFLICT = "none_recorded"


class BasicRelationError(ValueError):
    """Raised when a core chart cannot produce deterministic basic relations."""


def xunkong_for_day(day_pillar: str) -> tuple[str, str]:
    """Return the two void branches for a valid sexagenary day pillar."""

    if len(day_pillar) != 2 or day_pillar[0] not in GAN or day_pillar[1] not in ZHI:
        raise BasicRelationError(f"invalid day pillar: {day_pillar}")
    stem_index = GAN.index(day_pillar[0])
    branch_index = ZHI.index(day_pillar[1])
    # A valid sexagenary pair always has stem/branch indices of equal parity.
    if stem_index % 2 != branch_index % 2:
        raise BasicRelationError(f"non-sexagenary day pillar: {day_pillar}")
    xun_start = (branch_index - stem_index) % 12
    return ZHI[(xun_start - 2) % 12], ZHI[(xun_start - 1) % 12]


def strength_for_month(month_element: str, line_element: str) -> str:
    """Return the five-state seasonal relation used by the frozen fact layer."""

    if month_element not in GENERATES or line_element not in GENERATES:
        raise BasicRelationError(
            "month and line elements must be one of wood/fire/earth/metal/water"
        )
    if line_element == month_element:
        return "旺"
    if GENERATES[month_element] == line_element:
        return "相"
    if GENERATES[line_element] == month_element:
        return "休"
    if CONTROLS[line_element] == month_element:
        return "囚"
    return "死"


def element_relation(source: str, target: str) -> str:
    """Return a directional five-element fact without assigning effectiveness."""

    if source not in GENERATES or target not in GENERATES:
        raise BasicRelationError("source and target must be one of wood/fire/earth/metal/water")
    if source == target:
        return "同行"
    if GENERATES[source] == target:
        return "生"
    if CONTROLS[source] == target:
        return "克"
    if GENERATES[target] == source:
        return "受生"
    return "受克"


def _source_fields(rule: str, triggers: list[str]) -> dict[str, object]:
    return {
        "触发字段": triggers,
        "来源规则": rule,
        "冲突状态": NO_CONFLICT,
        "认证状态": SOURCE_STATE,
    }


def _next_branch_date(pillar_date: date, day_branch: str, target_branch: str) -> str:
    delta = (ZHI.index(target_branch) - ZHI.index(day_branch)) % 12
    if delta == 0:
        delta = 12
    return (pillar_date + timedelta(days=delta)).isoformat()


def _calendar_pillar_date(instant: datetime) -> date:
    """Map civil time to the project's documented 23:00 sexagenary day."""

    if host_time.snapshot():
        return date.fromisoformat(host_time.facts()["day_base"])
    return (instant + timedelta(days=1)).date() if instant.hour == 23 else instant.date()


def _environment_relation(
    label: str, source_branch: str, target_element: str, line_position: int
) -> dict[str, object]:
    source_element = BRANCH_ELEMENT[source_branch]
    return {
        "参与方": [label, f"{line_position}爻"],
        "方向": f"{label}->{line_position}爻",
        "源地支": source_branch,
        "源五行": source_element,
        "目标五行": target_element,
        "关系": element_relation(source_element, target_element),
        **_source_fields(
            "liuyao-five-elements-directional-001",
            [f"基础关系事实.日月.{label}.地支", f"本卦.五行[{line_position - 1}]"],
        ),
    }


def _line_state(
    *,
    position: int,
    raw_value: int,
    branch: str,
    element: str,
    month_branch: str,
    day_branch: str,
    day_pillar: str,
    void_branches: tuple[str, str],
    pillar_date: date,
) -> dict[str, object]:
    moving = raw_value in {6, 9}
    strength = strength_for_month(BRANCH_ELEMENT[month_branch], element)
    day_clash = branch == OPPOSITE[day_branch]
    is_void = branch in void_branches
    next_xun = pillar_date + timedelta(days=10 - GAN.index(day_pillar[0]))
    out_of_void: dict[str, object] = {
        "状态": "candidate" if is_void else "not_applicable",
        "说明": "日粒度资格边界，不是现实事件应验日。",
        **_source_fields(
            "liuyao-xunkong-release-candidate-001",
            ["基础关系事实.日月.日辰.旬首", f"基础关系事实.爻[{position - 1}].旬空"],
        ),
    }
    fill: dict[str, object] = {
        "状态": "candidate" if is_void else "not_applicable",
        "说明": "只列同支日候选，不代表应期或吉凶。",
        **_source_fields(
            "liuyao-xunkong-fill-candidate-001",
            [f"基础关系事实.爻[{position - 1}].旬空", f"本卦.地支[{position - 1}]"],
        ),
    }
    if is_void:
        out_of_void["下一旬边界日期"] = next_xun.isoformat()
        fill["候选日支"] = branch
        fill["候选日期"] = _next_branch_date(pillar_date, day_branch, branch)
    state: dict[str, object] = {
        "爻位": position,
        "爻值": raw_value,
        "动静": "moving" if moving else "static",
        "地支": branch,
        "五行": element,
        "月建作用": _environment_relation("月建", month_branch, element, position),
        "日辰作用": _environment_relation("日辰", day_branch, element, position),
        "旺衰": {
            "值": strength,
            **_source_fields(
                "liuyao-month-command-five-state-001",
                ["基础关系事实.日月.月建.五行", f"本卦.五行[{position - 1}]"],
            ),
        },
        "月破": {
            "成立": branch == OPPOSITE[month_branch],
            "冲支": OPPOSITE[month_branch],
            **_source_fields(
                "liuyao-month-break-opposition-001",
                ["基础关系事实.日月.月建.地支", f"本卦.地支[{position - 1}]"],
            ),
        },
        "日冲": {
            "成立": day_clash,
            "冲支": OPPOSITE[day_branch],
            **_source_fields(
                "liuyao-day-clash-opposition-001",
                ["基础关系事实.日月.日辰.地支", f"本卦.地支[{position - 1}]"],
            ),
        },
        "日破": {
            "成立": not moving and day_clash and strength in {"休", "囚", "死"},
            "说明": "仅对安静且休囚死的日冲爻作基础分类；明动日冲的作用资格待03C。",
            **_source_fields(
                "liuyao-static-day-clash-classification-001",
                [
                    f"基础关系事实.爻[{position - 1}].动静",
                    f"基础关系事实.爻[{position - 1}].日冲",
                    f"基础关系事实.爻[{position - 1}].旺衰",
                ],
            ),
        },
        "暗动候选": {
            "成立": not moving and day_clash and strength in {"旺", "相"},
            "说明": "只登记候选，不在本层判定作用资格。",
            **_source_fields(
                "liuyao-static-day-clash-classification-001",
                [
                    f"基础关系事实.爻[{position - 1}].动静",
                    f"基础关系事实.爻[{position - 1}].日冲",
                    f"基础关系事实.爻[{position - 1}].旺衰",
                ],
            ),
        },
        "旬空": {
            "成立": is_void,
            "旬空支": list(void_branches),
            **_source_fields(
                "liuyao-xunkong-ten-xun-001",
                ["基础关系事实.日月.日辰.干支", f"本卦.地支[{position - 1}]"],
            ),
        },
        "出空": out_of_void,
        "填实": fill,
    }
    return state


def build_basic_relations(
    primary: dict[str, Any],
    changed: dict[str, Any],
    raw_lines: list[int],
    date_text: str,
    instant: datetime,
) -> dict[str, object]:
    """Build traceable basic facts; no use-spirit, effectiveness or outcome judgment."""

    match = re.fullmatch(r"(..)年(..)月(..)日(..)時", date_text)
    if not match:
        raise BasicRelationError(f"invalid pillar text: {date_text}")
    month_pillar, day_pillar = match.group(2), match.group(3)
    month_branch, day_branch = month_pillar[1], day_pillar[1]
    void_branches = xunkong_for_day(day_pillar)
    branches = primary.get("地支")
    elements = primary.get("五行")
    changed_branches = changed.get("地支")
    changed_elements = changed.get("五行")
    chart_rows = (branches, elements, changed_branches, changed_elements)
    if not all(isinstance(values, list) and len(values) == 6 for values in chart_rows):
        raise BasicRelationError(
            "basic relations require six primary and changed branches/elements"
        )
    branches = cast(list[object], branches)
    elements = cast(list[object], elements)
    changed_branches = cast(list[object], changed_branches)
    changed_elements = cast(list[object], changed_elements)
    if len(raw_lines) != 6 or any(value not in {6, 7, 8, 9} for value in raw_lines):
        raise BasicRelationError("basic relations require six line values")

    pillar_date = _calendar_pillar_date(instant)
    lines = [
        _line_state(
            position=index + 1,
            raw_value=raw_lines[index],
            branch=str(branches[index]),
            element=str(elements[index]),
            month_branch=month_branch,
            day_branch=day_branch,
            day_pillar=day_pillar,
            void_branches=void_branches,
            pillar_date=pillar_date,
        )
        for index in range(6)
    ]

    line_relations: list[dict[str, object]] = []
    for source_index in range(6):
        for target_index in range(6):
            if source_index == target_index:
                continue
            relation = element_relation(str(elements[source_index]), str(elements[target_index]))
            if relation not in {"生", "克"}:
                continue
            line_relations.append(
                {
                    "参与爻": [source_index + 1, target_index + 1],
                    "方向": f"{source_index + 1}爻->{target_index + 1}爻",
                    "源动静": lines[source_index]["动静"],
                    "目标动静": lines[target_index]["动静"],
                    "关系": relation,
                    "作用资格": "not_evaluated_until_03C",
                    **_source_fields(
                        "liuyao-moving-static-generation-control-001",
                        [f"本卦.五行[{source_index}]", f"本卦.五行[{target_index}]", "爻值"],
                    ),
                }
            )

    changed_rows: list[dict[str, object]] = []
    for index, raw_value in enumerate(raw_lines):
        if raw_value not in {6, 9}:
            continue
        changed_branch = str(changed_branches[index])
        changed_element = str(changed_elements[index])
        changed_strength = strength_for_month(BRANCH_ELEMENT[month_branch], changed_element)
        changed_rows.append(
            {
                "爻位": index + 1,
                "地支": changed_branch,
                "五行": changed_element,
                "月建作用": _environment_relation(
                    "月建", month_branch, changed_element, index + 1
                ),
                "日辰作用": _environment_relation(
                    "日辰", day_branch, changed_element, index + 1
                ),
                "旺衰": {
                    "值": changed_strength,
                    **_source_fields(
                        "liuyao-month-command-five-state-001",
                        ["基础关系事实.日月.月建.五行", f"之卦.五行[{index}]"],
                    ),
                },
                "月破": {
                    "成立": changed_branch == OPPOSITE[month_branch],
                    **_source_fields(
                        "liuyao-month-break-opposition-001",
                        ["基础关系事实.日月.月建.地支", f"之卦.地支[{index}]"],
                    ),
                },
                "日冲": {
                    "成立": changed_branch == OPPOSITE[day_branch],
                    **_source_fields(
                        "liuyao-day-clash-opposition-001",
                        ["基础关系事实.日月.日辰.地支", f"之卦.地支[{index}]"],
                    ),
                },
                "旬空": {
                    "成立": changed_branch in void_branches,
                    **_source_fields(
                        "liuyao-xunkong-ten-xun-001",
                        ["基础关系事实.日月.日辰.干支", f"之卦.地支[{index}]"],
                    ),
                },
                "作用资格": "not_evaluated_until_03C",
                **_source_fields(
                    "liuyao-transformed-line-environment-001",
                    [f"之卦.地支[{index}]", f"之卦.五行[{index}]", f"爻值[{index}]"],
                ),
            }
        )

    xun_start_branch = ZHI[(ZHI.index(day_branch) - GAN.index(day_pillar[0])) % 12]
    month_fact: dict[str, object] = {
        "干支": month_pillar,
        "地支": month_branch,
        "五行": BRANCH_ELEMENT[month_branch],
        **_source_fields("liuyao-month-command-001", ["日期"]),
    }
    day_fact: dict[str, object] = {
        "干支": day_pillar,
        "地支": day_branch,
        "五行": BRANCH_ELEMENT[day_branch],
        "旬首": f"甲{xun_start_branch}",
        "旬空": list(void_branches),
        **_source_fields("liuyao-day-command-ten-xun-001", ["日期"]),
    }
    return {
        "schema_version": BASIC_RELATIONS_SCHEMA,
        "rule_version": BASIC_RELATIONS_RULESET,
        "日月": {
            "timezone": host_time.snapshot()["resolved"]["place"]["timezone"] if host_time.snapshot() else "UTC+8",
            **({"下一交节UTC微秒": host_time.facts()["absolute"]["jie"]["next_utc_us"]} if host_time.snapshot() else {}),
            "day_boundary": "23:00_start_of_next_sexagenary_day",
            "supported_years": [1900, 2100],
            "干支日期": pillar_date.isoformat(),
            "月建": month_fact,
            "日辰": day_fact,
        },
        "爻": lines,
        "变爻": changed_rows,
        "动静生克": line_relations,
        "消费边界": {
            "已证明": "日月、五行方向、旺衰五态、空破与候选日的确定性事实",
            "未证明": "作用资格、作用顺序、用神、应期、吉凶或现实结果",
            "source_freeze": current_source_state(),
        },
    }
