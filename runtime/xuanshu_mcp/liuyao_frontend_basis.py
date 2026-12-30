"""Bind a frozen page's evidence to versioned rule cards and verified excerpts."""

from __future__ import annotations

from liuyao.timing_labels import TIMING_EXCERPTS

import hashlib
import json
from functools import lru_cache
from importlib.resources import files
from liuyao.assets import asset
from typing import Any

from .liuyao_frontend_timing import BASIS_LABELS
from .liuyao_frontend_use import field
from .liuyao_knowledge import liuyao_knowledge_snapshot, load_liuyao_knowledge_catalog
from .liuyao_page_content import visible_citations
from .liuyao_source_policy import load_source_policy
from liuyao.assets import reading_copy

_COPY = reading_copy("basis")

BASIS_VERSION = "liuyao_frontend_basis_v1"
TEXT_RESOURCE = "liuyao_frontend_classics_v1.json"

TOPICS = (
    ("use", "用神状态", "用神取法"),
    ("movement", "动爻变化", "动爻判断"),
    ("calendar", "日月作用", "日月旺衰"),
    ("roles", "世应关系", "世应关系"),
    ("changed", "变卦分析", "变卦分析"),
)
STATUS_LABELS = {
    "verified_facsimile": "已核影印本",
    "source_pending": "原文或卷页待核",
    "implementation_only": "实现规则及事实",
}
CONFLICT_LABELS = {
    "resolved_by_primary_witness": "已据影印底本裁定",
    "unresolved_preserve_all_candidates": "仍未决，保留候选",
}
RULE_CARDS = {
    "liuyao_subject_scene_use_protocol_v1": "framing",
    "liuyao_zengshan_buyi_yongshen_selection_v4": "candidate-hierarchy",
    "liuyao_zengshan_buyi_effectiveness_facts_v3": "role-effectiveness",
    "liuyao_zengshan_buyi_role_interactions_v2": "role-effectiveness",
    "liuyao_moving_flip_primary_palace_relatives_v1": "change",
    "liuyao_najia_primary_palace_v2": "chart",
    "liuyao_static_plate_v1": "chart",
    "liuyao-advance-retreat-001": "relations-advanced",
    "liuyao-five-elements-directional-001": "relations-basic",
    "liuyao-month-command-five-state-001": "relations-basic",
    "liuyao-moving-static-generation-control-001": "action-chain",
    "liuyao_zengshan_bounded_timing_candidates_v1": "timing-triggers",
    "timing.observation": "timing-window",
}
CARD_EXCERPTS = {
    "evolution.anchors": ("shi-ying",),
    "event.root": ("root-context",),
    "event.externalSupport": ("use-relation-roles",),
    "liuyao-moving-static-generation-control-001": ("moving-static",),
    "liuyao_moving_flip_primary_palace_relatives_v1": ("moving-change",),
}
ROLE_EXCERPTS = {"官": "use-official", "父": "use-document", "妻": "use-wealth"}


@lru_cache(maxsize=1)
def _assets() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    payload = asset(files("xuanshu_mcp").joinpath("data").joinpath(TEXT_RESOURCE)).read_bytes()
    classics = json.loads(payload)
    catalog = load_liuyao_knowledge_catalog()
    snapshot = liuyao_knowledge_snapshot() | {
        "citation_version": classics["version"],
        "citation_sha256": hashlib.sha256(payload).hexdigest(),
        "citation_presentation_version": 2,
    }
    return classics, catalog, snapshot


def basis_snapshot() -> dict[str, Any]:
    return dict(_assets()[2])


def _words(slot: dict[str, Any], default: str) -> str:
    value = slot.get("value")
    if isinstance(value, dict):
        return str(value.get("display") or value.get("label") or default)
    return str(value or slot.get("reason") or default)


def _refs(*slots: dict[str, Any]) -> list[str]:
    return list(dict.fromkeys(ref for slot in slots for ref in slot.get("evidenceIds", [])))


