"""Y-UI-02: present the existing use and strength rules without new judgments."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from .liuyao_plate import FrozenPlateError
from .liuyao_professional_context import ProfessionalUseInquiry
from .liuyao_question_models import Text
from .liuyao_tools import strength_factors_from_chain, use_chain_from_chart
from .liuyao_use_protocol import SCENE_RULES, ProxyRelation, UseProtocolContext, UseRole
from liuyao.assets import reading_copy

_COPY = reading_copy("selection")

USE_VIEW_VERSION = "liuyao_frontend_use_v1"
ROLE_LABELS = {
    "父": "父母",
    "官": "官鬼",
    "兄": "兄弟",
    "妻": "妻财",
    "子": "子孙",
    "世": "世爻",
    "应": "应爻",
}
INPUT_LABELS = {
    "consultation": "自占或代占",
    "scene": "具体问事场景",
    "event_focus": "所问事项的取用角色",
    "focus_basis": "该角色对应本事项的理由",
    "proxy_relation_class": "代占对象与求测人的关系类别",
    "proxy_subject_focus": "代占主体对应的角色",
}
FACTORS = (
    "dayEffect",
    "monthEffect",
    "strength",
    "seasonSupport",
    "rootSupport",
    "externalSupport",
    "restraint",
)
ROOT_LABELS = {
    "rooted": "有根",
    "rootless": "严格无根",
    "mixed_unresolved": "根气未决",
    "weak_unresolved": "仅见无力事实，未裁无根",
    "insufficient_evidence": "根气证据不足",
}
USE_LABELS = {
    "single_visible_selected": "本卦唯一明现",
    "calendar_substitute_selected": "日月代用",
    "multiple_visible_unresolved": _COPY["selection"],
    "changed_visible_unresolved": _COPY["selection_2"],
    "hidden_candidate_usable_recast_preferred": _COPY["selection_3"],
    "hidden_candidate_unusable": _COPY["selection_4"],
    "hidden_candidate_insufficient_evidence": _COPY["selection_5"],
    "hidden_candidate_conflict_unresolved": _COPY["selection_6"],
    "missing": "各层未找到可取候选",
}


class FrontendUseContext(BaseModel):
    """Allow incomplete structured input to return displayable missing-field states."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    consultation: Literal["self", "proxy"] | None = None
    scene: str | None = None
    event_focus: UseRole | None = None
    focus_basis: Text | None = None
    proxy_relation_class: ProxyRelation | None = None
    proxy_subject_focus: UseRole | None = None

    def professional_inputs(self) -> tuple[ProfessionalUseInquiry, UseProtocolContext]:
        inquiry = ProfessionalUseInquiry.model_validate({
            "subject": {"consultation": self.consultation},
            "scene_details": {"scene": self.scene},
        })
        roles = UseProtocolContext.model_validate(
            self.model_dump(exclude={"consultation", "scene"})
        )
        return inquiry, roles


