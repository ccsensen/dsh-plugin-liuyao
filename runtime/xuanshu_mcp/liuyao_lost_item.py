"""Deterministic Y-AGENT-05E lost-item scene package."""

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

LOST_ITEM_SCHEMA = "liuyao_lost_item_analysis_v1"
LOST_ITEM_REPORT_SCHEMA = "liuyao_lost_item_report_v1"
LOST_ITEM_OUTCOME_SCHEMA = "liuyao_lost_item_outcome_v1"
LOST_ITEM_RULESET = "liuyao_lost_item_scene_v1"

ITEM_CATEGORY_ROLE = {
    "document_clothing_vehicle_or_shelter": "父",
    "property_or_valuable": "妻",
    "animal_or_pet": "子",
}

BRANCH_DIRECTION = {
    "子": "north",
    "丑": "northeast",
    "寅": "northeast",
    "卯": "east",
    "辰": "southeast",
    "巳": "southeast",
    "午": "south",
    "未": "southwest",
    "申": "southwest",
    "酉": "west",
    "戌": "northwest",
    "亥": "northwest",
}


class LostItemError(ValueError):
    """Raised when the 05E package cannot consume an input safely."""


class LostItemTerms(FrozenInput):
    item_category: Literal[
        "document_clothing_vehicle_or_shelter",
        "property_or_valuable",
        "animal_or_pet",
        "other_explicit",
    ]
    category_basis: Text
    verification_markers: tuple[Text, ...]
    search_scope: Literal["indoor", "outdoor", "mixed", "unknown"]

    @model_validator(mode="after")
    def validate_markers(self) -> LostItemTerms:
        if not self.verification_markers:
            raise ValueError("失物必须冻结至少一项可核验特征")
        if len(self.verification_markers) != len(set(self.verification_markers)):
            raise ValueError("失物核验特征不得重复")
        return self


class CreateLostItemReport(FrozenInput):
    request_id: RequestKey
    cast_id: RequestKey
    terms: LostItemTerms
    use_context: UseProtocolContext


class RecordLostItemOutcome(FrozenInput):
    request_id: RequestKey
    report_id: RequestKey
    search_status: Literal["found", "not_found", "still_searching", "unable_to_determine"]
    observed_at: Timestamp
    found_at: Timestamp | None = None
    found_location: Text | None = None
    matched_verification_markers: tuple[Text, ...] = ()
    searched_areas_since_report: tuple[Text, ...] = ()
    evidence_source: Literal[
        "user_report", "photo", "location_record", "witness", "other"
    ]
    evidence: tuple[Text, ...]
    parent_outcome_id: RequestKey | None = None
    correction_reason: Text | None = None

    @model_validator(mode="after")
    def validate_status_and_correction(self) -> RecordLostItemOutcome:
        found_fields = self.found_at is not None or self.found_location is not None
        if self.search_status == "found":
            if self.found_at is None or self.found_location is None:
                raise ValueError("找到失物必须记录找到时间和地点")
            if not self.matched_verification_markers:
                raise ValueError("找到失物必须记录至少一项匹配的冻结核验特征")
            if self.found_at > self.observed_at:
                raise ValueError("找到时间不得晚于观察时间")
        elif found_fields or self.matched_verification_markers:
            raise ValueError("未找到状态不得伪造找到时间、地点或核验特征")
        if self.search_status in {"not_found", "still_searching"}:
            if not self.searched_areas_since_report:
                raise ValueError("未找到或继续查找必须记录本轮已查范围")
        elif self.searched_areas_since_report:
            raise ValueError("找到或无法判定状态不得混入未找到查找范围")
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