class _Citations:
    def __init__(self, view: dict[str, Any]) -> None:
        self.view = view
        self.classics, catalog, _ = _assets()
        self.cards = {
            c["rule_id"].removeprefix("liuyao-kb-").removesuffix("-001"): c
            for c in catalog["rule_cards"]
        }
        self.sources = self.classics["sources"]
        self.registry: dict[str, Any] = {}
        self.bindings: dict[str, list[str]] = {}

    def _save(self, key: str, item: dict[str, Any]) -> str:
        cid = f"citation:{key}"
        self.registry.setdefault(cid, {"citationId": cid, "applications": [], **item})
        return cid

    def _classic(self, key: str, entry: dict[str, Any]) -> str:
        source = self.sources[entry["source"]]
        original = entry.get("original")
        status = "verified_facsimile" if original else "source_pending"
        locator = entry.get("page")
        return self._save(key, {
            "title": f"《{source['book']}》 · {entry['entry']}",
            "status": status,
            "statusLabel": STATUS_LABELS[status],
            "kind": entry.get("kind", "classical_context"),
            "original": field(status, original, None if original else entry["reason"]),
            "paraphrase": field("ready", entry["paraphrase"]),
            "metadata": {
                "book": source["book"], "author": entry.get("author", source["author"]),
                "edition": source["edition"], "volume": entry.get("volume"),
                "page": locator, "leaf": entry.get("leaf"), "entry": entry["entry"],
                "source": source["label"], "sourceId": entry["source"],
                "sourceSha256": source.get("sha256"),
                "authoritySourceId": source.get("authoritySourceId"),
                "url": f"{source['pdf']}#page={locator}" if locator else source["url"],
            },
            "scopeNote": entry.get(
                "scopeNote",
                "所列为此版页影所见，标点酌加。" if original else "所列版本供后续核验。",
            ),
        })

    def _implementation(self, ref: str, rule: str, data: dict[str, Any]) -> str:
        suffix = RULE_CARDS.get(ref) or RULE_CARDS.get(rule)
        if ref == "event.protocol":
            fixed = data["facts"].get("scene") in ("job_application", "payment_trade")
            suffix = "fixed-scenes" if fixed else "flexible-scenes"
        card = self.cards.get(suffix or "", {})
        timing = data.get("facts", {}) if ref.startswith("timing.window-") else {}
        applied_name = timing.get("rule")
        basis_label = (
            BASIS_LABELS.get(ref.removeprefix("timing.basis."))
            if ref.startswith("timing.basis.") else None
        )
        title = applied_name or card.get("title") or basis_label or {
            "event.declared_focus": "本题明示的取用理由",
            "subject.declared_focus": "本题明示的主体取用理由",
            "evolution.hexagrams": "冻结卦盘本卦与变卦",
            "timing.conditions": "应期候选及待定条件",
            "timing.observation": "目标日期及有效观察区间",
            "timing.rating": "应期利弊评级条件",
            "timing.rating.month": "进神节月的触发与利弊条件",
            "timing.priority": "日窗与节月的主窗口排序",
            "timing.dualVoid.primary": "本爻出空与同支填实",
            "timing.dualVoid.changed": "变爻同支值日",
            "timing.dualVoid.advanceOrder": "双空化进与日冲的原页对照",
            "timing.dualVoid.policy": "双空化进日窗 · 产品约定",
            "timing.dualVoid.restraint": "忌神克制的作用条件",
        }.get(ref) or (
            (f"{data['facts'].get('policyTitle', '日窗评级')} · 产品约定"
             if data["facts"].get("policyId") else "窗口利弊裁决")
            if ref.startswith("timing.rating.") else
            "候选日条件复核" if ref.startswith("timing.dayReview.") else
            "节月分段复核 · 产品约定" if ref.startswith("timing.monthReview.") else
            data.get("path") or rule
        )
        note = timing.get("source_clause")
        if note:
            explanation = f"规则实现摘述　{note}"
        elif basis_label:
            explanation = data["facts"]["text"]
        elif ref == "event.protocol":
            explanation = data["facts"].get("basis") or card.get("modern_paraphrase")
        elif ref in ("event.declared_focus", "subject.declared_focus"):
            explanation = str(data["facts"])
        elif ref.startswith(("timing.rating", "timing.priority", "timing.dayReview.",
                             "timing.monthReview.")):
            explanation = data["facts"]["reason"] + data["facts"].get("policyScope", "")
        elif ref == "timing.dualVoid.restraint":
            explanation = _COPY["implementation"]
        elif ref.startswith("timing.dualVoid."):
            explanation = data["facts"]["reason"]
        else:
            explanation = card.get("modern_paraphrase")
        qualifier = applied_name or ""
        if rule == "caller_declared" or ref.startswith(("timing.rating", "timing.priority",
                                                        "timing.dayReview.", "timing.monthReview.",
                                                        "timing.dualVoid.")):
            qualifier = ref
        facts = data.get("facts")
        product = ref == "timing.dualVoid.policy" or (
            isinstance(facts, dict) and bool(facts.get("policyId"))
        )
        return self._save(f"rule:{rule}:{qualifier}", {
            "title": title,
            "status": "implementation_only",
            "statusLabel": "产品约定" if product else STATUS_LABELS["implementation_only"],
            "kind": "rule_application",
            "original": field(
                "not_applicable", reason="本条出自产品约定。"
                if product else "此条为程序规则、盘面事实或输入记录。",
            ),
            "paraphrase": field(
                "ready", explanation or "同盘的计算事实和应用条件可由此条证据回查。"
            ),
            "metadata": {
                "book": None, "author": None, "edition": None, "volume": None,
                "page": None, "leaf": None,
                "entry": card.get("source_locator") or basis_label or data.get("path"),
                "source": "应期产品约定" if product else
                "随包六爻知识目录" if card else "当前结果的证据记录",
                "sourceId": rule if product else card.get("rule_id"),
                "sourceSha256": None, "url": None,
            },
            "ruleCard": {
                k: card[k] for k in ("rule_id", "version", "status", "source_id", "conflicts")
            } if card else None,
            "scopeNote": "规则卡版本与古籍版本分别记录。",
        })

    def _excerpt_keys(self, ref: str, rule: str, data: dict[str, Any]) -> tuple[str, ...]:
        if ref == "event.protocol" and data["facts"].get("status") == "resolved":
            role = self.view["useAnalysis"]["event"]["role"]
            key = ROLE_EXCERPTS.get(role)
            return (key,) if key else ()
        if ref == "event.selection":
            decision = self.view["useAnalysis"]["event"]["decisionCode"] or ""
            if decision.startswith("hidden_") or decision == "calendar_substitute_selected":
                return ("hidden-spirit",)
            if decision == "multiple_visible_unresolved":
                return ("multiple-visible",)
        if ref == "event.profile":
            keys: tuple[str, ...] = ("strength-header",)
            profile = data["facts"]
            if profile.get("状态摘要", {}).get("旬空"):
                keys += ("void",)
            if any(fact["规则"] == "化扶助" for fact in profile["有力事实"]):
                keys += ("change-support-header",)
            if any(fact["规则"] == "化空" for fact in profile["无力事实"]):
                keys += ("void-moving-change", "change-void-header")
            return keys
        if rule == "liuyao-month-command-five-state-001":
            month = self.view["plate"]["month"]["branch"]
            return ("month-command", "season-shen") if month == "申" else ("month-command",)
        if rule == "liuyao-advance-retreat-001":
            condition = data["facts"]["条件"]
            if (condition.get("原支"), condition.get("变支")) == ("申", "酉"):
                return ("advance-retreat",)
            return ("advance-retreat-context",)
        if rule == "liuyao-five-elements-directional-001":
            relation = data["facts"].get("关系")
            if relation in ("生", "受生"):
                return ("five-generation",)
            if relation in ("克", "受克"):
                return ("five-control",)
            return ("month-command",) if "月建" in data["facts"].get("参与方", []) else ()
        if ref.startswith("evolution.change-") and data["facts"]["关系"].startswith("回头"):
            return ("change-in-place",)
        if ref.startswith("timing.window-"):
            key = TIMING_EXCERPTS.get(data["facts"]["rule"])
            return (key,) if key else ()
        if ref == "timing.rating":
            return ("timing-rating-relief", "timing-rating-pressure", "timing-unharmed-use",
                    "timing-direct-support", "timing-wang-void-fill")
        if ref.startswith("timing.dayReview."):
            return tuple(data["facts"]["clauses"])
        if ref == "timing.rating.month":
            return ("advance-retreat-direction", "advance-retreat-fill")
        if ref == "timing.dualVoid.primary":
            return ("void", "timing-void")
        if ref == "timing.dualVoid.changed":
            root = self.view["timing"]["rootReview"]
            keys = ("timing-changed",)
            if root["dualVoid"]["advanceStructure"]:
                keys += ("advance-retreat-fill",)
                if root["day"] == "己卯" and data["facts"]["dayPillar"] == "乙酉":
                    keys += ("static-void-clash-value-repayment-case",)
            return keys
        if ref == "timing.dualVoid.restraint":
            return ("restraint-static-weak", "restraint-static-void", "moving-static")
        if ref == "timing.dualVoid.advanceOrder":
            order = data["facts"]
            keys = (
                "dual-void-classic", "dual-void-advance-case", "dual-void-advance-comparator",
                "dual-void-childbirth-case", "static-void-harmony-return-case",
                "advance-retreat-fill", "advance-base-fill-weather", "advance-changed-fill-case",
            )
            if order["sameBranchesAsCases"]:
                keys += ("advance-same-hexagram-case", "advance-static-you-case",
                         "advance-you-day-weather")
            if order["castClash"] == "changed_void_clash":
                keys += ("static-void-clash-value-repayment-case", "day-clash-void",
                         "day-clash-changed", "void-cast-clash-wealth")
                if order["sameBranchesAsCases"]:
                    keys += ("advance-cast-clash-weather",)
            return keys
        if ref.startswith("timing.rating."):
            facts = data["facts"]
            return tuple(facts.get("clauses", [facts["clause"]]))
        return CARD_EXCERPTS.get(ref, CARD_EXCERPTS.get(rule, ()))

    def evidence(self, ref: str, data: dict[str, Any]) -> None:
        rule = data.get("rule") or ref
        self.bindings[ref] = [self._implementation(ref, rule, data)]
        for key in self._excerpt_keys(ref, rule, data):
            excerpt = self.classics["excerpts"].get(key)
            if excerpt is not None:
                self.bindings[ref].append(self._classic(key, excerpt))
        application = {"evidenceId": ref, "path": data.get("path"), "ruleId": data.get("rule")}
        if "windowId" in data:
            application["windowId"] = data["windowId"]
        for cid in self.bindings[ref]:
            self.registry[cid]["applications"].append(application)

    def line(self, row: dict[str, Any], side: str) -> dict[str, Any]:
        hexagram = self.view["plate"][side]
        position = row["position"]
        label = row[side]["label"].split("（")[0]
        key = f"{hexagram['upper']}/{hexagram['lower']}:{position}"
        item = self.classics["lineTexts"].get(key)
        if item is None or item["lineLabel"] != label:
            item = {
                "source": "zhouyi-ncl-00005", "entry": f"{hexagram['name']} · {label}",
                "kind": "line_text", "reason": "此卦此位的经文和卷页尚未逐字核验。",
                "paraphrase": "本栏按本卦或变卦的实际阴阳爻名及爻位定位。",
            }
        cid = self._classic(f"zhouyi:{key}", item)
        refs = row["evidenceIds"]
        self.registry[cid]["applications"].append({
            "evidenceId": refs[0],
            "path": f"evolution.movingLines[position={position}].{side}LineText",
            "ruleId": None, "side": side, "lineId": row["lineId"],
        })
        original = self.registry[cid]["original"]
        return field(
            original["status"], original["value"], original["reason"], tuple(refs)
        ) | {"citationId": cid}

    def ids(self, refs: list[str]) -> list[str]:
        return list(dict.fromkeys(cid for ref in refs for cid in self.bindings.get(ref, [])))

    def conflicts(self) -> list[dict[str, Any]]:
        relevant = {
            key for c in self.registry.values()
            for key in (c.get("ruleCard") or {}).get("conflicts", [])
        }
        policy = load_source_policy()
        sources = {s["source_id"]: s for s in policy["sources"]}
        presentation = self.classics["conflictPresentation"]
        results = []
        for item in policy["conflicts"]:
            key = item["conflict_id"]
            if key not in relevant:
                continue
            details = presentation.get(key, {})
            cids = []
            for witness in details.get("witnessIds", []):
                entry = self.classics["excerpts"][witness]
                cids.append(self._classic(witness, entry | {
                    "kind": "collation_witness",
                    "scopeNote": entry.get("scopeNote", "此条为分歧的校勘见证。"),
                }))
            variants = [
                variant | {"sourceEdition": sources[variant["source_id"]]["edition"]}
                for variant in item["variants"]
            ]
            results.append(item | {
                "decision": details.get("decision", item["decision"]),
                "statusLabel": CONFLICT_LABELS.get(item["status"], item["status"]),
                "variants": variants, "citationIds": cids,
            })
        return results


