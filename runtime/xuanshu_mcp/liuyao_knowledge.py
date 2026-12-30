"""Versioned Liuyao rule cards and deterministic local retrieval."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from importlib.resources import files
from liuyao.assets import asset
from typing import Any, cast
from urllib.parse import unquote

from .liuyao_source_policy import current_source_state, load_source_policy

CATALOG_SCHEMA = "liuyao_knowledge_catalog_v1"
SEARCH_SCHEMA = "liuyao_knowledge_search_result_v1"
KNOWLEDGE_VERSION = "liuyao-knowledge-2026-09-20.1"
DOMAINS = {
    "governance",
    "chart",
    "change",
    "relations",
    "use_selection",
    "strength_chain",
    "timing",
}
SCENES = {
    "job_application",
    "task_completion",
    "payment_trade",
    "relationship_communication",
    "lost_item",
    "travel",
}
SOURCE_LAYERS = {
    "candidate_primary_facsimile",
    "collation_witness",
    "transcription",
    "comparator",
    "implementation_comparator",
    "discovery_search",
}


class LiuyaoKnowledgeError(ValueError):
    """Raised when catalog data or a retrieval request violates 04E."""


def _resource(name: str) -> Any:
    return asset(files("xuanshu_mcp").joinpath(f"data/{name}"))


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _canonical_hash(value: Any) -> str:
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return _sha256_bytes(payload)


def load_liuyao_knowledge_catalog() -> dict[str, Any]:
    raw = _resource("liuyao_knowledge_catalog_v3.json").read_bytes()
    value: object = json.loads(raw.decode("utf-8"))
    if not isinstance(value, dict):
        raise LiuyaoKnowledgeError("Liuyao knowledge catalog root must be an object")
    catalog = cast(dict[str, Any], value)
    validate_liuyao_knowledge_catalog(catalog)
    return catalog


def validate_liuyao_knowledge_catalog(catalog: Mapping[str, Any]) -> None:
    if catalog.get("schema_version") != CATALOG_SCHEMA:
        raise LiuyaoKnowledgeError("unknown Liuyao knowledge catalog schema")
    if catalog.get("knowledge_version") != KNOWLEDGE_VERSION:
        raise LiuyaoKnowledgeError("Liuyao knowledge version drift")
    if catalog.get("source_state") != current_source_state():
        raise LiuyaoKnowledgeError("Liuyao source state must match the signed source policy")

    retrieval = catalog.get("retrieval_contract")
    if not isinstance(retrieval, Mapping):
        raise LiuyaoKnowledgeError("Liuyao retrieval contract is missing")
    expected_retrieval = {
        "mode": "literal_all_tokens_plus_exact_structured_filters",
        "semantic_ranking": False,
        "mandatory_before_answer": False,
        "model_may_invent_missing_rules": False,
        "external_organization_knowledge_connected": False,
    }
    if any(retrieval.get(key) != value for key, value in expected_retrieval.items()):
        raise LiuyaoKnowledgeError("Liuyao retrieval policy drift")

    policy = load_source_policy()
    source_ids = {item["source_id"] for item in policy["sources"]}
    layer_ids = {item["layer_id"] for item in policy["authorship_layers"]}
    conflict_ids = {item["conflict_id"] for item in policy["conflicts"]}
    conflict_status = {
        item["conflict_id"]: item["status"] for item in policy["conflicts"]
    }

    layers = catalog.get("source_layers")
    if not isinstance(layers, list) or {item.get("layer") for item in layers} != SOURCE_LAYERS:
        raise LiuyaoKnowledgeError("Liuyao source layer inventory is incomplete")
    if len(layers) != len(SOURCE_LAYERS):
        raise LiuyaoKnowledgeError("Liuyao source layers must be unique")
    assigned_sources: list[str] = []
    for layer in layers:
        ids = layer.get("source_ids")
        if not isinstance(ids, list) or not set(ids) <= source_ids:
            raise LiuyaoKnowledgeError("Liuyao source layer references an unknown source")
        assigned_sources.extend(ids)
    if set(assigned_sources) != source_ids or len(assigned_sources) != len(source_ids):
        raise LiuyaoKnowledgeError("each Liuyao source must have exactly one source layer")

    manifest = catalog.get("resource_manifest")
    if not isinstance(manifest, list) or len(manifest) != 9:
        raise LiuyaoKnowledgeError("Liuyao knowledge resource manifest is incomplete")
    resource_names = [item.get("resource") for item in manifest]
    if None in resource_names or len(resource_names) != len(set(resource_names)):
        raise LiuyaoKnowledgeError("Liuyao knowledge resources must be unique")
    for item in manifest:
        resource_name = str(item["resource"])
        try:
            actual = _sha256_bytes(_resource(resource_name).read_bytes())
        except FileNotFoundError as exc:
            raise LiuyaoKnowledgeError(
                f"missing Liuyao knowledge resource: {resource_name}"
            ) from exc
        if actual != item.get("sha256"):
            raise LiuyaoKnowledgeError(
                f"Liuyao knowledge resource hash mismatch: {resource_name}"
            )

    disabled = catalog.get("disabled_items")
    if not isinstance(disabled, list) or len(disabled) < 8:
        raise LiuyaoKnowledgeError("Liuyao disabled-item register is incomplete")
    disabled_ids = [item.get("disabled_item_id") for item in disabled]
    if None in disabled_ids or len(disabled_ids) != len(set(disabled_ids)):
        raise LiuyaoKnowledgeError("Liuyao disabled-item ids must be unique")
    for item in disabled:
        if not item.get("reason") or not item.get("re_enable_gate"):
            raise LiuyaoKnowledgeError("disabled item lacks reason or re-enable gate")

    cards = catalog.get("rule_cards")
    if not isinstance(cards, list) or len(cards) != 13:
        raise LiuyaoKnowledgeError("Liuyao rule-card inventory is incomplete")
    required = set(policy["rule_card_contract"]["required_fields"]) | {
        "domain",
        "rulesets",
        "fields",
        "conflicts",
        "disabled_items",
        "authority_status",
    }
    allowed_statuses = set(policy["rule_card_contract"]["allowed_statuses"])
    rule_ids = [item.get("rule_id") for item in cards]
    if None in rule_ids or len(rule_ids) != len(set(rule_ids)):
        raise LiuyaoKnowledgeError("Liuyao rule ids must be non-empty and unique")
    for card in cards:
        if not required <= set(card):
            raise LiuyaoKnowledgeError(
                f"incomplete Liuyao rule card: {card.get('rule_id')}"
            )
        if card["domain"] not in DOMAINS:
            raise LiuyaoKnowledgeError("Liuyao rule card domain drift")
        if card["status"] not in allowed_statuses:
            raise LiuyaoKnowledgeError("Liuyao rule card status drift")
        if not set(card["scenes"]) <= SCENES:
            raise LiuyaoKnowledgeError("Liuyao rule card scene drift")
        if not set(card["source_id"]) <= source_ids:
            raise LiuyaoKnowledgeError("Liuyao rule card references an unknown source")
        if card["authorship_layer"] not in layer_ids:
            raise LiuyaoKnowledgeError("Liuyao rule card authorship layer drift")
        if not set(card["conflicts"]) <= conflict_ids:
            raise LiuyaoKnowledgeError("Liuyao rule card references an unknown conflict")
        if not set(card["disabled_items"]) <= set(disabled_ids):
            raise LiuyaoKnowledgeError("Liuyao rule card references an unknown disabled item")
        if not card["positive_examples"] or not card["counterexamples"]:
            raise LiuyaoKnowledgeError("Liuyao rule card lacks positive/counterexample")
        unresolved = {
            conflict
            for conflict in card["conflicts"]
            if conflict_status[conflict] != "policy_resolved"
        }
        if unresolved and card["status"] == "enabled":
            raise LiuyaoKnowledgeError("disputed Liuyao rule card cannot be enabled")
        if card["status"] == "enabled" and card["authority_status"] != (
            "mechanical_fact_accepted_not_primary_freeze"
        ):
            raise LiuyaoKnowledgeError("enabled card must remain a mechanical fact")


def _source_layers(catalog: Mapping[str, Any]) -> dict[str, str]:
    return {
        source_id: str(layer["layer"])
        for layer in catalog["source_layers"]
        for source_id in layer["source_ids"]
    }


def _matches_tokens(value: object, tokens: list[str]) -> bool:
    haystack = unquote(json.dumps(value, ensure_ascii=False)).casefold()
    return all(token in haystack for token in tokens)


def liuyao_knowledge_snapshot(
    knowledge_version: str = KNOWLEDGE_VERSION,
) -> dict[str, Any]:
    """Return immutable identifiers that a saved report must retain."""

    if knowledge_version != KNOWLEDGE_VERSION:
        raise LiuyaoKnowledgeError(
            f"unknown Liuyao knowledge version: {knowledge_version}"
        )
    catalog_resource = _resource("liuyao_knowledge_catalog_v3.json")
    catalog = load_liuyao_knowledge_catalog()
    manifest = catalog["resource_manifest"]
    source_policy = next(
        item for item in manifest if item["resource"] == "liuyao_source_policy_v2.json"
    )
    return {
        "knowledge_version": KNOWLEDGE_VERSION,
        "catalog_schema": CATALOG_SCHEMA,
        "catalog_sha256": _sha256_bytes(catalog_resource.read_bytes()),
        "source_policy_version": "liuyao_source_policy_v1",
        "source_policy_sha256": source_policy["sha256"],
        "resource_manifest_sha256": _canonical_hash(manifest),
    }


def validate_liuyao_knowledge_binding(binding: Mapping[str, Any]) -> dict[str, Any]:
    """Reject silent upgrade when replaying a report's knowledge binding."""

    version = binding.get("knowledge_version")
    if not isinstance(version, str):
        raise LiuyaoKnowledgeError("report knowledge binding lacks knowledge_version")
    expected = liuyao_knowledge_snapshot(version)
    if dict(binding) != expected:
        raise LiuyaoKnowledgeError("report knowledge binding does not match its snapshot")
    return expected


