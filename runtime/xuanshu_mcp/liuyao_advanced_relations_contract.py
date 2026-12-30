"""Versioned contract for the Y-AGENT-03C advanced relation graph."""

from __future__ import annotations

import json
from copy import deepcopy
from importlib.resources import files
from liuyao.assets import asset
from typing import Any, cast

from .liuyao_advanced_relations import ADVANCED_RELATIONS_RULESET, ADVANCED_RELATIONS_SCHEMA
from .liuyao_source_policy import current_source_state, load_source_policy

CONTRACT_SCHEMA = "liuyao_advanced_relations_contract_v1"
CONTRACT_ID = "liuyao_advanced_relation_graph_v1"


class AdvancedRelationsContractError(ValueError):
    """Raised when the packaged advanced-relations contract is inconsistent."""


def validate_advanced_relations_contract(contract: dict[str, Any]) -> None:
    if contract.get("schema_version") != CONTRACT_SCHEMA:
        raise AdvancedRelationsContractError("unknown advanced-relations contract schema")
    if contract.get("contract_id") != CONTRACT_ID or contract.get("system") != "liuyao":
        raise AdvancedRelationsContractError("advanced-relations contract identity mismatch")
    if contract.get("fact_schema") != ADVANCED_RELATIONS_SCHEMA:
        raise AdvancedRelationsContractError("advanced-relations fact schema mismatch")
    if contract.get("rule_version") != ADVANCED_RELATIONS_RULESET:
        raise AdvancedRelationsContractError("advanced-relations ruleset mismatch")
    if contract.get("returned_paths") != ["高级关系事实"]:
        raise AdvancedRelationsContractError("advanced-relations returned paths mismatch")
    required_groups = {
        "advance_retreat_and_moving_change",
        "flying_hidden",
        "harmony_clash_punishment_harm",
        "binding_and_opening_candidates",
        "three_harmony",
        "repetition_and_opposition",
        "tomb_and_absolute",
    }
    if set(contract.get("fact_groups", [])) != required_groups:
        raise AdvancedRelationsContractError("advanced-relations fact inventory mismatch")
    if contract.get("decision_layers") != ["condition", "qualification", "order"]:
        raise AdvancedRelationsContractError("advanced-relations decision layers mismatch")
    policy = contract.get("unresolved_policy")
    if not isinstance(policy, dict) or policy != {
        "value": "unresolved",
        "preserve_conflicts": True,
        "forbid_scores": True,
        "forbid_majority_vote": True,
    }:
        raise AdvancedRelationsContractError("advanced-relations unresolved policy mismatch")
    if contract.get("source_state") != current_source_state():
        raise AdvancedRelationsContractError("source freeze state must remain pending")
    source_ids = {item["source_id"] for item in load_source_policy()["sources"]}
    evidence = contract.get("evidence")
    if not isinstance(evidence, list) or len(evidence) < 4:
        raise AdvancedRelationsContractError("advanced-relations evidence is incomplete")
    for item in evidence:
        if not isinstance(item, dict) or not item.get("id") or not item.get("locator"):
            raise AdvancedRelationsContractError("invalid advanced-relations evidence")
        if item.get("kind") == "source_policy" and item["id"] not in source_ids:
            raise AdvancedRelationsContractError("unknown advanced-relations policy source")
    boundaries = contract.get("consumer_boundaries")
    if not isinstance(boundaries, list) or len(boundaries) < 4 or not all(boundaries):
        raise AdvancedRelationsContractError("advanced-relations consumer boundaries missing")


def load_advanced_relations_contract() -> dict[str, Any]:
    path = asset(files("xuanshu_mcp").joinpath("data/liuyao_advanced_relations_contract_v2.json"))
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise AdvancedRelationsContractError("advanced-relations contract root must be an object")
    contract = cast(dict[str, Any], raw)
    validate_advanced_relations_contract(contract)
    return contract


def advanced_relations_scope_contract() -> dict[str, Any]:
    return deepcopy(load_advanced_relations_contract())