def _row(
    label: str, result: str, explanation: str, status: str, refs: list[str],
    citations: _Citations,
) -> dict[str, Any]:
    return {
        "label": label, "result": result, "explanation": explanation, "status": status,
        "evidenceIds": refs, "citationIds": citations.ids(refs),
    }


def _relation_explanation(fact: dict[str, Any]) -> str:
    action = fact["action"]
    if (action and action["status"] == "inactive"
            and reading_copy("judgment")["inactive_limit"] in action["limits"]):
        kind = "生助" if fact["relation"] == "生" else "克制"
        return _COPY["relation_explanation"].format(kind)
    return str(fact["reading"]["value"])


def _topics(view: dict[str, Any], citations: _Citations) -> dict[str, list[dict[str, Any]]]:
    use = view.get("useAnalysis", {})
    factors = use.get("factors", {})
    event = use.get("event", {})
    target = event.get("target", view["overview"]["useTarget"])
    use_basis = event.get("basis", {})
    evolution = view["evolution"]
    roles = evolution["shiYing"]
    role_summary = roles["summary"]
    moving = evolution["movingSummary"]
    plate = view["plate"]
    use_row = _row(
        "用神", _words(target, "事项用神未定"), _words(use_basis, "可查看已知盘面。"),
        target["status"], _refs(target, use_basis), citations,
    )
    inherited_refs = set(_refs(target, use_basis))

    def scoped(refs: list[str]) -> list[str]:
        return [ref for ref in refs if ref not in inherited_refs] or refs

    calendar_facts = {
        fid: evolution["facts"][fid]
        for fid in evolution["groups"]["calendar_use"]["relationIds"] if fid.startswith("elements-")
    }
    calendar = []
    for name, label in (("day", "日辰"), ("month", "月建")):
        slot = factors.get(f"{name}Effect", view["hexagram"]["keyElements"][name]["meaning"])
        relation = next((fact for fid, fact in calendar_facts.items()
                         if fid.startswith(f"elements-{name}-")), None)
        explanation = _words(slot, _COPY["topics"])
        state = slot["status"]
        refs = scoped(_refs(slot))
        if relation:
            explanation = f"{explanation.rstrip('。')}。{_relation_explanation(relation)}"
            state = relation["effect"]["status"]
            refs = _refs({"evidenceIds": refs}, relation["effect"])
        calendar.append(_row(
            label, plate[name]["display"], explanation, state, refs, citations,
        ))
    strength = factors.get("strength", {})
    root = factors.get("rootSupport", {})
    strength_row = _row(
        "当前状态", _words(strength, "旺衰作用未评估"),
        _words(root, _COPY["topics_2"]),
        strength.get("status", "not_evaluated"),
        scoped(_refs(strength, root, factors.get("externalSupport", {}),
                     factors.get("restraint", {}))),
        citations,
    )
    move_rows = []
    changed_rows = []
    for row in view["evolution"]["movingLines"]:
        reading = row["reading"]
        before, after = row["primaryLineText"], row["changedLineText"]
        movement = _row(
            f"{row['primary']['label']} → {row['changed']['label']}",
            row["polarityChange"]["label"], reading["value"],
            reading["status"], _refs(reading), citations,
        )
        movement["citationIds"] += [
            slot["citationId"] for slot in (before, after) if slot["citationId"]
        ]
        move_rows.append(movement)
        change = _row(
            f"{row['changed']['label']} · 同位爻辞", _words(after, "同位爻辞待核"),
            _COPY["topics_3"],
            after["status"], _refs(after), citations,
        )
        if after["citationId"]:
            change["citationIds"].append(after["citationId"])
        changed_rows.append(change)
    shift = _row(
        "本卦与变卦", f"{plate['primary']['name']} → {plate['changed']['name']}",
        moving["value"], moving["status"], _refs(moving), citations,
    )
    shi_ying = []
    for key, label in (("shi", "世爻"), ("ying", "应爻")):
        meaning = roles[f"{key}Meaning"]
        shi_ying.append(_row(
            label, roles[key]["label"], _words(meaning, "只核本卦爻位。"),
            meaning["status"], _refs(meaning) + ["evolution.anchors"], citations,
        ))
    role_facts = [evolution["facts"][fid] for fid in roles["relationIds"]]
    actions = [fact for fact in role_facts if fact["action"]]
    if len(actions) == 1:
        role_explanation = _relation_explanation(actions[0])
        role_state = actions[0]["effect"]["status"]
    elif actions:
        role_explanation = "".join(fact["text"] + _relation_explanation(fact) for fact in actions)
        role_state = "conditional"
    else:
        role_explanation = _COPY["topics_4"]
        role_state = role_summary["status"]
    shi_ying.append(_row(
        "世应关系", role_summary["value"], role_explanation,
        role_state, _refs(role_summary, *(fact["effect"] for fact in actions)), citations,
    ))
    return {
        "use": [use_row, *calendar, strength_row],
        "movement": move_rows or [shift],
        "calendar": [*calendar, strength_row],
        "roles": shi_ying,
        "changed": [shift, *changed_rows],
    }