def _classify_recovery_conditions(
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
        return "recovery_transition", evidence
    if support:
        return "recovery_support_only", evidence
    if obstruction:
        return "recovery_obstruction_only", evidence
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


def _category_conflicts(
    terms: LostItemTerms | None, context: UseProtocolContext
) -> list[str]:
    if terms is None or context.event_focus is None:
        return []
    expected = ITEM_CATEGORY_ROLE.get(terms.item_category)
    if expected is not None and expected != context.event_focus:
        return [
            f"item_category={terms.item_category} requires event_focus={expected}, "
            f"not {context.event_focus}"
        ]
    return []


def _direction_candidates(
    chart: dict[str, Any], candidates: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[str]]:
    if candidates.get("status") != "selected":
        return [], ["用神爻未唯一选定，不生成方位复查候选"]
    branches = (chart.get("本卦") or {}).get("地支")
    if not isinstance(branches, list) or len(branches) != 6:
        return [], ["冻结盘缺少六个本卦爻支，不生成方位复查候选"]
    result: list[dict[str, Any]] = []
    for section in candidates.get("event") or []:
        if not isinstance(section, dict):
            continue
        positions = ((section.get("selection") or {}).get("最终裁决") or {}).get(
            "选定爻位"
        )
        if not isinstance(positions, list):
            continue
        for position in positions:
            if not isinstance(position, int) or not 1 <= position <= 6:
                continue
            branch = branches[position - 1]
            sector = BRANCH_DIRECTION.get(branch)
            if sector is None:
                continue
            result.append(
                {
                    "role": section.get("role"),
                    "line_position": position,
                    "branch": branch,
                    "sector": sector,
                    "precision": "eight_sector_only",
                    "basis": "selected_event_line_branch",
                    "search_priority_only": True,
                    "location_prediction_made": False,
                }
            )
    if not result:
        return [], ["已选候选没有可定位的本卦爻位，不伪造方位"]
    return result, []


def analyze_lost_item(
    chart: dict[str, Any],
    inquiry: Inquiry,
    terms: LostItemTerms | None,
    context: UseProtocolContext,
) -> dict[str, Any]:
    """Run 04A-04E for one explicit lost item and bounded search candidates."""

    if inquiry.scene_details.scene != "lost_item":
        raise LostItemError("05E only accepts the lost_item scene")
    protocol = resolve_use_protocol(inquiry, context)
    missing_terms = (
        ["item_category", "category_basis", "verification_markers", "search_scope"]
        if terms is None
        else []
    )
    category_conflicts = _category_conflicts(terms, context)
    ready = (
        not missing_terms
        and not category_conflicts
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
            "reason": "lost-item framing requires clarification or contains a conflict",
        }
        strength, timing = _not_evaluated(
            "lost-item framing requires clarification or contains a conflict", inquiry
        )

    evidence: dict[str, list[dict[str, Any]]]
    if protocol["readiness"] == "conflict" or category_conflicts:
        status = "conflict"
        evidence = {key: [] for key in ("support", "obstruction", "transition", "unresolved")}
    elif not ready:
        status = "evidence_insufficient"
        evidence = {key: [] for key in ("support", "obstruction", "transition", "unresolved")}
    else:
        status, evidence = _classify_recovery_conditions(strength)

    directions, direction_gaps = _direction_candidates(chart, candidates)
    if not ready:
        directions, direction_gaps = [], ["失物框架未就绪，不生成方位复查候选"]
    knowledge = search_liuyao_knowledge(scene="lost_item")
    details = inquiry.scene_details.model_dump(mode="json")
    analysis: dict[str, Any] = {
        "schema_version": LOST_ITEM_SCHEMA,
        "rule_version": LOST_ITEM_RULESET,
        "source_state": current_source_state(),
        "scene": details,
        "intake": {
            "question_text": inquiry.question_text,
            "subject": inquiry.subject.model_dump(mode="json"),
            "item_owner": inquiry.subject.event_subject,
            "item": details["item"],
            "last_confirmed": details["last_confirmed"],
            "searched_areas": list(details["searched_areas"]),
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
            "conflicts": [*protocol["conflicts"], *category_conflicts],
        },
        "protocol": protocol,
        "use_candidates": candidates,
        "strength_chain": strength,
        "assessment": {
            "status": status,
            "evidence": evidence,
            "bounded_conclusion": (
                "仅记录传统六爻规则下对明确失物找回的支持、阻滞、并见、转化或缺证；"
                "不保证找回，不指认人物、盗窃、精确房间或距离。"
            ),
            "outcome_prediction_made": False,
        },
        "direction_candidates": {
            "rule_version": "liuyao_selected_line_branch_eight_sector_v1",
            "source_state": current_source_state(),
            "candidates": directions,
            "insufficient_conditions": direction_gaps,
            "boundary": {
                "search_priority_only": True,
                "exact_location_prediction": False,
                "room_person_distance_inference": False,
            },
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
            "single_explicit_item": True,
            "owner_or_proxy_is_explicit": True,
            "item_role_basis_is_explicit": context.event_focus is not None,
            "searched_areas_are_frozen": True,
            "theft_or_person_attribution": False,
            "recovery_guarantee": False,
            "automatic_recast": False,
            "timing_candidates_are_recovery_predictions": False,
            "no_direction_candidate_is_valid": not bool(directions),
            "no_timing_candidate_is_valid": not bool(timing.get("candidates")),
        },
    }
    analysis["analysis_sha256"] = _canonical_hash(analysis)
    return analysis


def lost_item_criterion_result(
    search_status: str,
    found_at: datetime | None,
    deadline: datetime,
    observed_at: datetime,
) -> str:
    """Compare an observed recovery state with the frozen deadline."""

    if search_status == "found":
        assert found_at is not None
        return "found_by_deadline" if found_at <= deadline else "found_after_deadline"
    if search_status == "not_found":
        return "pending_before_deadline" if observed_at < deadline else "not_found_by_deadline"
    if search_status == "still_searching":
        return (
            "search_open_before_deadline"
            if observed_at < deadline
            else "search_open_after_deadline"
        )
    return "indeterminate"
