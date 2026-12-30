"""Versioned contract for audited Liuyao month/day and basic line facts."""

from __future__ import annotations

import json
from copy import deepcopy
from importlib.resources import files
from liuyao.assets import asset
from typing import Any, cast

from .liuyao_basic_relations import BASIC_RELATIONS_RULESET, BASIC_RELATIONS_SCHEMA
from .liuyao_source_policy import current_source_state, load_source_policy

CONTRACT_SCHEMA = "liuyao_basic_relations_contract_v1"
CONTRACT_ID = "liuyao_basic_relations_facts_v1"


class BasicRelationsContractError(ValueError):
    """Raised when the packaged basic-relations contract is inconsistent."""


def validate_basic_relations_contract(contract: dict[str, Any]) -> None:
    if contract.get("schema_version") != CONTRACT_SCHEMA:
        raise BasicRelationsContractError("unknown basic-relations contract schema")
    if contract.get("contract_id") != CONTRACT_ID or contract.get("system") != "liuyao":
        raise BasicRelationsContractError("basic-relations contract identity mismatch")
    if contract.get("fact_schema") != BASIC_RELATIONS_SCHEMA:
        raise BasicRelationsContractError("basic-relations fact schema mismatch")
    if contract.get("rule_version") != BASIC_RELATIONS_RULESET:
        raise BasicRelationsContractError("basic-relations ruleset mismatch")
    if contract.get("returned_paths") != ["基础关系事实"]:
        raise BasicRelationsContractError("basic-relations returned paths mismatch")
    calendar = contract.get("calendar_boundary")
    if not isinstance(calendar, dict):
        raise BasicRelationsContractError("basic-relations calendar boundary missing")
    if calendar.get("timezone") != "UTC+8" or calendar.get("supported_years") != [1900, 2100]:
        raise BasicRelationsContractError("basic-relations calendar domain mismatch")
    if calendar.get("day_rollover") != "23:00_start_of_next_sexagenary_day":
        raise BasicRelationsContractError("basic-relations day rollover mismatch")
    required_groups = {
        "month_command",
        "day_command",
        "five_state_strength",
        "moving_static_generation_control",
        "day_clash_and_break",
        "month_break",
        "ten_xun_void",
        "out_of_void_boundary_candidate",
        "fill_branch_candidate",
    }
    if set(contract.get("fact_groups", [])) != required_groups:
        raise BasicRelationsContractError("basic-relations fact inventory mismatch")
    source_ids = {item["source_id"] for item in load_source_policy()["sources"]}
    evidence = contract.get("evidence")
    if not isinstance(evidence, list) or len(evidence) < 4:
        raise BasicRelationsContractError("basic-relations evidence is incomplete")
    for item in evidence:
        if not isinstance(item, dict) or not item.get("id") or not item.get("locator"):
            raise BasicRelationsContractError("invalid basic-relations evidence")
        if item.get("kind") == "source_policy" and item["id"] not in source_ids:
            raise BasicRelationsContractError("unknown basic-relations policy source")
    if contract.get("source_state") != current_source_state():
        raise BasicRelationsContractError("source freeze state must remain pending")
    boundaries = contract.get("consumer_boundaries")
    if not isinstance(boundaries, list) or len(boundaries) < 3 or not all(boundaries):
        raise BasicRelationsContractError("basic-relations consumer boundaries missing")


def load_basic_relations_contract() -> dict[str, Any]:
    path = asset(files("xuanshu_mcp").joinpath("data/liuyao_basic_relations_contract_v2.json"))
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise BasicRelationsContractError("basic-relations contract root must be an object")
    contract = cast(dict[str, Any], raw)
    validate_basic_relations_contract(contract)
    return contract


def basic_relations_scope_contract() -> dict[str, Any]:
    return deepcopy(load_basic_relations_contract())
