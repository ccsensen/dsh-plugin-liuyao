"""Stateless Liuyao analysis projections."""
from __future__ import annotations
from typing import Any
from .liuyao_professional_context import ProfessionalTimingInquiry, ProfessionalUseInquiry
from .liuyao_question_models import Inquiry
from .liuyao_strength_chain import evaluate_strength_chain
from .liuyao_timing_candidates import generate_timing_candidates
from .liuyao_use_candidates import expand_use_candidates
from .liuyao_use_protocol import UseProtocolContext, resolve_use_protocol

def hexagram_from_chart(chart: dict[str, Any]) -> dict[str, Any]:
    """Project the stable hexagram view from an already validated chart."""

    return {
        "primary": chart.get("本卦"),
        "changed": chart.get("之卦"),
        "display": chart.get("静态卦盘"),
        "change_correspondence": chart.get("动变对应"),
        "mutual_observation": chart.get("互卦"),
        "capability_contract": chart.get("能力契约"),
    }

def line_relations_from_chart(chart: dict[str, Any]) -> dict[str, Any]:
    """Project audited relation facts without loading a cast store."""

    return {
        "basic": chart.get("基础关系事实"),
        "advanced": chart.get("高级关系事实"),
    }

def use_chain_from_chart(
    chart: dict[str, Any],
    inquiry: Inquiry | ProfessionalUseInquiry,
    use_context: UseProtocolContext,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run the shared 04A/04B chain directly against a supplied chart value."""

    protocol = resolve_use_protocol(inquiry, use_context)
    return protocol, expand_use_candidates(chart, protocol)

def use_candidates_from_chart(
    chart: dict[str, Any],
    inquiry: Inquiry | ProfessionalUseInquiry,
    use_context: UseProtocolContext,
) -> dict[str, Any]:
    protocol, candidates = use_chain_from_chart(chart, inquiry, use_context)
    return {"protocol": protocol, "candidates": candidates}

def _strength_scope_summary(strength: dict[str, Any]) -> dict[str, Any]:
    """Put a compact, scope-safe map before the potentially large audit detail."""

    summary: dict[str, Any] = {
        "scope_isolation": (
            "subject与event独立；身份、事实、资格和路径不得跨scope拼接"
        ),
        "subject": [],
        "event": [],
    }
    for scope in ("subject", "event"):
        for item in strength.get(scope) or []:
            if not isinstance(item, dict):
                continue
            targets = []
            analysis = item.get("analysis")
            if isinstance(analysis, dict):
                for target in analysis.get("目标") or []:
                    if not isinstance(target, dict):
                        continue
                    role_facts = {}
                    for role, profiles in (target.get("角色事实") or {}).items():
                        role_facts[role] = [
                            {
                                "爻位": profile.get("爻位"),
                                "五行": profile.get("五行"),
                                "证据状态": profile.get("证据状态"),
                                "作用状态": (
                                    profile.get("作用资格") or {}
                                ).get("作用状态"),
                            }
                            for profile in profiles
                            if isinstance(profile, dict)
                        ]
                    decision = target.get("生克裁决") or {}
                    targets.append(
                        {
                            "目标六亲": target.get("目标六亲"),
                            "用神爻位": target.get("用神爻位"),
                            "用神五行": target.get("用神五行"),
                            "角色身份": target.get("角色身份"),
                            "角色事实索引": role_facts,
                            "用神根气": (decision.get("用神根气") or {}).get("状态"),
                            "关系链": decision.get("关系链") or [],
                        }
                    )
            summary[scope].append(
                {"scope": scope, "role": item.get("role"), "targets": targets}
            )
    return summary

def strength_factors_from_chain(
    chart: dict[str, Any], protocol: dict[str, Any], candidates: dict[str, Any]
) -> dict[str, Any]:
    """Project 04C from a supplied chart and the shared 04A/04B values."""

    if not isinstance(candidates.get("final_decision"), dict):
        return {
            "status": "not_evaluated",
            "protocol": protocol,
            "candidates": candidates,
            "missing_fields": protocol.get("missing_fields", []),
            "conflicts": protocol.get("conflicts", []),
        }
    strength = evaluate_strength_chain(chart, candidates)
    return {
        "scope_summary": _strength_scope_summary(strength),
        "strength": strength,
        "protocol": protocol,
        "candidates": candidates,
    }

def strength_factors_from_chart(
    chart: dict[str, Any],
    inquiry: Inquiry | ProfessionalUseInquiry,
    use_context: UseProtocolContext,
) -> dict[str, Any]:
    protocol, candidates = use_chain_from_chart(chart, inquiry, use_context)
    return strength_factors_from_chain(chart, protocol, candidates)

def timing_candidates_from_chain(
    chart: dict[str, Any],
    inquiry: Inquiry | ProfessionalTimingInquiry,
    protocol: dict[str, Any],
    candidates: dict[str, Any],
) -> dict[str, Any]:
    """Project 04D from a supplied chart and the shared 04A/04B values."""

    if not isinstance(candidates.get("final_decision"), dict):
        return {
            "status": "not_evaluated",
            "candidates": [],
            "missing_fields": protocol.get("missing_fields", []),
            "conflicts": protocol.get("conflicts", []),
            "timing_candidates_are_predictions": False,
        }
    strength = evaluate_strength_chain(chart, candidates)
    return {
        "timing": generate_timing_candidates(chart, inquiry, candidates, strength),
        "timing_candidates_are_predictions": False,
    }

def timing_candidates_from_chart(
    chart: dict[str, Any],
    inquiry: Inquiry | ProfessionalTimingInquiry,
    use_context: UseProtocolContext,
) -> dict[str, Any]:
    protocol, candidates = use_chain_from_chart(chart, inquiry, use_context)
    return timing_candidates_from_chain(chart, inquiry, protocol, candidates)
