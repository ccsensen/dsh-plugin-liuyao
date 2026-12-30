"""Y-AGENT-04B expansion from the 04A role protocol to chart candidates."""

from __future__ import annotations

from typing import Any

from .liuyao_judgment import YONGSHEN_SELECTION_RULESET, _select_yongshen_lines
from .liuyao_source_policy import current_source_state
from .traditional_readings import liuyao_branches
from .liuyao_use_protocol import USE_PROTOCOL_RULESET

USE_CANDIDATES_SCHEMA = "liuyao_use_candidates_v1"
USE_CANDIDATES_RULESET = "liuyao_use_candidate_decision_v1"


class UseCandidatesError(ValueError):
    """Raised when a role protocol or chart cannot be expanded safely."""


def _roles(section: object, field: str) -> list[str]:
    if not isinstance(section, dict):
        return []
    value = section.get(field)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        return []
    return list(value)


def expand_use_candidates(chart: dict[str, Any], protocol: dict[str, Any]) -> dict[str, Any]:
    """Expand ready 04A roles with the single existing v4 selection engine."""

    if protocol.get("rule_version") != USE_PROTOCOL_RULESET:
        raise UseCandidatesError("unknown or missing 04A role protocol")
    readiness = protocol.get("readiness")
    if readiness != "ready_for_04b_candidate_expansion":
        return {
            "schema_version": USE_CANDIDATES_SCHEMA,
            "rule_version": USE_CANDIDATES_RULESET,
            "selection_ruleset": YONGSHEN_SELECTION_RULESET,
            "status": readiness,
            "missing_fields": list(protocol.get("missing_fields") or []),
            "conflicts": list(protocol.get("conflicts") or []),
            "subject": [],
            "event": [],
            "final_decision": "not_evaluated",
        }

    subject_roles = _roles(protocol.get("subject"), "anchor_candidates")
    event_roles = _roles(protocol.get("scene"), "focus_candidates")
    if not subject_roles or not event_roles:
        raise UseCandidatesError("ready protocol does not contain subject and event roles")
    subject: list[dict[str, Any]] = [
        {"role": role, "selection": _select_yongshen_lines(chart, role)}
        for role in subject_roles
    ]
    event: list[dict[str, Any]] = [
        {"role": role, "selection": _select_yongshen_lines(chart, role)}
        for role in event_roles
    ]
    event_selected = all(
        item["selection"]["最终裁决"]["状态"] == "selected" for item in event
    )
    subject_selected = all(
        item["selection"]["最终裁决"]["状态"] == "selected" for item in subject
    )
    recast_targets = [
        item["role"]
        for item in event
        if item["selection"]["另占条件"]["状态"] == "recommended"
    ]
    return {
        "schema_version": USE_CANDIDATES_SCHEMA,
        "rule_version": USE_CANDIDATES_RULESET,
        "selection_ruleset": YONGSHEN_SELECTION_RULESET,
        "source_state": current_source_state(),
        "status": "selected" if subject_selected and event_selected else "unresolved",
        "subject": subject,
        "event": event,
        "traditional_readings": liuyao_branches(chart, subject + event),
        "final_decision": {
            "subject_roles_selected": subject_selected,
            "event_roles_selected": event_selected,
            "can_enter_04c": subject_selected and event_selected,
            "subject_anchor_is_not_event_focus": True,
        },
        "recast": {
            "status": "recommended" if recast_targets else "not_required_by_04b",
            "event_roles": recast_targets,
            "automatic_recast_allowed": False,
            "requires_explicit_recast": bool(recast_targets),
        },
        "replay": {
            "role_protocol_version": USE_PROTOCOL_RULESET,
            "candidate_ruleset": YONGSHEN_SELECTION_RULESET,
            "deterministic": True,
        },
    }
