"""Deterministic Y-AGENT-05A job-application scene package."""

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

JOB_APPLICATION_SCHEMA = "liuyao_job_application_analysis_v1"
JOB_APPLICATION_REPORT_SCHEMA = "liuyao_job_application_report_v1"
JOB_APPLICATION_OUTCOME_SCHEMA = "liuyao_job_application_outcome_v1"
JOB_APPLICATION_RULESET = "liuyao_job_application_scene_v1"


class JobApplicationError(ValueError):
    """Raised when the 05A scene package cannot consume an input safely."""


class CreateJobApplicationReport(FrozenInput):
    request_id: RequestKey
    cast_id: RequestKey
    use_context: UseProtocolContext = UseProtocolContext()


class RecordJobApplicationOutcome(FrozenInput):
    request_id: RequestKey
    report_id: RequestKey
    outcome_status: Literal[
        "offered", "rejected", "still_pending", "withdrawn", "unable_to_determine"
    ]
    observed_at: Timestamp
    occurred_at: Timestamp | None = None
    evidence_source: Literal[
        "user_report", "employer_message", "document", "public_record", "other"
    ]
    evidence: tuple[Text, ...]
    parent_outcome_id: RequestKey | None = None
    correction_reason: Text | None = None

    @model_validator(mode="after")
    def validate_event_and_correction(self) -> RecordJobApplicationOutcome:
        happened = self.outcome_status in {"offered", "rejected", "withdrawn"}
        if happened != (self.occurred_at is not None):
            raise ValueError("已发生结果必须记录发生时间，未定结果不得伪造时间")
        if self.occurred_at is not None and self.occurred_at > self.observed_at:
            raise ValueError("结果发生时间不得晚于观察时间")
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


def _classify(strength: dict[str, Any]) -> tuple[str, dict[str, list[dict[str, Any]]]]:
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
        return "transition", evidence
    if support:
        return "support_only", evidence
    if obstruction:
        return "obstruction_only", evidence
    return "evidence_insufficient", evidence


def analyze_job_application(
    chart: dict[str, Any],
    inquiry: Inquiry,
    context: UseProtocolContext | None = None,
) -> dict[str, Any]:
    """Run 04A-04E for one structured job application without predicting reality."""

    if inquiry.scene_details.scene != "job_application":
        raise JobApplicationError("05A only accepts the job_application scene")
    protocol = resolve_use_protocol(inquiry, context)
    candidates = expand_use_candidates(chart, protocol)
    if isinstance(candidates.get("final_decision"), dict):
        strength = evaluate_strength_chain(chart, candidates)
        timing = generate_timing_candidates(chart, inquiry, candidates, strength)
    else:
        strength = {
            "schema_version": STRENGTH_CHAIN_SCHEMA,
            "rule_version": STRENGTH_CHAIN_RULESET,
            "source_state": current_source_state(),
            "status": "not_evaluated",
            "subject": [],
            "event": [],
            "unresolved_paths": [],
            "final_decision": {
                "can_enter_04d": False,
                "reason": "04A protocol requires clarification or contains a conflict",
            },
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
            "insufficient_conditions": [],
            "final_decision": {
                "can_enter_04e": False,
                "reason": "04A protocol requires clarification or contains a conflict",
                "timing_candidates_are_predictions": False,
            },
        }
    evidence: dict[str, list[dict[str, Any]]]
    if protocol["readiness"] == "conflict":
        status = "conflict"
        evidence = {key: [] for key in ("support", "obstruction", "transition", "unresolved")}
    elif protocol["readiness"] != "ready_for_04b_candidate_expansion":
        status = "evidence_insufficient"
        evidence = {key: [] for key in ("support", "obstruction", "transition", "unresolved")}
    else:
        status, evidence = _classify(strength)
    knowledge = search_liuyao_knowledge(scene="job_application")
    analysis: dict[str, Any] = {
        "schema_version": JOB_APPLICATION_SCHEMA,
        "rule_version": JOB_APPLICATION_RULESET,
        "source_state": current_source_state(),
        "scene": inquiry.scene_details.model_dump(mode="json"),
        "intake": {
            "question_text": inquiry.question_text,
            "subject": inquiry.subject.model_dump(mode="json"),
            "known_facts": list(inquiry.known_facts),
            "outcome_criterion": inquiry.outcome_criterion,
            "observation_deadline": inquiry.observation_deadline.isoformat(),
            "recording_mode": inquiry.recording_mode,
            "minimum_follow_up_fields": list(protocol["missing_fields"]),
        },
        "protocol": protocol,
        "use_candidates": candidates,
        "strength_chain": strength,
        "assessment": {
            "status": status,
            "evidence": evidence,
            "bounded_conclusion": (
                "仅记录传统六爻规则下的支持、阻滞、并见、转化或证据不足状态；"
                "不等同于现实中必然录用或拒绝。"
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
            "automatic_recast": False,
            "timing_candidates_are_event_predictions": False,
            "no_timing_candidate_is_valid": not bool(timing.get("candidates")),
            "medical_or_employment_decision_advice": False,
        },
    }
    analysis["analysis_sha256"] = _canonical_hash(analysis)
    return analysis


def criterion_result(
    outcome_status: str, occurred_at: datetime | None, deadline: datetime, observed_at: datetime
) -> str:
    """Map an observed event to the frozen criterion/deadline without scoring a forecast."""

    if outcome_status == "offered":
        assert occurred_at is not None
        return "met_by_deadline" if occurred_at <= deadline else "late_offer_after_deadline"
    if outcome_status in {"rejected", "withdrawn"}:
        return "not_met"
    if outcome_status == "still_pending":
        return "pending_before_deadline" if observed_at < deadline else "not_met_by_deadline"
    return "indeterminate"
