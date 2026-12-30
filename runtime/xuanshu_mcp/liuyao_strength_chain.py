"""Y-AGENT-04C strength and directed action-chain orchestration."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .liuyao_advanced_relations import ADVANCED_RELATIONS_SCHEMA
from .liuyao_analysis import LIFE_PHASES
from .liuyao_basic_relations import BASIC_RELATIONS_SCHEMA
from .liuyao_judgment import (
    EFFECTIVENESS_RULESET,
    ROLE_INTERACTION_RULESET,
    _effectiveness_facts,
    _fact_lines_by_position,
    _select_yongshen_lines,
)
from .liuyao_source_policy import current_source_state
from .liuyao_use_candidates import (
    USE_CANDIDATES_RULESET,
    USE_CANDIDATES_SCHEMA,
)

STRENGTH_CHAIN_SCHEMA = "liuyao_strength_chain_v1"
STRENGTH_CHAIN_RULESET = "liuyao_role_strength_action_chain_v1"
SOURCE_STATE = current_source_state()


class StrengthChainError(ValueError):
    """Raised when 04C cannot safely consume the chart or 04B decision."""


def _require_dict(value: object, message: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise StrengthChainError(message)
    return value


def _normalized_lines(chart: dict[str, Any]) -> list[dict[str, Any]]:
    _require_dict(chart.get("本卦"), "04C requires a primary hexagram")
    changed = _require_dict(chart.get("之卦"), "04C requires a changed hexagram")
    basic = _require_dict(chart.get("基础关系事实"), "04C requires audited 03B facts")
    advanced = _require_dict(chart.get("高级关系事实"), "04C requires audited 03C facts")
    if basic.get("schema_version") != BASIC_RELATIONS_SCHEMA:
        raise StrengthChainError("unknown 03B basic-relations schema")
    if advanced.get("schema_version") != ADVANCED_RELATIONS_SCHEMA:
        raise StrengthChainError("unknown 03C advanced-relations schema")
    by_position = _fact_lines_by_position(chart)
    if set(by_position) != set(range(1, 7)):
        raise StrengthChainError("04C requires six normalized audited line facts")
    changed_branches = changed.get("地支")
    if not isinstance(changed_branches, list) or len(changed_branches) != 6:
        raise StrengthChainError("04C requires six changed branches")
    environment = _require_dict(basic.get("日月"), "04C requires month/day facts")
    day = _require_dict(environment.get("日辰"), "04C requires day-command facts")
    day_branch = str(day.get("地支") or "")

    changes_by_position: dict[int, list[str]] = {position: [] for position in range(1, 7)}
    graph = _require_dict(advanced.get("关系图"), "04C requires the 03C relation graph")
    moving_changes = graph.get("动变")
    if not isinstance(moving_changes, list):
        raise StrengthChainError("04C requires moving-change facts")
    for fact in moving_changes:
        if not isinstance(fact, dict):
            continue
        participants = fact.get("参与方")
        if not isinstance(participants, list):
            continue
        for position in range(1, 7):
            if f"本卦{position}爻" in participants:
                changes_by_position[position].append(str(fact.get("关系")))

    result: list[dict[str, Any]] = []
    for position in range(1, 7):
        line = deepcopy(by_position[position])
        element = str(line.get("五行") or "")
        phase = LIFE_PHASES.get(element, {}).get(day_branch)
        line["日生旺墓绝"] = phase if phase in {"长生", "帝旺", "墓", "绝"} else None
        line["变化事实"] = sorted(set(changes_by_position[position]))
        result.append(line)
    return result


def _environment(chart: dict[str, Any]) -> tuple[str, str, list[str]]:
    basic = _require_dict(chart.get("基础关系事实"), "04C requires audited 03B facts")
    environment = _require_dict(basic.get("日月"), "04C requires month/day facts")
    month = _require_dict(environment.get("月建"), "04C requires month-command facts")
    day = _require_dict(environment.get("日辰"), "04C requires day-command facts")
    void = day.get("旬空")
    if not isinstance(void, list) or not all(isinstance(item, str) for item in void):
        raise StrengthChainError("04C requires an audited void-branch pair")
    return str(month.get("地支") or ""), str(day.get("地支") or ""), list(void)


def _section_analysis(
    chart: dict[str, Any],
    entries: object,
    lines: list[dict[str, Any]],
    month: str,
    day: str,
    void: list[str],
) -> list[dict[str, Any]]:
    if not isinstance(entries, list):
        raise StrengthChainError("04B subject/event section must be a list")
    changed = _require_dict(chart.get("之卦"), "04C requires a changed hexagram")
    changed_branches = changed.get("地支")
    if not isinstance(changed_branches, list):
        raise StrengthChainError("04C requires changed branches")
    advanced = _require_dict(chart.get("高级关系事实"), "04C requires audited 03C facts")
    analyzed: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("role"), str):
            raise StrengthChainError("invalid 04B role entry")
        role = str(entry["role"])
        selection = _require_dict(entry.get("selection"), "04B role entry lacks selection")
        if selection != _select_yongshen_lines(chart, role):
            raise StrengthChainError(f"04B selection does not replay for role {role}")
        facts = _effectiveness_facts(
            selection,
            lines,
            [str(item) for item in changed_branches],
            month,
            day,
            void,
            advanced,
        )
        analyzed.append({"role": role, "selection": selection, "analysis": facts})
    return analyzed


def _unresolved_paths(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unresolved: list[dict[str, Any]] = []
    for section in sections:
        role = section["role"]
        analysis = section["analysis"]
        for target in analysis.get("目标") or []:
            decision = target.get("生克裁决") or {}
            for path in decision.get("作用路径") or []:
                if path.get("状态") in {"unresolved", "blocked"}:
                    unresolved.append(
                        {
                            "role": role,
                            "目标六亲": target.get("目标六亲"),
                            "源": path.get("源"),
                            "目标": path.get("目标"),
                            "状态": path.get("状态"),
                            "中断点": list(path.get("中断点") or []),
                        }
                    )
    return unresolved


def evaluate_strength_chain(
    chart: dict[str, Any], candidate_decision: dict[str, Any]
) -> dict[str, Any]:
    """Evaluate selected 04B roles against audited 03B/03C facts."""

    if candidate_decision.get("schema_version") != USE_CANDIDATES_SCHEMA:
        raise StrengthChainError("unknown or missing 04B result schema")
    if candidate_decision.get("rule_version") != USE_CANDIDATES_RULESET:
        raise StrengthChainError("unknown or missing 04B decision ruleset")
    final_04b = candidate_decision.get("final_decision")
    if not isinstance(final_04b, dict):
        raise StrengthChainError("04B decision lacks a final decision")
    if not final_04b.get("can_enter_04c"):
        return {
            "schema_version": STRENGTH_CHAIN_SCHEMA,
            "rule_version": STRENGTH_CHAIN_RULESET,
            "effectiveness_ruleset": EFFECTIVENESS_RULESET,
            "interaction_ruleset": ROLE_INTERACTION_RULESET,
            "source_state": SOURCE_STATE,
            "status": "not_evaluated",
            "subject": [],
            "event": [],
            "unresolved_paths": [],
            "final_decision": {
                "can_enter_04d": False,
                "reason": "04B subject/event candidates are not all selected",
            },
        }

    lines = _normalized_lines(chart)
    month, day, void = _environment(chart)
    subject = _section_analysis(
        chart, candidate_decision.get("subject"), lines, month, day, void
    )
    event = _section_analysis(chart, candidate_decision.get("event"), lines, month, day, void)
    all_sections = [*subject, *event]
    unresolved = _unresolved_paths(all_sections)
    analysis_states = [
        section["analysis"]["状态"]
        for section in all_sections
        if isinstance(section.get("analysis"), dict)
    ]
    analyzed = bool(all_sections) and all(
        state
        in {
            "selected_targets_analyzed",
            "calendar_substitute_analyzed",
            "partial_targets_analyzed",
        }
        for state in analysis_states
    )
    return {
        "schema_version": STRENGTH_CHAIN_SCHEMA,
        "rule_version": STRENGTH_CHAIN_RULESET,
        "candidate_ruleset": USE_CANDIDATES_RULESET,
        "effectiveness_ruleset": EFFECTIVENESS_RULESET,
        "interaction_ruleset": ROLE_INTERACTION_RULESET,
        "source_state": SOURCE_STATE,
        "status": (
            "analyzed_with_bounded_unresolved"
            if analyzed and unresolved
            else "analyzed"
            if analyzed
            else "unresolved"
        ),
        "subject": subject,
        "event": event,
        "unresolved_paths": unresolved,
        "final_decision": {
            "can_enter_04d": analyzed,
            "has_bounded_unresolved": bool(unresolved),
            "no_weight_or_majority_vote": True,
        },
        "replay": {
            "deterministic": True,
            "basic_relations_schema": BASIC_RELATIONS_SCHEMA,
            "advanced_relations_schema": ADVANCED_RELATIONS_SCHEMA,
            "candidate_ruleset": USE_CANDIDATES_RULESET,
        },
    }
