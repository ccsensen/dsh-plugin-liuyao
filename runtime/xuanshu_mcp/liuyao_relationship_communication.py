"""Deterministic Y-AGENT-05D relationship-communication scene package."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field, model_validator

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

RELATIONSHIP_COMMUNICATION_SCHEMA = "liuyao_relationship_communication_analysis_v1"
RELATIONSHIP_COMMUNICATION_REPORT_SCHEMA = "liuyao_relationship_communication_report_v1"
RELATIONSHIP_COMMUNICATION_OUTCOME_SCHEMA = "liuyao_relationship_communication_outcome_v1"
RELATIONSHIP_COMMUNICATION_RULESET = "liuyao_relationship_communication_scene_v1"

ComponentId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")]


class RelationshipCommunicationError(ValueError):
    """Raised when the 05D package cannot consume an input safely."""


class ObservableCommunicationComponent(FrozenInput):
    component_id: ComponentId
    description: Text


class CommunicationTerms(FrozenInput):
    direction: Literal["incoming", "outgoing", "bilateral"]
    event_kind: Literal[
        "initial_contact",
        "reply",
        "conversation",
        "explicit_commitment",
        "documented_notice",
        "other_observable",
    ]
    observable_basis: Text
    required_components: tuple[ObservableCommunicationComponent, ...]

    @model_validator(mode="after")
    def validate_components(self) -> CommunicationTerms:
        if not self.required_components:
            raise ValueError("沟通事件必须冻结至少一个可观察组成项")
        ids = [item.component_id for item in self.required_components]
        if len(ids) != len(set(ids)):
            raise ValueError("沟通事件组成项ID不得重复")
        return self


class CreateRelationshipCommunicationReport(FrozenInput):
    request_id: RequestKey
    cast_id: RequestKey
    terms: CommunicationTerms
    use_context: UseProtocolContext


class RecordRelationshipCommunicationOutcome(FrozenInput):
    request_id: RequestKey
    report_id: RequestKey
    event_status: Literal[
        "occurred",
        "partially_occurred",
        "not_observed",
        "explicitly_cancelled",
        "unable_to_determine",
    ]
    observed_at: Timestamp
    occurred_at: Timestamp | None = None
    observed_component_ids: tuple[ComponentId, ...] = ()
    evidence_source: Literal[
        "user_report",
        "counterparty_message",
        "platform_record",
        "document",
        "witness",
        "other",
    ]
    evidence: tuple[Text, ...]
    parent_outcome_id: RequestKey | None = None
    correction_reason: Text | None = None

    @model_validator(mode="after")
    def validate_event_and_correction(self) -> RecordRelationshipCommunicationOutcome:
        happened = self.event_status in {
            "occurred",
            "partially_occurred",
            "explicitly_cancelled",
        }
        if happened != (self.occurred_at is not None):
            raise ValueError("已发生或明确取消的沟通事件必须记录发生时间，其他状态不得伪造")
        if self.occurred_at is not None and self.occurred_at > self.observed_at:
            raise ValueError("沟通事件发生时间不得晚于观察时间")
        if len(self.observed_component_ids) != len(set(self.observed_component_ids)):
            raise ValueError("已观察组成项ID不得重复")
        if self.event_status in {"occurred", "partially_occurred"}:
            if not self.observed_component_ids:
                raise ValueError("已发生或部分发生必须记录至少一个可观察组成项")
        elif self.observed_component_ids:
            raise ValueError("未观察、取消或无法判定不得伪造已观察组成项")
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


def _classify_communication_conditions(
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
        return "communication_transition", evidence
    if support:
        return "communication_support_only", evidence
    if obstruction:
        return "communication_obstruction_only", evidence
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


def analyze_relationship_communication(
    chart: dict[str, Any],
    inquiry: Inquiry,
    terms: CommunicationTerms | None,
    context: UseProtocolContext,
) -> dict[str, Any]:
    """Run 04A-04E for one observable communication event without mind reading."""

    if inquiry.scene_details.scene != "relationship_communication":
        raise RelationshipCommunicationError(
            "05D only accepts the relationship_communication scene"
        )
    protocol = resolve_use_protocol(inquiry, context)
    missing_terms = (
        ["direction", "event_kind", "observable_basis", "required_components"]
        if terms is None
        else []
    )
    ready = (
        not missing_terms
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
            "reason": "communication framing requires clarification or contains a conflict",
        }
        strength, timing = _not_evaluated(
            "communication framing requires clarification or contains a conflict", inquiry
        )

    evidence: dict[str, list[dict[str, Any]]]
    if protocol["readiness"] == "conflict":
        status = "conflict"
        evidence = {key: [] for key in ("support", "obstruction", "transition", "unresolved")}
    elif not ready:
        status = "evidence_insufficient"
        evidence = {key: [] for key in ("support", "obstruction", "transition", "unresolved")}
    else:
        status, evidence = _classify_communication_conditions(strength)

    knowledge = search_liuyao_knowledge(scene="relationship_communication")
    analysis: dict[str, Any] = {
        "schema_version": RELATIONSHIP_COMMUNICATION_SCHEMA,
        "rule_version": RELATIONSHIP_COMMUNICATION_RULESET,
        "source_state": current_source_state(),
        "scene": inquiry.scene_details.model_dump(mode="json"),
        "intake": {
            "question_text": inquiry.question_text,
            "subject": inquiry.subject.model_dump(mode="json"),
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
        },
        "protocol": protocol,
        "use_candidates": candidates,
        "strength_chain": strength,
        "assessment": {
            "status": status,
            "evidence": evidence,
            "bounded_conclusion": (
                "仅记录传统六爻规则下对明确、可观察沟通事件的支持、阻滞、并见、转化或缺证；"
                "不推断对方未表达的感情、意图、诚意、态度或其他心理状态。"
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
        "boundaries": {
            "other_party_is_explicit": True,
            "observable_event_components_are_frozen": terms is not None,
            "unexpressed_mental_state_inference": False,
            "relationship_advice_or_manipulation": False,
            "automatic_recast": False,
            "timing_candidates_are_event_predictions": False,
            "no_timing_candidate_is_valid": not bool(timing.get("candidates")),
        },
    }
    analysis["analysis_sha256"] = _canonical_hash(analysis)
    return analysis


def communication_criterion_result(
    event_status: str,
    occurred_at: datetime | None,
    deadline: datetime,
    observed_at: datetime,
) -> str:
    """Compare an observable event with its deadline without scoring divination."""

    if event_status == "occurred":
        assert occurred_at is not None
        return "occurred_by_deadline" if occurred_at <= deadline else "occurred_after_deadline"
    if event_status == "partially_occurred":
        assert occurred_at is not None
        return (
            "partially_occurred_by_deadline"
            if occurred_at <= deadline
            else "partially_occurred_after_deadline"
        )
    if event_status == "not_observed":
        return "pending_before_deadline" if observed_at < deadline else "not_observed_by_deadline"
    if event_status == "explicitly_cancelled":
        return "explicitly_cancelled"
    return "indeterminate"
