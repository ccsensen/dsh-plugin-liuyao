"""Traceable advanced Liuyao relations without divinatory conclusions.

Y-AGENT-03C deliberately separates three questions for every emitted fact:
whether a structural condition matches, whether that relation may act, and in
what order it acts.  Only the first question is mechanically decidable here.
"""

from __future__ import annotations

from typing import Any, cast

from .liuyao_basic_relations import BRANCH_ELEMENT, OPPOSITE, element_relation
from .liuyao_source_policy import current_source_state

ZHI = "子丑寅卯辰巳午未申酉戌亥"
SIX_HARMONIES = {frozenset(pair) for pair in ("子丑", "寅亥", "卯戌", "辰酉", "巳申", "午未")}
SIX_HARMS = {frozenset(pair) for pair in ("子未", "丑午", "寅巳", "卯辰", "申亥", "酉戌")}
DIRECTED_PUNISHMENTS = {
    ("寅", "巳"),
    ("巳", "申"),
    ("申", "寅"),
    ("丑", "戌"),
    ("戌", "未"),
    ("未", "丑"),
    ("子", "卯"),
    ("卯", "子"),
}
SELF_PUNISHMENTS = set("辰午酉亥")
THREE_HARMONIES = (
    ("申", "子", "辰", "水"),
    ("巳", "酉", "丑", "金"),
    ("寅", "午", "戌", "火"),
    ("亥", "卯", "未", "木"),
)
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
TOMB = {"金": "丑", "木": "未", "水": "辰", "土": "辰", "火": "戌"}
ABSOLUTE = {"金": "寅", "木": "申", "水": "巳", "土": "巳", "火": "亥"}

ADVANCED_RELATIONS_SCHEMA = "liuyao_advanced_relations_v1"
ADVANCED_RELATIONS_RULESET = "liuyao_advanced_relation_graph_v1"
SOURCE_STATE = "provisional_mechanical_pending_owner_freeze"


class AdvancedRelationError(ValueError):
    """Raised when the audited relation graph cannot be built."""


def _condition(**details: object) -> dict[str, object]:
    return {"状态": "matched", **details}


def _qualification(*reasons: str) -> dict[str, object]:
    return {
        "状态": "unresolved",
        "原因": list(reasons) or ["use_spirit_and_role_not_selected"],
    }


def _ordering(*reasons: str) -> dict[str, object]:
    return {
        "状态": "unresolved",
        "原因": list(reasons) or ["composite_effect_precedence_not_frozen"],
    }


def _fact(
    fact_id: str,
    category: str,
    relation: str,
    participants: list[str],
    triggers: list[str],
    source_rule: str,
    *,
    condition_details: dict[str, object] | None = None,
    qualification_reasons: tuple[str, ...] = (),
    order_reasons: tuple[str, ...] = (),
    certification: str = SOURCE_STATE,
) -> dict[str, object]:
    return {
        "fact_id": fact_id,
        "类别": category,
        "关系": relation,
        "参与方": participants,
        "条件": _condition(**(condition_details or {})),
        "资格": _qualification(*qualification_reasons),
        "顺序": _ordering(*order_reasons),
        "触发字段": triggers,
        "来源规则": source_rule,
        "冲突状态": "unresolved_by_source_freeze",
        "认证状态": certification,
    }


def branch_relations(source: str, target: str) -> list[tuple[str, str]]:
    """Return literal branch relations with explicit direction semantics."""

    if source not in ZHI or target not in ZHI:
        raise AdvancedRelationError("branch relation requires two earthly branches")
    pair = frozenset((source, target))
    result: list[tuple[str, str]] = []
    if pair in SIX_HARMONIES:
        result.append(("合", "bidirectional"))
    if OPPOSITE[source] == target:
        result.append(("冲", "bidirectional"))
    if pair in SIX_HARMS:
        result.append(("害", "bidirectional"))
    if (source, target) in DIRECTED_PUNISHMENTS or (
        source == target and source in SELF_PUNISHMENTS
    ):
        result.append(("刑", "directed" if source != target else "self"))
    return result