def search_liuyao_knowledge(
    query: str = "",
    *,
    domain: str | None = None,
    scene: str | None = None,
    ruleset: str | None = None,
    field: str | None = None,
    rule_id: str | None = None,
    source_id: str | None = None,
    source_layer: str | None = None,
    conflict_status: str | None = None,
    rule_status: str | None = None,
    disabled_item_id: str | None = None,
    knowledge_version: str = KNOWLEDGE_VERSION,
) -> dict[str, Any]:
    """Search packaged evidence with literal tokens and exact filters."""

    if len(query) > 500:
        raise LiuyaoKnowledgeError("Liuyao knowledge query cannot exceed 500 characters")
    if domain is not None and domain not in DOMAINS:
        raise LiuyaoKnowledgeError("unknown Liuyao knowledge domain")
    if scene is not None and scene not in SCENES:
        raise LiuyaoKnowledgeError("unknown Liuyao scene")
    if source_layer is not None and source_layer not in SOURCE_LAYERS:
        raise LiuyaoKnowledgeError("unknown Liuyao source layer")

    catalog = load_liuyao_knowledge_catalog()
    policy = load_source_policy()
    snapshot = liuyao_knowledge_snapshot(knowledge_version)
    layer_by_source = _source_layers(catalog)
    cards = catalog["rule_cards"]
    all_rule_ids = {item["rule_id"] for item in cards}
    all_rulesets = {value for item in cards for value in item["rulesets"]}
    all_fields = {value for item in cards for value in item["fields"]}
    all_source_ids = {item["source_id"] for item in policy["sources"]}
    all_conflict_statuses = {item["status"] for item in policy["conflicts"]}
    all_rule_statuses = set(policy["rule_card_contract"]["allowed_statuses"])
    all_disabled_ids = {
        item["disabled_item_id"] for item in catalog["disabled_items"]
    }
    if rule_id is not None and rule_id not in all_rule_ids:
        raise LiuyaoKnowledgeError(
            "unknown Liuyao knowledge rule id; rule_id only accepts liuyao-kb-* ids "
            "returned by matches.rule_cards, while liuyao-use-* ids belong to the "
            "separate scene protocol; retry with rule_id omitted and a scene/domain filter"
        )
    if ruleset is not None and ruleset not in all_rulesets:
        raise LiuyaoKnowledgeError(
            "unknown Liuyao ruleset; omit it for a broad search, then reuse a ruleset "
            "returned by matches.rule_cards"
        )
    if field is not None and field not in all_fields:
        raise LiuyaoKnowledgeError(
            "unknown Liuyao knowledge field; omit it for a broad search, then reuse a "
            "field returned by matches.rule_cards"
        )
    if source_id is not None and source_id not in all_source_ids:
        raise LiuyaoKnowledgeError(
            "unknown Liuyao source id; omit it for a broad search, then reuse a source_id "
            "returned by matches.sources"
        )
    if conflict_status is not None and conflict_status not in all_conflict_statuses:
        raise LiuyaoKnowledgeError("unknown Liuyao conflict status")
    if rule_status is not None and rule_status not in all_rule_statuses:
        raise LiuyaoKnowledgeError("unknown Liuyao rule-card status")
    if disabled_item_id is not None and disabled_item_id not in all_disabled_ids:
        raise LiuyaoKnowledgeError(
            "unknown Liuyao disabled item; omit it for a broad search, then reuse an id "
            "returned by matches.disabled_items"
        )

    tokens = query.casefold().split()
    rule_cards = [
        item
        for item in cards
        if (domain is None or item["domain"] == domain)
        and (scene is None or scene in item["scenes"])
        and (ruleset is None or ruleset in item["rulesets"])
        and (field is None or field in item["fields"])
        and (rule_id is None or rule_id == item["rule_id"])
        and (source_id is None or source_id in item["source_id"])
        and (rule_status is None or rule_status == item["status"])
        and (
            disabled_item_id is None
            or disabled_item_id in item["disabled_items"]
        )
        and _matches_tokens(item, tokens)
    ]
    related_source_ids = {
        item_source for item in rule_cards for item_source in item["source_id"]
    }
    restrict_sources = any(
        value is not None
        for value in (domain, scene, ruleset, field, rule_id, rule_status)
    )
    sources = []
    for source in policy["sources"]:
        enriched = dict(source) | {"source_layer": layer_by_source[source["source_id"]]}
        if source_id is not None and source["source_id"] != source_id:
            continue
        if source_layer is not None and enriched["source_layer"] != source_layer:
            continue
        if restrict_sources and source["source_id"] not in related_source_ids:
            continue
        if _matches_tokens(enriched, tokens):
            sources.append(enriched)

    related_conflicts = {
        conflict for item in rule_cards for conflict in item["conflicts"]
    }
    restrict_conflicts = any(
        value is not None
        for value in (domain, scene, ruleset, field, rule_id, source_id, rule_status)
    )
    conflicts = [
        item
        for item in policy["conflicts"]
        if (conflict_status is None or item["status"] == conflict_status)
        and (not restrict_conflicts or item["conflict_id"] in related_conflicts)
        and _matches_tokens(item, tokens)
    ]
    disabled_items = [
        item
        for item in catalog["disabled_items"]
        if (
            disabled_item_id is None
            or item["disabled_item_id"] == disabled_item_id
        )
        and _matches_tokens(item, tokens)
    ]
    source_layers = [
        item
        for item in catalog["source_layers"]
        if (source_layer is None or item["layer"] == source_layer)
        and _matches_tokens(item, tokens)
    ]
    matches = {
        "rule_cards": rule_cards,
        "sources": sources,
        "conflicts": conflicts,
        "disabled_items": disabled_items,
        "source_layers": source_layers,
    }
    return {
        "schema_version": SEARCH_SCHEMA,
        "status": "matched" if any(matches.values()) else "no_match",
        "retrieval": catalog["retrieval_contract"]["mode"],
        "query": query,
        "filters": {
            "domain": domain,
            "scene": scene,
            "ruleset": ruleset,
            "field": field,
            "rule_id": rule_id,
            "source_id": source_id,
            "source_layer": source_layer,
            "conflict_status": conflict_status,
            "rule_status": rule_status,
            "disabled_item_id": disabled_item_id,
        },
        "snapshot": snapshot,
        "authority_status": policy["freeze"]["status"],
        "matches": matches,
        "counts": {key: len(value) for key, value in matches.items()},
        "warnings": [
            "检索命中不等于规则成立或主底本已签收；必须继续检查规则状态、来源层、例外和冲突。",
            "无命中时只能返回no_match，不得由模型凭常识补写主法规则。",
            "当前只检索随包版本化资源，未连接组织级外部知识库。",
        ],
    }
