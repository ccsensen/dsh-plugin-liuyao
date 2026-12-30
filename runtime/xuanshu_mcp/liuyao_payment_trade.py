"""Deterministic Y-AGENT-05C payment/trade scene package."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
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

PAYMENT_TRADE_SCHEMA = "liuyao_payment_trade_analysis_v1"
PAYMENT_TRADE_REPORT_SCHEMA = "liuyao_payment_trade_report_v1"
PAYMENT_TRADE_OUTCOME_SCHEMA = "liuyao_payment_trade_outcome_v1"
PAYMENT_TRADE_RULESET = "liuyao_payment_trade_scene_v1"

PositiveAmount = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=4)]
CurrencyCode = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class PaymentTradeError(ValueError):
    """Raised when the 05C package cannot consume an input safely."""


class PaymentTradeTerms(FrozenInput):
    """Structured terms frozen with a report, without changing old inquiries."""

    obligation_direction: Literal["incoming", "outgoing"]
    expected_amount: PositiveAmount
    currency: CurrencyCode
    due_at: Timestamp
    role_basis: Text | None = None


class CreatePaymentTradeReport(FrozenInput):
    request_id: RequestKey
    cast_id: RequestKey
    terms: PaymentTradeTerms
    use_context: UseProtocolContext = UseProtocolContext()


class RecordPaymentTradeOutcome(FrozenInput):
    request_id: RequestKey
    report_id: RequestKey
    settlement_status: Literal[
        "fulfilled_in_full",
        "fulfilled_in_part",
        "not_fulfilled",
        "disputed",
        "unable_to_determine",
    ]
    observed_at: Timestamp
    occurred_at: Timestamp | None = None
    settled_amount: PositiveAmount | None = None
    currency: CurrencyCode | None = None
    evidence_source: Literal[
        "user_report",
        "counterparty_message",
        "bank_record",
        "invoice_or_contract",
        "platform_record",
        "other",
    ]
    evidence: tuple[Text, ...]
    parent_outcome_id: RequestKey | None = None
    correction_reason: Text | None = None

    @model_validator(mode="after")
    def validate_settlement_and_correction(self) -> RecordPaymentTradeOutcome:
        quantified = self.settlement_status in {
            "fulfilled_in_full",
            "fulfilled_in_part",
        }
        if quantified != (
            self.occurred_at is not None
            and self.settled_amount is not None
            and self.currency is not None
        ):
            raise ValueError("全额或部分履行必须同时记录发生时间、金额和币种，其他状态不得伪造")
        if self.occurred_at is not None and self.occurred_at > self.observed_at:
            raise ValueError("履行发生时间不得晚于观察时间")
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


def _classify_settlement_conditions(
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
        return "settlement_transition", evidence
    if support:
        return "settlement_support_only", evidence
    if obstruction:
        return "settlement_obstruction_only", evidence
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


def _terms_issues(inquiry: Inquiry, terms: PaymentTradeTerms | None) -> tuple[list[str], list[str]]:
    if terms is None:
        return ["obligation_direction", "expected_amount", "currency", "due_at"], []
    details = inquiry.scene_details
    assert details.scene == "payment_trade"
    conflicts: list[str] = []
    role_direction = {
        "payee": "incoming",
        "seller": "incoming",
        "payer": "outgoing",
        "buyer": "outgoing",
    }
    expected_direction = role_direction.get(details.querent_role)
    if expected_direction is None and not terms.role_basis:
        conflicts.append("querent_role=other时必须记录role_basis")
    elif expected_direction is not None and terms.obligation_direction != expected_direction:
        conflicts.append("收付方向与求测人交易角色冲突")
    if terms.due_at > inquiry.observation_deadline:
        conflicts.append("义务到期时刻不得晚于观察截止时间")
    return [], conflicts


def analyze_payment_trade(
    chart: dict[str, Any],
    inquiry: Inquiry,
    terms: PaymentTradeTerms | None,
    context: UseProtocolContext | None = None,
) -> dict[str, Any]:
    """Run 04A-04E for one explicit obligation without predicting settlement."""

    if inquiry.scene_details.scene != "payment_trade":
        raise PaymentTradeError("05C only accepts the payment_trade scene")
    protocol = resolve_use_protocol(inquiry, context)
    missing, term_conflicts = _terms_issues(inquiry, terms)
    if term_conflicts:
        readiness = "conflict"
    elif missing:
        readiness = "needs_clarification"
    else:
        readiness = protocol["readiness"]

    if readiness == "ready_for_04b_candidate_expansion":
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
            "reason": "payment terms require clarification or contain a conflict",
        }
        strength, timing = _not_evaluated(
            "payment terms require clarification or contain a conflict", inquiry
        )

    evidence: dict[str, list[dict[str, Any]]]
    if readiness == "conflict":
        status = "conflict"
        evidence = {key: [] for key in ("support", "obstruction", "transition", "unresolved")}
    elif readiness != "ready_for_04b_candidate_expansion":
        status = "evidence_insufficient"
        evidence = {key: [] for key in ("support", "obstruction", "transition", "unresolved")}
    else:
        status, evidence = _classify_settlement_conditions(strength)

    knowledge = search_liuyao_knowledge(scene="payment_trade")
    analysis: dict[str, Any] = {
        "schema_version": PAYMENT_TRADE_SCHEMA,
        "rule_version": PAYMENT_TRADE_RULESET,
        "source_state": current_source_state(),
        "scene": inquiry.scene_details.model_dump(mode="json"),
        "intake": {
            "question_text": inquiry.question_text,
            "subject": inquiry.subject.model_dump(mode="json"),
            "known_facts": list(inquiry.known_facts),
            "outcome_criterion": inquiry.outcome_criterion,
            "observation_deadline": inquiry.observation_deadline.isoformat(),
            "recording_mode": inquiry.recording_mode,
            "terms": terms.model_dump(mode="json") if terms is not None else None,
            "minimum_follow_up_fields": list(
                dict.fromkeys([*protocol["missing_fields"], *missing])
            ),
            "term_conflicts": term_conflicts,
        },
        "protocol": protocol,
        "use_candidates": candidates,
        "strength_chain": strength,
        "assessment": {
            "status": status,
            "evidence": evidence,
            "bounded_conclusion": (
                "仅记录传统六爻规则下对明确收付义务的支持、阻滞、并见、转化或缺证；"
                "不等同于现实款项必然全额、部分或不会到账。"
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
            "querent_role_and_counterparty_are_frozen": True,
            "wife_wealth_is_event_focus_not_counterparty_intent": True,
            "contract_signature_requires_a_separate_document_question": True,
            "automatic_recast": False,
            "timing_candidates_are_event_predictions": False,
            "no_timing_candidate_is_valid": not bool(timing.get("candidates")),
            "financial_or_collection_advice": False,
        },
    }
    analysis["analysis_sha256"] = _canonical_hash(analysis)
    return analysis


def payment_criterion_result(
    settlement_status: str,
    occurred_at: datetime | None,
    due_at: datetime,
    deadline: datetime,
    observed_at: datetime,
) -> str:
    """Map an observed settlement to frozen due/deadline terms without scoring divination."""

    if settlement_status == "fulfilled_in_full":
        assert occurred_at is not None
        if occurred_at <= due_at:
            return "fulfilled_in_full_by_due"
        if occurred_at <= deadline:
            return "fulfilled_in_full_after_due_before_deadline"
        return "fulfilled_in_full_after_deadline"
    if settlement_status == "fulfilled_in_part":
        assert occurred_at is not None
        if occurred_at <= due_at:
            return "fulfilled_in_part_by_due"
        if occurred_at <= deadline:
            return "fulfilled_in_part_after_due_before_deadline"
        return "fulfilled_in_part_after_deadline"
    if settlement_status == "not_fulfilled":
        if observed_at < due_at:
            return "not_due_yet"
        if observed_at < deadline:
            return "overdue_not_fulfilled"
        return "not_fulfilled_by_deadline"
    if settlement_status == "disputed":
        return "disputed_not_scored"
    return "indeterminate"