def field(
    status: str,
    value: Any = None,
    reason: str | None = None,
    refs: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {"status": status, "value": value, "reason": reason, "evidenceIds": list(refs)}


def _candidate(raw: dict[str, Any], role: str, plate: dict[str, Any]) -> dict[str, Any]:
    layer = raw["来源层"]
    pos = raw.get("爻位")
    if layer in ("月建代用", "日辰代用"):
        calendar = plate["month" if layer == "月建代用" else "day"]
        return {
            "kind": "calendar",
            "layer": layer,
            "lineId": None,
            "position": None,
            "seatLineId": None,
            "calendarId": calendar["calendarId"],
            "label": f"{ROLE_LABELS[role]} · {layer} {calendar['display']}",
            "najia": None,
            "branch": raw["地支"],
            "element": raw["五行"],
        }
    if type(pos) is not int or not 1 <= pos <= 6:
        raise FrozenPlateError("CHART_CONTRACT_MISMATCH", "取用候选没有有效的本卦爻位")
    row = plate["lines"][pos - 1]
    if layer == "本宫伏神":
        return {
            "kind": "hidden",
            "layer": layer,
            "lineId": None,
            "position": None,
            "seatLineId": row["lineId"],
            "calendarId": None,
            "label": f"{ROLE_LABELS[role]}{raw['地支']}{raw['五行']}（伏于{row['positionLabel']}）",
            "najia": raw["纳甲"],
            "branch": raw["地支"],
            "element": raw["五行"],
            "qualification": raw["有效性"]["状态"],
        }
    changed = layer == "变爻"
    side = row["changed" if changed else "primary"]
    name = ROLE_LABELS[role] + " · " if role in ("世", "应") else ""
    return {
        "kind": "changed_line" if changed else "primary_line",
        "layer": layer,
        "lineId": row["lineId"],
        "position": pos,
        "seatLineId": None,
        "calendarId": None,
        "label": (
            f"{name}{'变卦' if changed else ''}{side['displayName']}（{side['relativeDisplay']}）"
        ),
        "najia": side["najia"],
        "branch": side["branch"],
        "element": side["element"],
        "baseLineComparison": {k: raw[k] for k in ("发动", "暗动", "旬空", "月破", "旺衰")},
    }


def _empty_scope(status: str, reason: str, refs: tuple[str, ...] = ()) -> dict[str, Any]:
    return {
        "role": None,
        "frameStatus": "not_evaluated",
        "decisionCode": None,
        "sourceLayer": None,
        "candidates": [],
        "targetRefs": [],
        "target": field(status, reason=reason, refs=refs),
        "basis": field(status, reason=reason, refs=refs),
    }


def _selection(
    entries: list[dict[str, Any]],
    scope: str,
    plate: dict[str, Any],
    record: Any,
    protocol_refs: tuple[str, ...],
    focus_basis: str | None,
    scene_basis: str | None = None,
) -> dict[str, Any]:
    entry = entries[0]
    role, selection = entry["role"], entry["selection"]
    target = selection["目标"][0]
    code = target["状态"]
    chosen = target["最终裁决"]["状态"] == "selected"
    candidates = [_candidate(item, role, plate) for item in target["候选"]]
    ref = record(
        f"{scope}.selection",
        "use_candidates",
        f"{scope}[0].selection",
        selection["规则集"],
        {
            "decisionCode": code,
            "role": role,
            "note": target["说明"],
            "trace": target["决策轨迹"],
            "candidates": target["候选"],
        },
        scope,
    )
    refs = (*protocol_refs, ref)
    label = USE_LABELS.get(code, target["说明"])
    state = "ready" if chosen else "no_candidate" if code == "missing" else "unresolved"
    text = (
        f"事项取用角色为{ROLE_LABELS[role]}。{label}。"
        if scope == "event"
        else (f"主体锚点为{ROLE_LABELS[role]}。{label}。")
    )
    if focus_basis or scene_basis:
        lead = (focus_basis or scene_basis or "").rstrip("。")
        text = f"{lead}。{text}"
    value = (
        {
            "role": role,
            "roleLabel": ROLE_LABELS[role],
            "sources": candidates,
            "display": "；".join(c["label"] for c in candidates),
        }
        if chosen
        else None
    )
    return {
        "role": role,
        "frameStatus": "resolved",
        "decisionCode": code,
        "sourceLayer": target["最终裁决"]["停止层"],
        "candidates": candidates,
        "targetRefs": [c["lineId"] or c["calendarId"] for c in candidates] if chosen else [],
        "target": field(state, value, None if chosen else label, refs),
        "basis": field(state, text, None if chosen else label, refs),
    }


def _factors_from_line(
    chart: dict[str, Any],
    plate: dict[str, Any],
    pos: int,
    strength: dict[str, Any] | None,
    effectiveness_ruleset: str,
    selected: tuple[str, ...],
    record: Any,
) -> dict[str, Any]:
    raw = chart["基础关系事实"]["爻"][pos - 1]
    line = plate["lines"][pos - 1]
    facts = {}
    for kind, key, label in (
        ("dayEffect", "day", "日辰"),
        ("monthEffect", "month", "月建"),
    ):
        fact = raw[f"{label}作用"]
        source = plate[key]
        relation = fact["关系"]
        origin, target = f"{source['branch']}{source['element']}", line["primary"]["branchElement"]
        phrase = {
            "同行": _COPY["factors_from_line"].format(origin, target),
            "生": f"{origin}生用神{target}",
            "克": f"{origin}克用神{target}",
            "受生": _COPY["factors_from_line_2"].format(origin, target),
            "受克": _COPY["factors_from_line_3"].format(origin, target),
        }[relation]
        ref = record(
            f"event.{key}",
            "chart",
            f"基础关系事实.爻[{pos - 1}].{label}作用",
            fact["来源规则"],
            fact,
            "event",
        )
        facts[kind] = field(
            "ready",
            {
                "label": f"{label}{phrase}",
                "relation": relation,
                "sourceRef": source["calendarId"],
                "targetRef": line["lineId"],
                "sourceElement": fact["源五行"],
                "targetElement": fact["目标五行"],
                "scope": "five_element_relation",
            },
            refs=(*selected, ref),
        )
    seasonal = raw["旺衰"]
    five_state = seasonal["值"]
    season_ref = record(
        "event.season",
        "chart",
        f"基础关系事实.爻[{pos - 1}].旺衰",
        seasonal["来源规则"],
        seasonal,
        "event",
    )
    in_season = five_state in ("旺", "相")
    facts["seasonSupport"] = field(
        "ready",
        {
            "label": f"{'得令' if in_season else '不得令'}（月令{five_state}）",
            "fiveState": five_state,
            "receivesSeasonSupport": in_season,
            "scope": "month_five_state",
        },
        refs=(*selected, season_ref),
    )
    if strength is None:
        reason = _COPY["factors_from_line_4"]
        facts["strength"] = field(
            "not_evaluated",
            {"label": _COPY["factors_from_line_5"].format(five_state), "fiveState": five_state},
            reason,
            (*selected, season_ref),
        )
        for name in ("rootSupport", "externalSupport", "restraint"):
            facts[name] = field("not_evaluated", reason=reason, refs=selected)
        return facts
    profile = strength["角色事实"]["用神"][0]
    decision = strength["生克裁决"]
    root = decision["用神根气"]
    positive, negative = profile["有力事实"], profile["无力事实"]
    profile_ref = record(
        "event.profile",
        "strength_factors",
        "strength.event[0].analysis.目标[0].角色事实.用神[0]",
        effectiveness_ruleset,
        profile,
        "event",
    )
    root_ref = record(
        "event.root",
        "strength_factors",
        "strength.event[0].analysis.目标[0].生克裁决.用神根气",
        root["规则集"],
        root,
        "event",
    )
    verdict = profile["证据状态"]
    facts["strength"] = field(
        "unresolved" if verdict in ("mixed_unresolved", "insufficient_evidence") else "ready",
        {
            "label": f"月令{five_state} · {profile['有力无力']}",
            "fiveState": five_state,
            "evidenceState": verdict,
            "scope": "evidence_only",
        },
        "保留正反事实，不折算综合偏强或偏弱。",
        (*selected, season_ref, profile_ref),
    )
    root_status = root["状态"]
    facts["rootSupport"] = field(
        "ready" if root_status in ("rooted", "rootless") else "unresolved",
        {"label": ROOT_LABELS[root_status], "rootState": root_status, "scope": "root_evidence"},
        root["说明"],
        (*selected, root_ref),
    )
    for key, relation, inventory in (
        (
            "externalSupport",
            "生",
            [
                item
                for item in positive
                if item["规则"]
                in {
                    "临月建",
                    "临日辰",
                    "月建生扶",
                    "日辰生扶",
                    "日逢生旺",
                    "动化生旺",
                    "化日月",
                    "化扶助",
                }
            ],
        ),
        ("restraint", "克", negative),
    ):
        paths = [p for p in decision["作用路径"] if p["关系"] == relation and p["目标"] == "用神"]
        effective = [p["源"] for p in paths if p["状态"] == "effective"]
        blocked = [p["源"] for p in paths if p["状态"] == "blocked"]
        inactive = [p["源"] for p in paths if p["状态"] == "inactive"]
        pending = [p["源"] for p in paths if p["状态"] == "unresolved"]
        kind = "生助" if relation == "生" else "克制"
        path_ref = record(
            f"event.{key}",
            "strength_factors",
            "strength.event[0].analysis.目标[0].生克裁决.作用路径",
            decision["规则集"],
            paths,
            "event",
        )
        if effective:
            status, label = "ready", f"有{kind}路径"
            if relation == "生" and root_status == "rootless":
                label = _COPY["factors_from_line_6"]
        elif blocked and not pending:
            status, label = "blocked", f"有{kind}路径，但当前受阻"
        elif inactive and not pending:
            status, label = "inactive", f"{kind}路径未成立"
        elif pending:
            status, label = "unresolved", f"有{kind}路径待判"
        elif inventory:
            status, label = "unresolved", f"已记录{kind}因素，尚无可裁定路径"
        else:
            status, label = (
                "no_effective_source",
                _COPY["factors_from_line_7"] if relation == "生" else _COPY["factors_from_line_8"],
            )
        facts[key] = field(
            status,
            {
                "label": label,
                "effectiveSources": effective,
                "blockedSources": blocked,
                "inactiveSources": inactive,
                "observedRules": [item["规则"] for item in inventory],
                "pendingSources": pending,
                "scope": "current_rule_coverage",
            },
            "各因素与路径资格分开，不推断事项结果。",
            (*selected, profile_ref, path_ref),
        )
    return facts


def _strength_reading(factors: dict[str, Any]) -> dict[str, Any]:
    strength = factors["strength"]
    if strength["value"] is None:
        return deepcopy(strength)
    ordered = (
        "strength",
        "dayEffect",
        "monthEffect",
        "rootSupport",
        "externalSupport",
        "restraint",
    )
    values = [factors[key] for key in ordered]
    labels = [item["value"]["label"] for item in values if item["value"] is not None]
    if strength["status"] == "not_evaluated":
        labels.append(strength["reason"].rstrip("。"))
    refs = tuple(dict.fromkeys(ref for item in values for ref in item["evidenceIds"]))
    return field(strength["status"], "；".join(labels) + "。", strength["reason"], refs)


def project_use(
    chart: dict[str, Any] | None,
    plate: dict[str, Any],
    chart_hash: str,
    context: FrontendUseContext,
) -> dict[str, Any]:
    """Keep subject/event decisions and evidentiary states in a single page contract."""
    registry: dict[str, Any] = {}

    def record(key: str, analysis: str, path: str, rule: str, data: Any, scope: str) -> str:
        registry[key] = {
            "id": key,
            "analysis": analysis,
            "path": path,
            "rule": rule,
            "scope": scope,
            "facts": deepcopy(data),
        }
        return key

    result: dict[str, Any] = {
        "schemaVersion": USE_VIEW_VERSION,
        "chartSha256": chart_hash,
        "status": "not_evaluated",
        "consultation": context.consultation,
        "scene": context.scene,
        "missingFields": [],
        "conflicts": [],
        "evidence": registry,
        "calendarRefs": {kind: plate[kind]["calendarId"] for kind in ("day", "month")},
        "automaticRecast": False,
        "recastSuggested": False,
        "strengthStatus": "not_evaluated",
    }

    def stop(
        status: str,
        reason: str,
        *,
        missing: list[str] | None = None,
        conflicts: list[str] | None = None,
        frames: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event_refs = ("event.protocol",) if frames else ()
        subject_refs = ("subject.protocol",) if frames else ()
        event = _empty_scope(status, reason, event_refs)
        subject = _empty_scope(status, reason, subject_refs)
        if frames:
            for slot, section, field_name in (
                (subject, frames["subject"], "anchor_candidates"),
                (event, frames["scene"], "focus_candidates"),
            ):
                slot["frameStatus"] = section["status"]
                if section["status"] == "resolved":
                    slot["role"] = section[field_name][0]
        return result | {
            "status": status,
            "reason": reason,
            "missingFields": [{"field": k, "label": INPUT_LABELS[k]} for k in missing or []],
            "conflicts": conflicts or [],
            "subject": subject,
            "event": event,
            "factors": {
                key: field("not_evaluated", reason=reason, refs=event_refs) for key in FACTORS
            },
            "strengthReading": field("not_evaluated", reason=reason, refs=event_refs),
        }

    if context.scene and context.scene not in SCENE_RULES:
        return stop("unsupported", "现有取用规则未覆盖此场景；盘面可查，不自动套用别的场景。")
    missing = [k for k in ("consultation", "scene") if not getattr(context, k)]
    if (context.event_focus or context.proxy_subject_focus) and not context.focus_basis:
        missing.append("focus_basis")
    if context.proxy_subject_focus and context.proxy_relation_class is None:
        missing.append("proxy_relation_class")
    if missing:
        return stop(
            "needs_input",
            "还需要：" + "、".join(INPUT_LABELS[k] for k in missing) + "。",
            missing=missing,
        )
    if context.proxy_subject_focus and context.proxy_relation_class != "other_explicit":
        reason = "只有显式指定其他关系时才能另选代占主体角色。"
        return stop("conflict", reason, conflicts=[reason])
    if chart is None:
        raise ValueError("计算事项用神需要冻结卦盘。")
    inquiry, roles = context.professional_inputs()
    protocol, candidates = use_chain_from_chart(chart, inquiry, roles)
    scene_rule = protocol["scene"]
    basis = record(
        "event.protocol",
        "use_candidates",
        "protocol.scene",
        scene_rule["rule_card_id"],
        scene_rule,
        "event",
    )
    subject_basis = record(
        "subject.protocol",
        "use_candidates",
        "protocol.subject",
        protocol["rule_version"],
        protocol["subject"],
        "subject",
    )
    event_refs: tuple[str, ...] = (basis,)
    subject_refs: tuple[str, ...] = (subject_basis,)
    if context.focus_basis and context.event_focus is not None:
        event_refs += (
            record(
                "event.declared_focus",
                "frontend_input",
                "useContext.focus_basis",
                "caller_declared",
                context.focus_basis,
                "event",
            ),
        )
    if context.focus_basis and context.proxy_subject_focus is not None:
        subject_refs += (
            record(
                "subject.declared_focus",
                "frontend_input",
                "useContext.focus_basis",
                "caller_declared",
                context.focus_basis,
                "subject",
            ),
        )
    if protocol["readiness"] == "conflict":
        conflicts = protocol["conflicts"]
        return stop("conflict", "；".join(conflicts), conflicts=conflicts, frames=protocol)
    if protocol["readiness"] == "needs_clarification":
        missing = protocol["missing_fields"]
        return stop(
            "needs_input",
            "还需要：" + "、".join(INPUT_LABELS[k] for k in missing) + "。",
            missing=missing,
            frames=protocol,
        )
    subject = _selection(
        candidates["subject"],
        "subject",
        plate,
        record,
        subject_refs,
        context.focus_basis if context.proxy_subject_focus else None,
    )
    event = _selection(
        candidates["event"],
        "event",
        plate,
        record,
        event_refs,
        context.focus_basis if context.event_focus else None,
        scene_rule["basis"],
    )
    event_status = event["target"]["status"]
    event_refs = tuple(event["target"]["evidenceIds"])
    strength_payload = strength_factors_from_chain(chart, protocol, candidates)["strength"]
    strength_targets = [
        target for row in strength_payload["event"] for target in row["analysis"]["目标"]
    ]
    strength = strength_targets[0] if strength_targets else None
    if event_status == "ready":
        sources = event["target"]["value"]["sources"]
        if sources[0]["kind"] == "calendar":
            reason = _COPY["project_use"]
            if strength is not None:
                event_refs += (
                    record(
                        "event.calendar_substitute",
                        "strength_factors",
                        "strength.event[0].analysis.目标[0]",
                        strength["生克裁决"]["规则集"],
                        strength,
                        "event",
                    ),
                )
            factors = {
                key: field("not_applicable", reason=reason, refs=event_refs) for key in FACTORS
            }
        else:
            factors = _factors_from_line(
                chart,
                plate,
                sources[0]["position"],
                strength,
                strength_payload["effectiveness_ruleset"],
                event_refs,
                record,
            )
    else:
        factors = {
            key: field("not_evaluated", reason=event["target"]["reason"], refs=event_refs)
            for key in FACTORS
        }
    return result | {
        "status": event_status,
        "reason": event["target"]["reason"],
        "subject": subject,
        "event": event,
        "factors": factors,
        "strengthReading": _strength_reading(factors),
        "strengthStatus": strength_payload["status"],
        "recastSuggested": candidates["recast"]["status"] == "recommended",
    }
