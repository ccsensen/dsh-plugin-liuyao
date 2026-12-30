"""Y-AGENT-04A subject framing and six-scene use-role protocol.

This layer deliberately stops before choosing a concrete line.  It turns an
already structured inquiry into subject and event-role candidates, or names
the exact structured fact that is still missing.  Free-text kinship and item
names are never parsed here.
"""

from __future__ import annotations

from liuyao.assets import load_json

from typing import Any, Literal

from pydantic import model_validator

from .liuyao_professional_context import ProfessionalUseInquiry
from .liuyao_question_models import FrozenInput, Inquiry, Text
from .liuyao_source_policy import current_source_state

USE_PROTOCOL_SCHEMA = "liuyao_use_protocol_v1"
USE_PROTOCOL_RULESET = "liuyao_subject_scene_use_protocol_v1"

UseRole = Literal["父", "官", "兄", "妻", "子", "世", "应"]
ProxyRelation = Literal[
    "parent_or_elder",
    "husband",
    "wife_or_partner",
    "sibling_or_peer",
    "child_or_junior",
    "master_or_employer",
    "other_explicit",
]

PROXY_RELATION_ROLE: dict[str, UseRole] = {
    "parent_or_elder": "父",
    "husband": "官",
    "wife_or_partner": "妻",
    "sibling_or_peer": "兄",
    "child_or_junior": "子",
    "master_or_employer": "父",
}

_BASIS = {key: ref["basis"] for key, ref in load_json("knowledge/scene-references.json").items()}
SCENE_RULES: dict[str, dict[str, Any]] = {
    "self_inquiry": {
        "rule_card_id": "liuyao.classical.self",
        "fixed_event_focus": "世", "allowed_event_focus": ["世"],
        "basis": _BASIS["self_inquiry"],
    },
    "job_application": {
        "rule_card_id": "liuyao-use-job-001",
        "fixed_event_focus": "官",
        "allowed_event_focus": ["官"],
        "basis": _BASIS["job_application"],
    },
    "task_completion": {
        "rule_card_id": "liuyao-use-task-001",
        "fixed_event_focus": None,
        "allowed_event_focus": ["父", "官", "兄", "妻", "子", "世", "应"],
        "basis": _BASIS["task_completion"],
    },
    "payment_trade": {
        "rule_card_id": "liuyao-use-payment-001",
        "fixed_event_focus": "妻",
        "allowed_event_focus": ["妻"],
        "basis": _BASIS["payment_trade"],
    },
    "relationship_communication": {
        "rule_card_id": "liuyao-use-communication-001",
        "fixed_event_focus": None,
        "allowed_event_focus": ["父", "官", "兄", "妻", "子", "应"],
        "basis": _BASIS["relationship_communication"],
    },
    "lost_item": {
        "rule_card_id": "liuyao-use-lost-item-001",
        "fixed_event_focus": None,
        "allowed_event_focus": ["父", "妻", "子"],
        "basis": _BASIS["lost_item"],
    },
    "travel": {
        "rule_card_id": "liuyao-use-travel-001",
        "fixed_event_focus": None,
        "allowed_event_focus": ["世", "父", "应"],
        "basis": _BASIS["travel"],
    },
}


class UseProtocolContext(FrozenInput):
    """Explicit facts needed beyond the immutable inquiry record."""

    proxy_relation_class: ProxyRelation | None = None
    proxy_subject_focus: UseRole | None = None
    event_focus: UseRole | None = None
    focus_basis: Text | None = None

    @model_validator(mode="after")
    def declared_roles_have_a_basis(self) -> UseProtocolContext:
        role_declared = self.proxy_subject_focus is not None or self.event_focus is not None
        if role_declared and not self.focus_basis:
            raise ValueError("显式主体或事件角色必须同时记录取用依据")
        if self.proxy_relation_class != "other_explicit" and self.proxy_subject_focus is not None:
            raise ValueError("只有other_explicit关系可以另行声明代占主体角色")
        return self