def _moving_change_facts(
    branches: list[str], changed_branches: list[str], elements: list[str], raw_lines: list[int]
) -> list[dict[str, object]]:
    facts: list[dict[str, object]] = []
    for index, raw in enumerate(raw_lines):
        if raw not in {6, 9}:
            continue
        position = index + 1
        original, changed = branches[index], changed_branches[index]
        relations: list[tuple[str, str]] = []
        if ADVANCE.get(original) == changed:
            relations.append(("化进神", "liuyao-advance-retreat-001"))
        if RETREAT.get(original) == changed:
            relations.append(("化退神", "liuyao-advance-retreat-001"))
        if original == changed:
            relations.append(("化伏吟", "liuyao-repetition-opposition-001"))
        if OPPOSITE[original] == changed:
            relations.extend(
                [
                    ("化反吟", "liuyao-repetition-opposition-001"),
                    ("回头冲", "liuyao-moving-change-branch-001"),
                ]
            )
        if frozenset((original, changed)) in SIX_HARMONIES:
            relations.append(("回头合", "liuyao-moving-change-branch-001"))
        backward = element_relation(BRANCH_ELEMENT[changed], elements[index])
        if backward in {"生", "克"}:
            relations.append((f"回头{backward}", "liuyao-moving-change-element-001"))
        if changed == TOMB[elements[index]]:
            relations.append(("化墓", "liuyao-life-phase-tomb-absolute-001"))
        if changed == ABSOLUTE[elements[index]]:
            relations.append(("化绝", "liuyao-life-phase-tomb-absolute-001"))
        for serial, (relation, rule) in enumerate(relations, start=1):
            facts.append(
                _fact(
                    f"change-{position}-{serial}-{relation}",
                    "动变",
                    relation,
                    [f"本卦{position}爻", f"之卦{position}爻"],
                    [f"爻值[{index}]", f"本卦.地支[{index}]", f"之卦.地支[{index}]"],
                    rule,
                    condition_details={"原支": original, "变支": changed},
                )
            )
    return facts


def _flying_hidden_facts(primary: dict[str, Any]) -> list[dict[str, object]]:
    hidden = primary.get("伏神列表")
    if not isinstance(hidden, list):
        raise AdvancedRelationError("primary chart requires a hidden-spirit candidate list")
    facts: list[dict[str, object]] = []
    for serial, candidate in enumerate(hidden, start=1):
        if not isinstance(candidate, dict) or not isinstance(candidate.get("飞神"), dict):
            raise AdvancedRelationError("invalid flying/hidden candidate")
        flying = cast(dict[str, Any], candidate["飞神"])
        position = int(candidate["爻位"])
        hidden_branch = str(candidate["地支"])
        flying_branch = str(flying["地支"])
        facts.append(
            _fact(
                f"flying-hidden-{serial}",
                "飞伏",
                "飞伏定位",
                [f"飞神{position}爻", f"伏神候选{serial}"],
                [f"本卦.伏神列表[{serial - 1}]"],
                "liuyao-flying-hidden-placement-001",
                condition_details={
                    "爻位": position,
                    "飞神地支": flying_branch,
                    "伏神地支": hidden_branch,
                    "飞对伏五行": element_relation(str(flying["五行"]), str(candidate["五行"])),
                    "支关系": [item[0] for item in branch_relations(flying_branch, hidden_branch)],
                },
                qualification_reasons=(
                    "hidden_spirit_selection_belongs_to_Y-AGENT-04B",
                    "flying_hidden_effectiveness_belongs_to_Y-AGENT-04C",
                ),
            )
        )
    return facts


