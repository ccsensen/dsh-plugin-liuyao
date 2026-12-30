"""Deterministic Y-AGENT-05F travel scene package."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime
from typing import Any, Literal

from pydantic import model_validator

from .liuyao_knowledge import search_liuyao_knowledge
from .liuyao_question_models import FrozenInput, Inquiry, RequestKey, Text, Timestamp
from .liuyao_source_policy import current_source_state
from .liuyao_strength_chain import (
    STRENGTH_CHAIN_RULESET,
    STRENGTH_CHAIN_SCHEMA,
    evaluate_strength_chain,
)
from .liuyao_timing_candidates import (
    TIMING_CANDIDATES_RULESET,
    TIMING_CANDIDATES_SCHEMA,
    generate_timing_candidates,
)
from .liuyao_use_candidates import expand_use_candidates
from .liuyao_use_protocol import UseProtocolContext, resolve_use_protocol

TRAVEL_SCHEMA = "liuyao_travel_analysis_v1"
TRAVEL_REPORT_SCHEMA = "liuyao_travel_report_v1"
TRAVEL_OUTCOME_SCHEMA = "liuyao_travel_outcome_v1"
TRAVEL_RULESET = "liuyao_travel_scene_v1"

FOCUS_DIMENSION_ROLE = {
    "traveler": "世",
    "transport_or_document": "父",
    "destination_or_counterparty": "应",
}


class TravelError(ValueError):
    """Raised when the 05F package cannot consume an input safely."""


class TravelTerms(FrozenInput):
    origin: Text
    destination: Text
    planned_departure_start: Timestamp
    planned_departure_end: Timestamp
    planned_arrival_deadline: Timestamp
    focus_dimension: Literal[
        "traveler", "transport_or_document", "destination_or_counterparty"
    ]
    material_change_dimensions: tuple[
        Literal[
            "departure_window",
            "arrival_deadline",
            "origin",
            "destination",
            "transport_mode",
            "traveler_set",
            "cancelled",
        ],
        ...,
    ]

    @model_validator(mode="after")
    def validate_window_and_dimensions(self) -> TravelTerms:
        if self.origin == self.destination:
            raise ValueError("出发地与目的地必须不同")
        if self.planned_departure_end < self.planned_departure_start:
            raise ValueError("计划出发窗口结束不得早于开始")
        if self.planned_arrival_deadline < self.planned_departure_end:
            raise ValueError("计划到达截止不得早于出发窗口结束")
        if not self.material_change_dimensions:
            raise ValueError("必须冻结至少一个实质变更维度")
        if len(self.material_change_dimensions) != len(
            set(self.material_change_dimensions)
        ):
            raise ValueError("实质变更维度不得重复")
        return self


class CreateTravelReport(FrozenInput):
    request_id: RequestKey
    cast_id: RequestKey
    terms: TravelTerms
    use_context: UseProtocolContext


class RecordTravelOutcome(FrozenInput):
    request_id: RequestKey
    report_id: RequestKey
    travel_status: Literal[
        "completed",
        "underway",
        "cancelled",
        "materially_changed",
        "not_departed",
        "unable_to_determine",
    ]
    observed_at: Timestamp
    departed_at: Timestamp | None = None
    arrived_at: Timestamp | None = None
    cancelled_at: Timestamp | None = None
    changed_at: Timestamp | None = None
    changed_dimensions: tuple[Text, ...] = ()
    revised_plan: Text | None = None
    evidence_source: Literal[
        "user_report",
        "ticket_or_booking",
        "carrier_record",
        "official_notice",
        "location_record",
        "witness",
        "other",
    ]
    evidence: tuple[Text, ...]
    parent_outcome_id: RequestKey | None = None
    correction_reason: Text | None = None

    @model_validator(mode="after")
    def validate_status_and_correction(self) -> RecordTravelOutcome:
        if self.travel_status == "completed":
            if self.departed_at is None or self.arrived_at is None:
                raise ValueError("完成行程必须记录实际出发和到达时间")
            if self.arrived_at < self.departed_at:
                raise ValueError("到达时间不得早于出发时间")
            if self.cancelled_at or self.changed_at or self.changed_dimensions or self.revised_plan:
                raise ValueError("完成状态不得混入取消或变更字段")
        elif self.travel_status == "underway":
            if self.departed_at is None or self.arrived_at is not None:
                raise ValueError("进行中必须有出发时间且尚无到达时间")
            if self.cancelled_at or self.changed_at or self.changed_dimensions or self.revised_plan:
                raise ValueError("进行中状态不得混入取消或变更字段")
        elif self.travel_status == "cancelled":
            if self.cancelled_at is None:
                raise ValueError("取消行程必须记录取消时间")
            if (
                self.departed_at
                or self.arrived_at
                or self.changed_at
                or self.changed_dimensions
                or self.revised_plan
            ):
                raise ValueError("取消状态不得混入出发、到达或变更字段")
        elif self.travel_status == "materially_changed":
            if self.changed_at is None or not self.changed_dimensions or not self.revised_plan:
                raise ValueError("实质变更必须记录变更时间、维度和修订计划")
            if self.arrived_at or self.cancelled_at:
                raise ValueError("变更状态不得混入到达或取消字段")
            if len(self.changed_dimensions) != len(set(self.changed_dimensions)):
                raise ValueError("实质变更维度不得重复")
        elif any(
            value is not None
            for value in (
                self.departed_at,
                self.arrived_at,
                self.cancelled_at,
                self.changed_at,
                self.revised_plan,
            )
        ) or self.changed_dimensions:
            raise ValueError("未出发或无法判定不得伪造行程事件字段")
        for event_time in (
            self.departed_at,
            self.arrived_at,
            self.cancelled_at,
            self.changed_at,
        ):
            if event_time is not None and event_time > self.observed_at:
                raise ValueError("行程事件时间不得晚于观察时间")
        if not self.evidence:
            raise ValueError("回验必须保存至少一条证据")
        if bool(self.parent_outcome_id) != bool(self.correction_reason):
            raise ValueError("回验更正必须同时引用原记录并说明理由")
        return self


def _canonical_hash(value: object) -> str:
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _event_paths(strength: dict[str, Any]) -> list[dict[str, Any]]:
    paths: list[dict[str, Any]] = []
    for section in strength.get("event") or []:
        if not isinstance(section, dict):
            continue
        for target in (section.get("analysis") or {}).get("目标") or []:
            if not isinstance(target, dict):
                continue
            for path in (target.get("生克裁决") or {}).get("作用路径") or []:
                if isinstance(path, dict):
                    paths.append(
                        {
                            "role": section.get("role"),
                            "selected_line_position": target.get("用神爻位"),
                            **deepcopy(path),
                        }
                    )
    return paths


def _classify_travel_conditions(
    strength: dict[str, Any],
) -> tuple[str, dict[str, list[dict[str, Any]]]]:
    paths = _event_paths(strength)
    support = [
        item
        for item in paths
        if item.get("关系") == "生"
        and item.get("状态") == "effective"
        and item.get("目标") == "用神"
    ]
    obstruction = [
        item
        for item in paths
        if item.get("关系") == "克"
        and item.get("状态") == "effective"
        and item.get("目标") == "用神"
    ]
    transition = [
        item for item in paths if str(item.get("状态") or "").startswith("redirected_")
    ]
    unresolved = [
        item for item in paths if item.get("状态") in {"unresolved", "blocked"}
    ]
    evidence = {
        "support": support,
        "obstruction": obstruction,
        "transition": transition,
        "unresolved": unresolved,
    }
    if strength.get("status") in {"not_evaluated", "unresolved"}:
        return "evidence_insufficient", evidence
    if support and obstruction:
        return "support_and_obstruction", evidence
    if transition:
        return "travel_transition", evidence
    if support:
        return "travel_support_only", evidence
    if obstruction:
        return "travel_obstruction_only", evidence
    return "evidence_insufficient", evidence


def _not_evaluated(reason: str, inquiry: Inquiry) -> tuple[dict[str, Any], dict[str, Any]]:
    strength = {
        "schema_version": STRENGTH_CHAIN_SCHEMA,
        "rule_version": STRENGTH_CHAIN_RULESET,
        "source_state": current_source_state(),
        "status": "not_evaluated",
        "subject": [],
        "event": [],
        "unresolved_paths": [],
        "final_decision": {"can_enter_04d": False, "reason": reason},
    }
    timing = {
        "schema_version": TIMING_CANDIDATES_SCHEMA,
        "rule_version": TIMING_CANDIDATES_RULESET,
        "source_state": current_source_state(),
        "status": "not_evaluated",
        "scene": inquiry.scene_details.model_dump(mode="json"),
        "targets": [],
        "candidates": [],
        "conflicts": [],
        "insufficient_conditions": [reason],
        "final_decision": {
            "can_enter_04e": False,
            "reason": reason,
            "timing_candidates_are_predictions": False,
        },
    }
    return strength, timing


def _term_conflicts(
    inquiry: Inquiry, terms: TravelTerms | None, context: UseProtocolContext
) -> list[str]:
    if terms is None:
        return []
    conflicts: list[str] = []
    expected = FOCUS_DIMENSION_ROLE[terms.focus_dimension]
    if context.event_focus is not None and context.event_focus != expected:
        conflicts.append(
            f"focus_dimension={terms.focus_dimension} requires event_focus={expected}, "
            f"not {context.event_focus}"
        )
    if terms.planned_arrival_deadline > inquiry.observation_deadline:
        conflicts.append("planned_arrival_deadline exceeds observation_deadline")
    return conflicts


def analyze_travel(
    chart: dict[str, Any],
    inquiry: Inquiry,
    terms: TravelTerms | None,
    context: UseProtocolContext,
) -> dict[str, Any]:
    """Run 04A-04E for one explicit trip without replacing real-world safety checks."""

    if inquiry.scene_details.scene != "travel":
        raise TravelError("05F only accepts the travel scene")
    protocol = resolve_use_protocol(inquiry, context)
    missing_terms = (
        [
            "origin",
            "destination",
            "planned_departure_start",
            "planned_departure_end",
            "planned_arrival_deadline",
            "focus_dimension",
            "material_change_dimensions",
        ]
        if terms is None
        else []
    )
    term_conflicts = _term_conflicts(inquiry, terms, context)
    ready = (
        not missing_terms
        and not term_conflicts
        and protocol["readiness"] == "ready_for_04b_candidate_expansion"
    )
    if ready:
        candidates = expand_use_candidates(chart, protocol)
        if isinstance(candidates.get("final_decision"), dict):
            strength = evaluate_strength_chain(chart, candidates)
            timing = generate_timing_candidates(chart, inquiry, candidates, strength)
        else:
            strength, timing = _not_evaluated("04B candidate selection is unresolved", inquiry)
    else:
        candidates = {
            "schema_version": "liuyao_use_candidate_decision_v1",
            "source_state": current_source_state(),
            "status": "not_evaluated",
            "reason": "travel framing requires clarification or contains a conflict",
        }
        strength, timing = _not_evaluated(
            "travel framing requires clarification or contains a conflict", inquiry
        )

    evidence: dict[str, list[dict[str, Any]]]
    if protocol["readiness"] == "conflict" or term_conflicts:
        status = "conflict"
        evidence = {key: [] for key in ("support", "obstruction", "transition", "unresolved")}
    elif not ready:
        status = "evidence_insufficient"
        evidence = {key: [] for key in ("support", "obstruction", "transition", "unresolved")}
    else:
        status, evidence = _classify_travel_conditions(strength)

    knowledge = search_liuyao_knowledge(scene="travel")
    details = inquiry.scene_details.model_dump(mode="json")
    analysis: dict[str, Any] = {
        "schema_version": TRAVEL_SCHEMA,
        "rule_version": TRAVEL_RULESET,
        "source_state": current_source_state(),
        "scene": details,
        "intake": {
            "question_text": inquiry.question_text,
            "subject": inquiry.subject.model_dump(mode="json"),
            "itinerary": details["itinerary"],
            "planned_window": details["planned_window"],
            "known_constraints": list(details["known_constraints"]),
            "known_facts": list(inquiry.known_facts),
            "outcome_criterion": inquiry.outcome_criterion,
            "observation_deadline": inquiry.observation_deadline.isoformat(),
            "recording_mode": inquiry.recording_mode,
            "declared_event_focus": context.event_focus,
            "focus_basis": context.focus_basis,
            "terms": terms.model_dump(mode="json") if terms is not None else None,
            "minimum_follow_up_fields": list(
                dict.fromkeys([*protocol["missing_fields"], *missing_terms])
            ),
            "conflicts": [*protocol["conflicts"], *term_conflicts],
        },
        "protocol": protocol,
        "use_candidates": candidates,
        "strength_chain": strength,
        "assessment": {
            "status": status,
            "evidence": evidence,
            "bounded_conclusion": (
                "仅记录传统六爻规则下对明确行程的支持、阻滞、并见、转化或缺证；"
                "不保证成行、到达或安全，不替代现实交通与风险信息。"
            ),
            "outcome_prediction_made": False,
        },
        "timing": timing,
        "knowledge": {
            "snapshot": knowledge["snapshot"],
            "matched_rule_ids": [
                item["rule_id"] for item in knowledge["matches"]["rule_cards"]
            ],
            "authority_status": knowledge["authority_status"],
        },
        "real_world_decision_boundary": {
            "current_weather_checked": False,
            "current_transport_status_checked": False,
            "current_advisories_and_entry_rules_checked": False,
            "official_current_information_required": True,
            "route_or_safety_recommendation_made": False,
            "traditional_timing_is_safe_departure_time": False,
        },
        "boundaries": {
            "explicit_itinerary_and_window": terms is not None,
            "traveler_or_proxy_is_explicit": True,
            "focus_dimension_is_explicit": terms is not None,
            "material_change_dimensions_are_frozen": terms is not None,
            "automatic_recast": False,
            "completion_or_safety_guarantee": False,
            "timing_candidates_are_travel_predictions": False,
            "no_timing_candidate_is_valid": not bool(timing.get("candidates")),
        },
    }
    analysis["analysis_sha256"] = _canonical_hash(analysis)
    return analysis


def travel_criterion_result(
    travel_status: str,
    departed_at: datetime | None,
    arrived_at: datetime | None,
    cancelled_at: datetime | None,
    changed_at: datetime | None,
    deadline: datetime,
    observed_at: datetime,
) -> str:
    """Compare one observed travel state with the frozen deadline."""

    if travel_status == "completed":
        assert arrived_at is not None
        return "completed_by_deadline" if arrived_at <= deadline else "completed_after_deadline"
    if travel_status == "underway":
        assert departed_at is not None
        return "underway_by_deadline" if departed_at <= deadline else "departed_after_deadline"
    if travel_status == "cancelled":
        assert cancelled_at is not None
        return "cancelled_by_deadline" if cancelled_at <= deadline else "cancelled_after_deadline"
    if travel_status == "materially_changed":
        assert changed_at is not None
        return (
            "materially_changed_by_deadline"
            if changed_at <= deadline
            else "materially_changed_after_deadline"
        )
    if travel_status == "not_departed":
        return "pending_before_deadline" if observed_at < deadline else "not_departed_by_deadline"
    return "indeterminate"
