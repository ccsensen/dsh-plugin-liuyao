"""Auditable source-layer policy for the Liuyao professional workflow."""

from __future__ import annotations

import json
from importlib.resources import files
from liuyao.assets import asset
from typing import Any, cast

POLICY_SCHEMA = "liuyao_source_policy_v1"
FREEZE_STATUSES = {"pending_owner_freeze", "frozen", "superseded"}
SOURCE_ROLES = {
    "candidate_primary_facsimile",
    "collation_witness",
    "transcription",
    "comparator",
    "implementation_comparator",
}


class SourcePolicyError(ValueError):
    """Raised when source governance data violates the frozen contract."""


def load_source_policy() -> dict[str, Any]:
    path = asset(files("xuanshu_mcp").joinpath("data/liuyao_source_policy_v2.json"))
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise SourcePolicyError("source policy root must be an object")
    policy = cast(dict[str, Any], raw)
    validate_source_policy(policy)
    return policy


def current_source_state() -> str:
    """Live authority state, owned by the source policy so it cannot go stale."""

    return str(load_source_policy()["freeze"]["status"])


def validate_source_policy(policy: dict[str, Any]) -> None:
    if policy.get("schema_version") != POLICY_SCHEMA:
        raise SourcePolicyError("unknown source policy schema")
    if policy.get("system") != "liuyao":
        raise SourcePolicyError("source policy belongs to another system")

    freeze = policy.get("freeze")
    if not isinstance(freeze, dict) or freeze.get("status") not in FREEZE_STATUSES:
        raise SourcePolicyError("invalid freeze status")
    if freeze["status"] == "frozen":
        if not freeze.get("active_primary_source_id") or not freeze.get("owner_signoff"):
            raise SourcePolicyError("frozen policy requires primary source and owner signoff")
    elif freeze.get("active_primary_source_id") is not None:
        raise SourcePolicyError("non-frozen policy cannot expose an active primary source")

    sources = policy.get("sources")
    if not isinstance(sources, list) or not sources:
        raise SourcePolicyError("source catalog is empty")
    source_ids = {source.get("source_id") for source in sources}
    if None in source_ids or len(source_ids) != len(sources):
        raise SourcePolicyError("source ids must be non-empty and unique")
    for source in sources:
        if source.get("role") not in SOURCE_ROLES:
            raise SourcePolicyError(f"invalid source role: {source.get('source_id')}")
        for field in (
            "title",
            "work",
            "authors",
            "edition",
            "url",
            "permanent_locator",
            "license_status",
            "redistribution_policy",
        ):
            if not source.get(field):
                raise SourcePolicyError(f"missing {field}: {source.get('source_id')}")

    proposed = freeze.get("proposed_primary_source_id")
    if proposed not in source_ids:
        raise SourcePolicyError("proposed primary source is not catalogued")
    if any(witness not in source_ids for witness in freeze.get("required_witness_ids", [])):
        raise SourcePolicyError("required witness is not catalogued")

    layers = policy.get("authorship_layers")
    if not isinstance(layers, list) or not layers:
        raise SourcePolicyError("authorship layers are missing")
    layer_ids = {layer.get("layer_id") for layer in layers}
    if None in layer_ids or len(layer_ids) != len(layers):
        raise SourcePolicyError("authorship layer ids must be non-empty and unique")
    for layer in layers:
        if layer.get("classical_attribution_allowed") is False and not layer.get(
            "required_attribution"
        ):
            raise SourcePolicyError("modern layers require explicit attribution")

    conflicts = policy.get("conflicts")
    if not isinstance(conflicts, list) or not conflicts:
        raise SourcePolicyError("conflict register is empty")
    conflict_ids = {conflict.get("conflict_id") for conflict in conflicts}
    if None in conflict_ids or len(conflict_ids) != len(conflicts):
        raise SourcePolicyError("conflict ids must be non-empty and unique")
    for conflict in conflicts:
        if not conflict.get("decision") or not conflict.get("variants"):
            raise SourcePolicyError("conflict requires variants and explicit decision")
        for variant in conflict["variants"]:
            if variant.get("source_id") not in source_ids or not variant.get("locator"):
                raise SourcePolicyError("conflict variant has an unknown source or no locator")

    contract = policy.get("rule_card_contract")
    required = set(contract.get("required_fields", [])) if isinstance(contract, dict) else set()
    mandatory = {
        "rule_id",
        "title",
        "source_id",
        "source_locator",
        "authorship_layer",
        "modern_paraphrase",
        "inputs",
        "predicate",
        "outputs",
        "scenes",
        "exceptions",
        "invalidation_conditions",
        "positive_examples",
        "counterexamples",
        "status",
        "version",
    }
    if not mandatory <= required:
        raise SourcePolicyError("rule-card contract omits mandatory audit fields")


def source_by_id(source_id: str) -> dict[str, Any]:
    policy = load_source_policy()
    for source in policy["sources"]:
        if source["source_id"] == source_id:
            return cast(dict[str, Any], source)
    raise SourcePolicyError(f"unknown source: {source_id}")


def conflict_by_id(conflict_id: str) -> dict[str, Any]:
    policy = load_source_policy()
    for conflict in policy["conflicts"]:
        if conflict["conflict_id"] == conflict_id:
            return cast(dict[str, Any], conflict)
    raise SourcePolicyError(f"unknown conflict: {conflict_id}")