def _branch_relation_facts(
    branches: list[str], month_branch: str, day_branch: str
) -> list[dict[str, object]]:
    facts: list[dict[str, object]] = []
    environments = (("月建", month_branch), ("日辰", day_branch))
    for label, source_branch in environments:
        for index, target_branch in enumerate(branches):
            for relation, direction in branch_relations(source_branch, target_branch):
                facts.append(
                    _fact(
                        f"environment-{label}-{index + 1}-{relation}",
                        "合冲刑害",
                        relation,
                        [label, f"{index + 1}爻"],
                        [f"基础关系事实.日月.{label}.地支", f"本卦.地支[{index}]"],
                        "liuyao-branch-relations-001",
                        condition_details={
                            "源支": source_branch,
                            "目标支": target_branch,
                            "方向语义": direction,
                        },
                    )
                )
    for first in range(6):
        for second in range(first + 1, 6):
            for relation, direction in branch_relations(branches[first], branches[second]):
                facts.append(
                    _fact(
                        f"line-pair-{first + 1}-{second + 1}-{relation}",
                        "合冲刑害",
                        relation,
                        [f"{first + 1}爻", f"{second + 1}爻"],
                        [f"本卦.地支[{first}]", f"本卦.地支[{second}]"],
                        "liuyao-branch-relations-001",
                        condition_details={
                            "源支": branches[first],
                            "目标支": branches[second],
                            "方向语义": direction,
                        },
                    )
                )
            # Punishment is directional, so the reverse direction is separately observable.
            for relation, direction in branch_relations(branches[second], branches[first]):
                if relation != "刑" or direction == "self":
                    continue
                facts.append(
                    _fact(
                        f"line-pair-{second + 1}-{first + 1}-刑",
                        "合冲刑害",
                        "刑",
                        [f"{second + 1}爻", f"{first + 1}爻"],
                        [f"本卦.地支[{second}]", f"本卦.地支[{first}]"],
                        "liuyao-branch-relations-001",
                        condition_details={
                            "源支": branches[second],
                            "目标支": branches[first],
                            "方向语义": direction,
                        },
                    )
                )
    return facts


def _binding_opening_facts(
    branches: list[str], month_branch: str, day_branch: str
) -> list[dict[str, object]]:
    facts: list[dict[str, object]] = []
    sources = [("月建", month_branch), ("日辰", day_branch)] + [
        (f"{index + 1}爻", branch) for index, branch in enumerate(branches)
    ]
    for target_index, target_branch in enumerate(branches):
        target = f"{target_index + 1}爻"
        harmonizers: list[str] = []
        clashers: list[str] = []
        for label, branch in sources:
            if label == target:
                continue
            relations = {item[0] for item in branch_relations(branch, target_branch)}
            if "合" in relations:
                harmonizers.append(label)
            if "冲" in relations:
                clashers.append(label)
        if not harmonizers:
            continue
        facts.append(
            _fact(
                f"binding-opening-{target_index + 1}",
                "合住冲开",
                "合住与冲开候选",
                [target, *harmonizers, *clashers],
                [f"本卦.地支[{target_index}]", "基础关系事实.日月", "本卦.地支"],
                "liuyao-binding-opening-candidate-001",
                condition_details={
                    "目标支": target_branch,
                    "合源": harmonizers,
                    "冲开源": clashers,
                },
                qualification_reasons=(
                    "binding_effect_requires_role_strength_and_activity",
                    "opening_effect_requires_frozen_precedence",
                ),
                order_reasons=("binding_opening_precedence_not_frozen",),
            )
        )
    return facts