def _subject_frame(
    inquiry: Inquiry | ProfessionalUseInquiry, context: UseProtocolContext
) -> dict[str, Any]:
    subject = inquiry.subject
    if subject.consultation == "self":
        if context.proxy_relation_class is not None or context.proxy_subject_focus is not None:
            return {
                "status": "conflict",
                "anchor_candidates": [],
                "missing_fields": [],
                "conflicts": ["自占不能携带代占关系分类或代占主体角色"],
            }
        return {
            "status": "resolved",
            "anchor_candidates": ["世"],
            "missing_fields": [],
            "conflicts": [],
        }

    relation = context.proxy_relation_class
    if relation is None:
        return {
            "status": "needs_clarification",
            "anchor_candidates": [],
            "missing_fields": ["proxy_relation_class"],
            "conflicts": [],
        }
    if relation == "other_explicit":
        if context.proxy_subject_focus is None:
            return {
                "status": "needs_clarification",
                "anchor_candidates": [],
                "missing_fields": ["proxy_subject_focus"],
                "conflicts": [],
            }
        anchor: UseRole = context.proxy_subject_focus
    else:
        anchor = PROXY_RELATION_ROLE[relation]
    return {
        "status": "resolved",
        "anchor_candidates": [anchor],
        "missing_fields": [],
        "conflicts": [],
    }


def _event_frame(scene: str, context: UseProtocolContext) -> dict[str, Any]:
    rule = SCENE_RULES[scene]
    fixed = rule["fixed_event_focus"]
    declared = context.event_focus
    if fixed is not None:
        if declared is not None and declared != fixed:
            return {
                "status": "conflict",
                "focus_candidates": [fixed],
                "missing_fields": [],
                "conflicts": [f"场景固定事件角色为{fixed}，与显式角色{declared}冲突"],
            }
        return {
            "status": "resolved",
            "focus_candidates": [fixed],
            "missing_fields": [],
            "conflicts": [],
        }
    if declared is None:
        return {
            "status": "needs_clarification",
            "focus_candidates": [],
            "missing_fields": ["event_focus", "focus_basis"],
            "conflicts": [],
        }
    if declared not in rule["allowed_event_focus"]:
        return {
            "status": "conflict",
            "focus_candidates": [],
            "missing_fields": [],
            "conflicts": [
                f"事件角色{declared}不在{scene}协议允许范围："
                + "、".join(rule["allowed_event_focus"])
            ],
        }
    return {
        "status": "resolved",
        "focus_candidates": [declared],
        "missing_fields": [],
        "conflicts": [],
    }


def resolve_use_protocol(
    inquiry: Inquiry | ProfessionalUseInquiry,
    context: UseProtocolContext | None = None,
) -> dict[str, Any]:
    """Resolve role framing without selecting a line or interpreting outcomes."""

    context = context or UseProtocolContext()
    scene = inquiry.scene_details.scene
    rule = SCENE_RULES[scene]
    subject = _subject_frame(inquiry, context)
    event = _event_frame(scene, context)
    conflicts = [*subject["conflicts"], *event["conflicts"]]
    missing = list(dict.fromkeys([*subject["missing_fields"], *event["missing_fields"]]))
    if conflicts:
        readiness = "conflict"
    elif missing:
        readiness = "needs_clarification"
    else:
        readiness = "ready_for_04b_candidate_expansion"
    return {
        "schema_version": USE_PROTOCOL_SCHEMA,
        "rule_version": USE_PROTOCOL_RULESET,
        "source_state": current_source_state(),
        "consultation": inquiry.subject.consultation,
        "subject": {
            "querent": inquiry.subject.querent,
            "event_subject": inquiry.subject.event_subject,
            "relationship_text_evidence_only": inquiry.subject.relationship,
            **subject,
        },
        "scene": {
            "scene": scene,
            "rule_card_id": rule["rule_card_id"],
            "basis": rule["basis"],
            "allowed_event_focus": list(rule["allowed_event_focus"]),
            **event,
        },
        "readiness": readiness,
        "missing_fields": missing,
        "conflicts": conflicts,
        "selection_boundary": {
            "concrete_line_selected": False,
            "candidate_source_order_applied": False,
            "effectiveness_evaluated": False,
            "timing_generated": False,
            "next_task": "Y-AGENT-04B",
        },
    }
