"""Versioned field contract for stable and pending Liuyao chart facts."""

from __future__ import annotations

import json
from copy import deepcopy
from importlib.resources import files
from liuyao.assets import asset
from typing import Any, cast

from .liuyao_advanced_relations_contract import advanced_relations_scope_contract
from .liuyao_basic_relations_contract import basic_relations_scope_contract
from .liuyao_change_contract import change_scope_contract
from .liuyao_source_policy import POLICY_SCHEMA, load_source_policy

CONTRACT_SCHEMA = "liuyao_chart_contract_v2"
CORE_CONTRACT_ID = "liuyao_stable_chart_facts_v2"


class ChartContractError(ValueError):
    """Raised when the packaged Liuyao chart contract is inconsistent."""


def load_chart_contract() -> dict[str, Any]:
    path = asset(files("xuanshu_mcp").joinpath("data/liuyao_chart_contract_v2.json"))
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ChartContractError("chart contract root must be an object")
    contract = cast(dict[str, Any], raw)
    validate_chart_contract(contract)
    return contract


def validate_chart_contract(contract: dict[str, Any]) -> None:
    if contract.get("schema_version") != CONTRACT_SCHEMA:
        raise ChartContractError("unknown chart contract schema")
    if contract.get("system") != "liuyao" or contract.get("contract_id") != CORE_CONTRACT_ID:
        raise ChartContractError("chart contract identity mismatch")
    if contract.get("source_policy_schema") != POLICY_SCHEMA:
        raise ChartContractError("chart contract source policy mismatch")

    convention = contract.get("line_convention")
    if not isinstance(convention, dict):
        raise ChartContractError("line convention is missing")
    if convention.get("order") != "bottom_to_top" or convention.get("positions") != list(
        range(1, 7)
    ):
        raise ChartContractError("line convention must be bottom-to-top positions 1-6")
    if convention.get("moving_values") != [6, 9] or convention.get("stable_values") != [7, 8]:
        raise ChartContractError("line value convention is invalid")

    stabilities = set(contract.get("allowed_stabilities", []))
    availabilities = set(contract.get("allowed_availability", []))
    fields = contract.get("field_contracts")
    if not isinstance(fields, list) or not fields:
        raise ChartContractError("field contract inventory is empty")

    source_policy = load_source_policy()
    source_ids = {source["source_id"] for source in source_policy["sources"]}
    field_ids: set[str] = set()
    paths: set[str] = set()
    for item in fields:
        if not isinstance(item, dict) or not item.get("field_id"):
            raise ChartContractError("field contract must be an object with an id")
        field_id = str(item["field_id"])
        if field_id in field_ids:
            raise ChartContractError(f"duplicate field id: {field_id}")
        field_ids.add(field_id)
        item_paths = item.get("paths")
        if not isinstance(item_paths, list) or not item_paths:
            raise ChartContractError(f"field paths are missing: {field_id}")
        for path in item_paths:
            if not isinstance(path, str) or not path or path in paths:
                raise ChartContractError(f"invalid or duplicate chart path: {path}")
            paths.add(path)
        if item.get("stability") not in stabilities:
            raise ChartContractError(f"invalid stability: {field_id}")
        if item.get("availability") not in availabilities:
            raise ChartContractError(f"invalid availability: {field_id}")
        for required in (
            "rule_version",
            "missing_semantics",
            "conflict_state",
            "consumer_boundary",
        ):
            if not item.get(required):
                raise ChartContractError(f"missing {required}: {field_id}")
        refs = item.get("source_refs")
        if not isinstance(refs, list) or not refs:
            raise ChartContractError(f"source references are missing: {field_id}")
        for ref in refs:
            if not isinstance(ref, dict) or not ref.get("id") or not ref.get("locator"):
                raise ChartContractError(f"invalid source reference: {field_id}")
            if ref.get("kind") == "source_policy" and ref["id"] not in source_ids:
                raise ChartContractError(f"unknown policy source: {field_id}")

    required_ids = {
        "calendar_pillars",
        "raw_lines",
        "moving_lines",
        "hexagram_names",
        "upper_lower_trigrams",
        "palace",
        "palace_sequence",
        "najia",
        "stem_branch_element",
        "six_relatives",
        "six_spirits",
        "shi_ying",
        "hidden_spirits",
        "xunkong",
        "line_display_order",
        "mutual_hexagram",
        "static_plate",
    }
    if field_ids != required_ids:
        raise ChartContractError("field inventory does not match the 02B target")

    for item in fields:
        stable = str(item["stability"]).startswith("stable")
        returned = item["availability"] == "returned_core"
        if stable != returned:
            raise ChartContractError(
                f"stable fields must be returned and pending fields omitted: {item['field_id']}"
            )


def core_scope_contract() -> dict[str, Any]:
    """Return a detached response summary without exposing mutable package state."""

    contract = load_chart_contract()
    stable = [
        item["field_id"]
        for item in contract["field_contracts"]
        if str(item["stability"]).startswith("stable")
    ]
    pending = [
        {
            "field_id": item["field_id"],
            "stability": item["stability"],
            "missing_semantics": item["missing_semantics"],
            "conflict_state": item["conflict_state"],
        }
        for item in contract["field_contracts"]
        if not str(item["stability"]).startswith("stable")
    ]
    return deepcopy(
        {
            "id": "liuyao_manual_layout_beta_v1",
            "classification": "audited_layout_core",
            "publication_status": "beta_candidate",
            "supported_mode": "manual",
            "supported_calendar": "1900-2100, UTC+8",
            "calendar_evidence": (
                "HKO published minutes (2024-2028); pinned sxtwl calculation otherwise"
            ),
            "included": [
                "爻值",
                "动爻",
                "本卦/之卦纳甲",
                "本变逐爻对应",
                "日月与基础关系事实",
                "高级关系条件图",
                "宫属",
                "世应",
                "本宫六亲",
                "伏神候选",
            ],
            "excluded": [
                "上游卦辞",
                "身爻",
                "星宿",
                "用神裁决",
                "候选应期",
                "吉凶判断",
            ],
            "chart_contract": {
                "schema_version": contract["schema_version"],
                "contract_id": contract["contract_id"],
                "status": contract["status"],
                "source_policy_schema": contract["source_policy_schema"],
                "line_convention": contract["line_convention"],
                "absence_semantics": contract["absence_semantics"],
                "stable_field_ids": stable,
                "pending_fields": pending,
            },
            "change_contract": change_scope_contract(),
            "basic_relations_contract": basic_relations_scope_contract(),
            "advanced_relations_contract": advanced_relations_scope_contract(),
        }
    )
