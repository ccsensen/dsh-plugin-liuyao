"""Packaged contract for the independently audited 4096 moving-mask matrix."""

from __future__ import annotations

import json
from copy import deepcopy
from importlib.resources import files
from liuyao.assets import asset
from typing import Any, cast

from .liuyao_change import CHANGE_RULESET, CHANGE_SCHEMA

CONTRACT_SCHEMA = "liuyao_change_contract_v1"
CONTRACT_ID = "liuyao_moving_change_facts_v1"


class ChangeContractError(ValueError):
    """Raised when the packaged moving-change contract is inconsistent."""


def validate_change_contract(contract: dict[str, Any]) -> None:
    if contract.get("schema_version") != CONTRACT_SCHEMA:
        raise ChangeContractError("unknown change contract schema")
    if contract.get("contract_id") != CONTRACT_ID or contract.get("system") != "liuyao":
        raise ChangeContractError("change contract identity mismatch")
    if contract.get("correspondence_schema") != CHANGE_SCHEMA:
        raise ChangeContractError("change correspondence schema mismatch")
    if contract.get("rule_version") != CHANGE_RULESET:
        raise ChangeContractError("change ruleset mismatch")
    line = contract.get("line_convention")
    if not isinstance(line, dict) or line.get("order") != "bottom_to_top":
        raise ChangeContractError("change line order must be bottom-to-top")
    if line.get("positions") != list(range(1, 7)):
        raise ChangeContractError("change positions must be 1-6")
    mask = contract.get("mask_convention")
    if not isinstance(mask, dict) or mask.get("range") != [0, 63]:
        raise ChangeContractError("moving mask range must be 0-63")
    if mask.get("bit_order") != "bit0_is_line1_bottom":
        raise ChangeContractError("moving mask bit order mismatch")
    if contract.get("relative_basis") != "primary_hexagram_palace":
        raise ChangeContractError("changed relative basis must be the primary palace")
    paths = contract.get("returned_paths")
    if paths != ["动变对应"]:
        raise ChangeContractError("change contract returned paths mismatch")
    evidence = contract.get("evidence")
    if not isinstance(evidence, list) or len(evidence) < 2:
        raise ChangeContractError("change contract evidence is incomplete")
    for item in evidence:
        if not isinstance(item, dict) or not item.get("id") or not item.get("locator"):
            raise ChangeContractError("invalid change contract evidence")
    boundaries = contract.get("consumer_boundaries")
    if not isinstance(boundaries, list) or not boundaries or not all(boundaries):
        raise ChangeContractError("change contract consumer boundaries are missing")


def load_change_contract() -> dict[str, Any]:
    path = asset(files("xuanshu_mcp").joinpath("data/liuyao_change_contract_v1.json"))
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ChangeContractError("change contract root must be an object")
    contract = cast(dict[str, Any], raw)
    validate_change_contract(contract)
    return contract


def change_scope_contract() -> dict[str, Any]:
    return deepcopy(load_change_contract())