def _three_harmony_facts(
    branches: list[str], changed_branches: list[str], raw_lines: list[int]
) -> list[dict[str, object]]:
    facts: list[dict[str, object]] = []
    moving = {index for index, raw in enumerate(raw_lines) if raw in {6, 9}}
    for first, second, third, element in THREE_HARMONIES:
        trio = {first, second, third}
        label = f"{first}{second}{third}{element}局"
        for view, values in (("本卦", branches), ("动变后", changed_branches)):
            if trio <= set(values):
                facts.append(
                    _fact(
                        f"three-harmony-{label}-{view}-set",
                        "三合",
                        "三支结构齐全",
                        [view, label],
                        [f"{view}.地支"],
                        "liuyao-three-harmony-structure-001",
                        condition_details={"局": label, "视图": view},
                        qualification_reasons=(
                            "complete_branch_set_is_not_automatically_an_effective_formation",
                        ),
                    )
                )
        methods: list[str] = []
        present = {index for index, branch in enumerate(branches) if branch in trio}
        if len(present) == 2 and any(
            index in moving
            and changed_branches[index] in trio
            and changed_branches[index] != branches[index]
            for index in present
        ):
            methods.append("一爻明动化出缺支")
        explicit_moving = [index for index in present if index in moving]
        explicit_static = [index for index in present if index not in moving]
        if len(present) >= 3 and len(explicit_moving) >= 2 and explicit_static:
            methods.append("两爻明动一爻静")
        if (
            {0, 2} <= moving
            and 1 not in moving
            and {changed_branches[0], changed_branches[2], branches[1]} == trio
        ):
            methods.append("内卦初三明动与二爻")
        if (
            {3, 5} <= moving
            and 4 not in moving
            and {changed_branches[3], changed_branches[5], branches[4]} == trio
        ):
            methods.append("外卦四六明动与五爻")
        for serial, method in enumerate(methods, start=1):
            facts.append(
                _fact(
                    f"three-harmony-{label}-method-{serial}",
                    "三合",
                    "成局方式候选",
                    [label],
                    ["爻值", "本卦.地支", "之卦.地支"],
                    "liuyao-three-harmony-four-methods-001",
                    condition_details={"局": label, "方式": method, "只计明动": True},
                    qualification_reasons=("void_break_tomb_and_role_conditions_not_resolved",),
                    order_reasons=("three_harmony_effect_order_not_frozen",),
                )
            )
    return facts


def _repetition_opposition_facts(
    branches: list[str], changed_branches: list[str], raw_lines: list[int]
) -> list[dict[str, object]]:
    facts: list[dict[str, object]] = []
    for index, raw in enumerate(raw_lines):
        if raw not in {6, 9}:
            continue
        relation = (
            "伏吟"
            if branches[index] == changed_branches[index]
            else ("反吟" if OPPOSITE[branches[index]] == changed_branches[index] else None)
        )
        if relation:
            facts.append(
                _fact(
                    f"repetition-opposition-line-{index + 1}-{relation}",
                    "反吟伏吟",
                    relation,
                    [f"本卦{index + 1}爻", f"之卦{index + 1}爻"],
                    [f"爻值[{index}]", f"本卦.地支[{index}]", f"之卦.地支[{index}]"],
                    "liuyao-repetition-opposition-001",
                    condition_details={
                        "层级": "line",
                        "原支": branches[index],
                        "变支": changed_branches[index],
                    },
                    certification="pending_source_check_and_owner_freeze",
                )
            )
    for label, indices in (("内卦", range(0, 3)), ("外卦", range(3, 6)), ("全卦", range(0, 6))):
        index_list = list(indices)
        if not any(raw_lines[index] in {6, 9} for index in index_list):
            continue
        for relation in ("伏吟", "反吟"):
            matches = all(
                branches[index] == changed_branches[index]
                if relation == "伏吟"
                else OPPOSITE[branches[index]] == changed_branches[index]
                for index in index_list
            )
            if matches:
                facts.append(
                    _fact(
                        f"repetition-opposition-{label}-{relation}",
                        "反吟伏吟",
                        relation,
                        [label],
                        ["...本卦.地支", "...之卦.地支", "爻值"],
                        "liuyao-repetition-opposition-001",
                        condition_details={
                            "层级": label,
                            "爻位": [index + 1 for index in index_list],
                        },
                        certification="pending_source_check_and_owner_freeze",
                    )
                )
    return facts