def project_basis(view: dict[str, Any]) -> dict[str, Any]:
    citations = _Citations(view)
    for group in ("useAnalysis", "evolution", "timing"):
        for ref, data in view.get(group, {}).get("evidence", {}).items():
            citations.evidence(ref, data)
    for row in view["evolution"]["movingLines"]:
        for side in ("primary", "changed"):
            row[f"{side}LineText"] = citations.line(row, side)

    rows = _topics(view, citations)
    application_rows = {
        "use": rows["use"][:1],
        "movement": rows["movement"],
        "calendar": rows["calendar"],
        "roles": rows["roles"][-1:],
        "changed": rows["changed"][:1],
    }
    topics = []
    applications = []
    for key, label, dimension in TOPICS:
        ids = list(dict.fromkeys(cid for row in rows[key] for cid in row["citationIds"]))
        topics.append({"id": key, "label": label, "rows": rows[key], "citationIds": ids})
        shown = application_rows[key]
        applied_ids = list(dict.fromkeys(cid for item in shown for cid in item["citationIds"]))
        applications.append({
            "topicId": key, "label": dimension,
            "application": " · ".join(item["result"] for item in shown),
            "detail": " ".join(item["explanation"] for item in shown),
            "citationIds": applied_ids,
            "evidenceIds": _refs(*shown),
        })
    timing = view["timing"]
    if "candidateWindowIds" in timing:
        timing_ids = citations.ids(timing["summary"]["evidenceIds"])
        applications.append({
            "topicId": "timing", "label": "应期触发", "application": timing["summary"]["value"],
            "detail": timing["summary"]["reason"], "citationIds": timing_ids,
            "windowIds": timing["candidateWindowIds"],
            "evidenceIds": timing["summary"]["evidenceIds"],
        })
        if review := timing.get("rootReview"):
            dual = review.get("dualVoid") or {}
            order = dual.get("advanceOrder") or {}
            refs = [*review["evidenceIds"], *dual.get("restraintEvidenceIds", []),
                    *order.get("evidenceIds", []),
                    *(step["evidenceIds"][0] for step in dual.get("steps", []))]
            if order.get("productPolicy"):
                refs.append("timing.dualVoid.policy")
            applications.append({
                "topicId": "timing-root", "label": "用神根气复核",
                "application": f"{review['target']} · {review['label']}",
                "detail": review["reason"], "citationIds": citations.ids(refs),
                "evidenceIds": refs,
            })

    conflicts = citations.conflicts()
    entries = list(citations.registry.values())
    status_counts = {
        status: sum(c["status"] == status for c in entries) for status in STATUS_LABELS
    }
    witness_count = sum(c["kind"] == "collation_witness" and c["status"] == "verified_facsimile"
                        for c in entries)
    books = list(dict.fromkeys(
        c["metadata"]["book"] for c in entries if c["metadata"]["book"]
    ))
    originals = visible_citations({"citations": entries, "conflicts": conflicts})
    return {
        "schemaVersion": BASIS_VERSION,
        "chartSha256": view["chartSha256"],
        "resultId": view["resultId"],
        "snapshot": basis_snapshot(),
        "summary": "按同一卦盘列出本次用到的规则、事实和可核原文，逐条保留来源状态。",
        "books": books,
        "coreRules": [item["label"] for item in applications],
        "topics": topics,
        "applications": applications,
        "citationCount": len(entries),
        "citationCounts": status_counts,
        "citationClassCounts": {
            "verified_original": status_counts["verified_facsimile"] - witness_count,
            "collation_witness": witness_count,
            "implementation_only": status_counts["implementation_only"],
            "source_pending": status_counts["source_pending"],
        },
        "citations": entries,
        "completeCitationIds": [c["citationId"] for c in originals],
        "citationIdsByEvidenceId": citations.bindings,
        "sourceIssues": [
            {"citationId": c["citationId"], "reason": c["original"]["reason"]}
            for c in entries if c["status"] == "source_pending"
        ],
        "conflicts": conflicts,
    }