def _tomb_absolute_facts(
    branches: list[str],
    changed_branches: list[str],
    elements: list[str],
    raw_lines: list[int],
    day_branch: str,
) -> list[dict[str, object]]:
    facts: list[dict[str, object]] = []
    moving_indices = [index for index, raw in enumerate(raw_lines) if raw in {6, 9}]
    for target_index, element in enumerate(elements):
        target = f"{target_index + 1}爻"
        conditions: list[tuple[str, list[str], dict[str, object]]] = []
        if day_branch == TOMB[element]:
            conditions.append(("入日墓", ["基础关系事实.日月.日辰.地支"], {"墓支": day_branch}))
        if day_branch == ABSOLUTE[element]:
            conditions.append(("日绝", ["基础关系事实.日月.日辰.地支"], {"绝支": day_branch}))
        for moving_index in moving_indices:
            if branches[moving_index] == TOMB[element]:
                conditions.append(
                    (
                        "入动墓",
                        [f"爻值[{moving_index}]", f"本卦.地支[{moving_index}]"],
                        {"动墓爻": moving_index + 1, "墓支": branches[moving_index]},
                    )
                )
        if target_index in moving_indices and changed_branches[target_index] == TOMB[element]:
            conditions.append(
                ("化墓", [f"之卦.地支[{target_index}]"], {"墓支": changed_branches[target_index]})
            )
        if target_index in moving_indices and changed_branches[target_index] == ABSOLUTE[element]:
            conditions.append(
                ("化绝", [f"之卦.地支[{target_index}]"], {"绝支": changed_branches[target_index]})
            )
        for serial, (relation, triggers, details) in enumerate(conditions, start=1):
            facts.append(
                _fact(
                    f"tomb-absolute-{target_index + 1}-{serial}-{relation}",
                    "墓绝",
                    relation,
                    [target],
                    [f"本卦.五行[{target_index}]", *triggers],
                    "liuyao-life-phase-tomb-absolute-001",
                    condition_details={"目标五行": element, **details},
                    qualification_reasons=(
                        "strength_support_generation_and_punishment_exceptions_must_be_checked",
                    ),
                    order_reasons=("life_phase_exception_precedence_not_frozen",),
                )
            )
    return facts


def build_advanced_relations(
    primary: dict[str, Any],
    changed: dict[str, Any],
    raw_lines: list[int],
    basic_facts: dict[str, Any],
) -> dict[str, object]:
    """Build the 03C relation graph while preserving every unresolved decision."""

    branches_raw = primary.get("地支")
    changed_raw = changed.get("地支")
    elements_raw = primary.get("五行")
    if not all(
        isinstance(values, list) and len(values) == 6
        for values in (branches_raw, changed_raw, elements_raw)
    ):
        raise AdvancedRelationError(
            "advanced relations require six primary/changed branches and elements"
        )
    if len(raw_lines) != 6 or any(value not in {6, 7, 8, 9} for value in raw_lines):
        raise AdvancedRelationError("advanced relations require six line values")
    branches = [str(value) for value in cast(list[object], branches_raw)]
    changed_branches = [str(value) for value in cast(list[object], changed_raw)]
    elements = [str(value) for value in cast(list[object], elements_raw)]
    day_month = basic_facts.get("日月")
    if not isinstance(day_month, dict):
        raise AdvancedRelationError("advanced relations require basic month/day facts")
    month = day_month.get("月建")
    day = day_month.get("日辰")
    if not isinstance(month, dict) or not isinstance(day, dict):
        raise AdvancedRelationError("advanced relations require month command and day command")
    month_branch, day_branch = str(month.get("地支")), str(day.get("地支"))

    graph = {
        "动变": _moving_change_facts(branches, changed_branches, elements, raw_lines),
        "飞伏": _flying_hidden_facts(primary),
        "合冲刑害": _branch_relation_facts(branches, month_branch, day_branch),
        "合住冲开": _binding_opening_facts(branches, month_branch, day_branch),
        "三合": _three_harmony_facts(branches, changed_branches, raw_lines),
        "反吟伏吟": _repetition_opposition_facts(branches, changed_branches, raw_lines),
        "墓绝": _tomb_absolute_facts(branches, changed_branches, elements, raw_lines, day_branch),
    }
    return {
        "schema_version": ADVANCED_RELATIONS_SCHEMA,
        "rule_version": ADVANCED_RELATIONS_RULESET,
        "关系图": graph,
        "全局作用顺序": {
            "状态": "unresolved",
            "原因": [
                "use_spirit_and_role_not_selected",
                "source_policy_pending_owner_freeze",
                "composite_effect_precedence_not_frozen",
            ],
            "裁决方法": "preserve_conflicts_without_score_or_majority_vote",
        },
        "消费边界": {
            "已证明": "进退、飞伏定位、支关系、三合方式、反伏吟机械模式及墓绝条件命中",
            "未证明": "作用资格、作用顺序、用神、吉凶、应期或现实结果",
            "source_freeze": current_source_state(),
        },
    }
