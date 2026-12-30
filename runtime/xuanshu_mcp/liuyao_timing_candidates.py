"""Y-AGENT-04D bounded traditional timing-candidate orchestration."""

from __future__ import annotations

from liuyao.timing_labels import TIMING_LABELS
from . import calendar_input as host_time

from copy import deepcopy
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from .calendar_boundaries import _terms, boundary_policy
from .liuyao_basic_relations import ZHI
from .liuyao_judgment import PERIOD_SOURCE, _martial_periods, _period_items
from .liuyao_professional_context import ProfessionalTimingInquiry
from .liuyao_question_models import Inquiry
from .liuyao_source_policy import current_source_state
from .liuyao_strength_chain import (
    STRENGTH_CHAIN_RULESET,
    STRENGTH_CHAIN_SCHEMA,
    _normalized_lines,
    evaluate_strength_chain,
)
from .liuyao_use_candidates import USE_CANDIDATES_RULESET, USE_CANDIDATES_SCHEMA

TIMING_CANDIDATES_SCHEMA = "liuyao_timing_candidates_v1"
TIMING_CANDIDATES_RULESET = "liuyao_zengshan_bounded_timing_candidates_v1"
SOURCE_STATE = current_source_state()
UTC_PLUS_8 = timezone(timedelta(hours=8))

# These clauses explicitly name both month and day in the pinned transcription.
MONTH_AND_DAY_RULES = {
    TIMING_LABELS["timing-advance"],
    TIMING_LABELS["timing-retreat"],
    TIMING_LABELS["timing-strong"],
    TIMING_LABELS["timing-weak"],
}


class TimingCandidatesError(ValueError):
    """Raised when 04D cannot safely bind its four audited inputs."""


def _require_dict(value: object, message: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TimingCandidatesError(message)
    return value


def _local(value: datetime) -> datetime:
    return value.astimezone(UTC_PLUS_8)


def _pillar_date(value: datetime) -> date:
    if host_time.snapshot():
        return date.fromisoformat(host_time.facts()["day_base"])
    local = _local(value)
    return (local + timedelta(days=1)).date() if local.hour == 23 else local.date()


def _scene_payload(inquiry: Inquiry | ProfessionalTimingInquiry) -> dict[str, Any]:
    if isinstance(inquiry, ProfessionalTimingInquiry):
        return {
            "scene": inquiry.scene_details.scene,
            "event_condition": inquiry.event_condition,
            "question_proposed_at": inquiry.question_time.isoformat(),
            "observation_deadline": inquiry.window_end.isoformat(),
        }
    details = inquiry.scene_details.model_dump(mode="json")
    return {
        "scene": details.pop("scene"),
        "event_definition": details,
        "outcome_criterion": inquiry.outcome_criterion,
        "question_proposed_at": inquiry.timing.question_proposed_at.isoformat(),
        "observation_deadline": inquiry.observation_deadline.isoformat(),
        "recording_mode": inquiry.recording_mode,
    }


def _environment(chart: dict[str, Any]) -> tuple[date, str, str, list[str]]:
    basic = _require_dict(chart.get("基础关系事实"), "04D requires audited 03B facts")
    environment = _require_dict(basic.get("日月"), "04D requires month/day facts")
    raw_date = environment.get("干支日期")
    month = _require_dict(environment.get("月建"), "04D requires a month command")
    day = _require_dict(environment.get("日辰"), "04D requires a day command")
    if not isinstance(raw_date, str):
        raise TimingCandidatesError("04D requires a sexagenary calendar date")
    try:
        pillar_date = date.fromisoformat(raw_date)
    except ValueError as exc:
        raise TimingCandidatesError("invalid 03B sexagenary calendar date") from exc
    month_branch = str(month.get("地支") or "")
    day_branch = str(day.get("地支") or "")
    void = day.get("旬空")
    if month_branch not in ZHI or day_branch not in ZHI:
        raise TimingCandidatesError("invalid 03B month/day branches")
    if not isinstance(void, list) or not all(isinstance(item, str) for item in void):
        raise TimingCandidatesError("04D requires an audited void pair")
    return pillar_date, month_branch, day_branch, list(void)


def _deadline_state(start: datetime, end: datetime, deadline: datetime) -> str:
    if start >= deadline:
        return "outside_observation_deadline"
    if end > deadline:
        return "partially_within_observation_window"
    return "within_observation_window"


def _distance_band(question_time: datetime, start: datetime) -> str:
    days = max(0, (start - question_time).days)
    if days <= 12:
        return "near_0_12_days"
    if days <= 90:
        return "medium_13_90_days"
    return "far_over_90_days"


def _day_window(
    *,
    pillar_date: date,
    current_day_branch: str,
    target_branch: str,
    question_time: datetime,
    deadline: datetime,
) -> dict[str, Any]:
    delta = (ZHI.index(target_branch) - ZHI.index(current_day_branch)) % 12
    if delta == 0:
        delta = 12
    candidate_date = pillar_date + timedelta(days=delta)
    if host_time.snapshot():
        for stamp, window in sorted(host_time.snapshot()["day_windows"].items()):
            if date.fromisoformat(stamp) == candidate_date:
                start, end = map(datetime.fromisoformat, window)
                break
        else:
            raise TimingCandidatesError("requested sexagenary date has no standard-clock window")
    else:
        start = datetime.combine(candidate_date - timedelta(days=1), time(23), UTC_PLUS_8)
        while start <= question_time:
            candidate_date += timedelta(days=12)
            start += timedelta(days=12)
        end = start + timedelta(days=1)
    return {
        "granularity": "day",
        "trigger_branch": target_branch,
        "sexagenary_date": candidate_date.isoformat(),
        "window_start": start.isoformat(),
        "window_end_exclusive": end.isoformat(),
        "deadline_state": _deadline_state(start, end, deadline),
        "distance_band": _distance_band(question_time, start),
        "calendar_basis": "03B_day_branch_plus_12_branch_cycle",
    }


def _month_boundaries(start: datetime, end: datetime) -> list[tuple[str, datetime, str]]:
    if host_time.snapshot():
        return [(branch, datetime.fromisoformat(stamp), host_time.PROTOCOL)
                for branch, stamp in host_time.snapshot()["month_boundaries"]]
    if start.utcoffset() != timedelta(hours=8) or end.utcoffset() != timedelta(hours=8):
        raise TimingCandidatesError("04D month windows require fixed UTC+8")
    if start.year < 1900 or end.year > 2100:
        raise TimingCandidatesError("04D month windows require 1900-2100")
    values: list[tuple[str, datetime, str]] = []
    for year in range(max(1900, start.year - 1), min(2100, end.year + 1) + 1):
        for index in range(0, 24, 2):
            stamp = _terms(year)[index].replace(tzinfo=UTC_PLUS_8)
            branch = ZHI[(index // 2 + 1) % 12]
            values.append((branch, stamp, boundary_policy(stamp)))
    return sorted(values, key=lambda item: item[1])


def _month_window(
    *, target_branch: str, question_time: datetime, deadline: datetime
) -> dict[str, Any]:
    search_end = min(
        deadline + timedelta(days=370),
        datetime(2100, 12, 31, 23, 59, tzinfo=UTC_PLUS_8),
    )
    boundaries = _month_boundaries(question_time, search_end)
    for index, (branch, start, ruleset) in enumerate(boundaries[:-1]):
        end = boundaries[index + 1][1]
        if branch == target_branch and end > question_time:
            return {
                "granularity": "month",
                "trigger_branch": target_branch,
                "window_start": start.isoformat(),
                "window_end_exclusive": end.isoformat(),
                "deadline_state": _deadline_state(start, end, deadline),
                "distance_band": _distance_band(question_time, start),
                "calendar_basis": ruleset,
            }
    raise TimingCandidatesError(f"no supported month window for branch {target_branch}")


def _granularities(rule: str, label: str) -> tuple[str, ...]:
    if label == "值月填实":
        return ("month",)
    if rule in MONTH_AND_DAY_RULES:
        return ("day", "month")
    return ("day",)


def _target_rules(
    chart: dict[str, Any],
    lines: list[dict[str, Any]],
    position: int,
    month_branch: str,
    day_branch: str,
    void: list[str],
) -> list[dict[str, Any]]:
    if not 1 <= position <= 6:
        raise TimingCandidatesError("04D selected line position is invalid")
    line = deepcopy(lines[position - 1])
    branch = str(line.get("地支") or "")
    if branch not in ZHI:
        raise TimingCandidatesError("04D selected line lacks a branch")
    changed = _require_dict(chart.get("之卦"), "04D requires a changed hexagram")
    changed_branches = changed.get("地支")
    if not isinstance(changed_branches, list) or len(changed_branches) != 6:
        raise TimingCandidatesError("04D requires six changed branches")
    changed_branch = str(changed_branches[position - 1]) if line.get("发动") else None
    rules = _period_items(
        line,
        branch,
        changed_branch,
        month_branch,
        day_branch,
        void,
    )
    primary = _require_dict(chart.get("本卦"), "04D requires a primary hexagram")
    labels = primary.get("世應爻")
    if isinstance(labels, list) and len(labels) == 6 and labels[position - 1] == "世":
        rules.extend(_martial_periods(lines, position - 1, [], day_branch))
    return rules


def _materialize_rules(
    rules: list[dict[str, Any]],
    *,
    pillar_date: date,
    day_branch: str,
    question_time: datetime,
    deadline: datetime,
    role: str,
    position: int,
    condition_state: dict[str, Any],
) -> list[dict[str, Any]]:
    materialized: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str, str]] = set()
    for rule in rules:
        candidates = rule.get("候选")
        if not isinstance(candidates, list):
            continue
        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue
            label = str(candidate.get("类别") or "")
            branch = str(candidate.get("支") or "")
            if not label or branch not in ZHI:
                continue
            for granularity in _granularities(str(rule.get("规则")), label):
                key = (str(rule.get("规则")), label, branch, granularity)
                if key in seen:
                    continue
                seen.add(key)
                window = (
                    _day_window(
                        pillar_date=pillar_date,
                        current_day_branch=day_branch,
                        target_branch=branch,
                        question_time=question_time,
                        deadline=deadline,
                    )
                    if granularity == "day"
                    else _month_window(
                        target_branch=branch,
                        question_time=question_time,
                        deadline=deadline,
                    )
                )
                materialized.append(
                    {
                        "role": role,
                        "selected_line_position": position,
                        "rule": rule.get("规则"),
                        "source": rule.get("出处"),
                        "source_clause": rule.get("条款"),
                        "trigger": label,
                        "trigger_element": candidate.get("五行"),
                        **window,
                        "current_condition": deepcopy(condition_state),
                        "interpretation_boundary": (
                            "traditional_candidate_window_only_not_event_prediction"
                        ),
                        "note": rule.get("说明") or "",
                    }
                )
    return materialized


def _matching_strength_target(
    section: dict[str, Any], role: str
) -> dict[str, Any] | None:
    if section.get("role") != role:
        return None
    analysis = section.get("analysis")
    if not isinstance(analysis, dict):
        return None
    targets = analysis.get("目标")
    if not isinstance(targets, list) or len(targets) != 1 or not isinstance(targets[0], dict):
        return None
    return targets[0]


def generate_timing_candidates(
    chart: dict[str, Any],
    inquiry: Inquiry | ProfessionalTimingInquiry,
    candidate_decision: dict[str, Any],
    strength_chain: dict[str, Any],
) -> dict[str, Any]:
    """Generate bounded timing windows without turning them into event predictions."""

    if candidate_decision.get("schema_version") != USE_CANDIDATES_SCHEMA:
        raise TimingCandidatesError("unknown or missing 04B result schema")
    if candidate_decision.get("rule_version") != USE_CANDIDATES_RULESET:
        raise TimingCandidatesError("unknown or missing 04B ruleset")
    if strength_chain.get("schema_version") != STRENGTH_CHAIN_SCHEMA:
        raise TimingCandidatesError("unknown or missing 04C result schema")
    if strength_chain.get("rule_version") != STRENGTH_CHAIN_RULESET:
        raise TimingCandidatesError("unknown or missing 04C ruleset")
    replayed = evaluate_strength_chain(chart, candidate_decision)
    if strength_chain != replayed:
        raise TimingCandidatesError("04C result does not replay against chart and 04B decision")

    scene = _scene_payload(inquiry)
    if not strength_chain.get("final_decision", {}).get("can_enter_04d"):
        return {
            "schema_version": TIMING_CANDIDATES_SCHEMA,
            "rule_version": TIMING_CANDIDATES_RULESET,
            "source_state": SOURCE_STATE,
            "status": "not_evaluated",
            "scene": scene,
            "targets": [],
            "candidates": [],
            "conflicts": [],
            "insufficient_conditions": [],
            "final_decision": {
                "can_enter_04e": False,
                "reason": "04C did not authorize timing evaluation",
            },
        }

    if isinstance(inquiry, ProfessionalTimingInquiry):
        question_time = _local(inquiry.question_time)
        deadline = _local(inquiry.window_end)
    else:
        question_time = _local(inquiry.timing.question_proposed_at)
        deadline = _local(inquiry.observation_deadline)
    pillar_date, month_branch, day_branch, void = _environment(chart)
    if pillar_date != _pillar_date(question_time):
        raise TimingCandidatesError("inquiry time and chart sexagenary date do not match")
    lines = _normalized_lines(chart)

    targets: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    insufficient_conditions: list[dict[str, Any]] = []
    strength_sections = strength_chain.get("event")
    decision_sections = candidate_decision.get("event")
    if not isinstance(strength_sections, list) or not isinstance(decision_sections, list):
        raise TimingCandidatesError("04B/04C event sections are invalid")
    for decision_section in decision_sections:
        if not isinstance(decision_section, dict):
            raise TimingCandidatesError("invalid 04B event entry")
        role = str(decision_section.get("role") or "")
        selection = _require_dict(decision_section.get("selection"), "04B event lacks selection")
        strength_target = next(
            (
                item
                for item in (
                    _matching_strength_target(section, role)
                    for section in strength_sections
                    if isinstance(section, dict)
                )
                if item is not None
            ),
            None,
        )
        if strength_target is None:
            raise TimingCandidatesError(f"04C event target missing for role {role}")
        position = strength_target.get("用神爻位")
        if position is None:
            targets.append(
                {
                    "role": role,
                    "status": "no_applicable_candidate",
                    "reason": "calendar substitute has no line position; 04D does not fake timing",
                }
            )
            continue
        root = _require_dict(
            _require_dict(strength_target.get("生克裁决"), "04C target lacks decision").get(
                "用神根气"
            ),
            "04C target lacks root state",
        )
        unresolved = [
            item
            for item in strength_chain.get("unresolved_paths") or []
            if isinstance(item, dict) and item.get("role") == role
        ]
        condition_state = {
            "strength_chain_status": strength_chain.get("status"),
            "root_state": root.get("状态"),
            "unresolved_paths": deepcopy(unresolved),
            "timing_is_not_outcome_resolution": True,
        }
        if root.get("状态") == "insufficient_evidence":
            insufficient_conditions.append(
                {
                    "role": role,
                    "type": "use_spirit_root_evidence_insufficient",
                    "root_state": root.get("状态"),
                    "effect": (
                        "candidate windows remain conditional and cannot supply the "
                        "missing strength evidence"
                    ),
                }
            )
        if unresolved or root.get("状态") in {
            "mixed_unresolved",
            "weak_unresolved",
        }:
            conflicts.append(
                {
                    "role": role,
                    "type": "bounded_strength_or_path_unresolved",
                    "root_state": root.get("状态"),
                    "unresolved_paths": deepcopy(unresolved),
                    "effect": "candidates remain conditional and do not resolve the conflict",
                }
            )
        rules = _target_rules(
            chart, lines, int(position), month_branch, day_branch, void
        )
        target_candidates = _materialize_rules(
            rules,
            pillar_date=pillar_date,
            day_branch=day_branch,
            question_time=question_time,
            deadline=deadline,
            role=role,
            position=int(position),
            condition_state=condition_state,
        )
        candidates.extend(target_candidates)
        targets.append(
            {
                "role": role,
                "selection": deepcopy(selection.get("最终裁决")),
                "selected_line_position": position,
                "status": (
                    "candidates_generated"
                    if target_candidates
                    else "no_applicable_candidate"
                ),
                "rule_count": len(rules),
                "candidate_count": len(target_candidates),
                "current_condition": condition_state,
            }
        )

    inside = [
        item
        for item in candidates
        if item["deadline_state"] != "outside_observation_deadline"
    ]
    outside = [
        item
        for item in candidates
        if item["deadline_state"] == "outside_observation_deadline"
    ]
    horizon_days = (deadline - question_time).total_seconds() / 86400
    if conflicts and candidates:
        status = "candidates_with_bounded_unresolved"
    elif insufficient_conditions and candidates:
        status = "candidates_with_condition_insufficient"
    elif inside:
        status = "candidates_within_observation_window"
    elif outside:
        status = "candidates_outside_observation_window"
    elif insufficient_conditions:
        status = "condition_insufficient"
    else:
        status = "no_applicable_candidate"
    return {
        "schema_version": TIMING_CANDIDATES_SCHEMA,
        "rule_version": TIMING_CANDIDATES_RULESET,
        "period_source": PERIOD_SOURCE,
        "source_state": SOURCE_STATE,
        "status": status,
        "scene": scene,
        "window_policy": {
            "timezone": host_time.snapshot()["resolved"]["place"]["timezone"] if host_time.snapshot() else "UTC+8",
            "day_boundary": "23:00_start_of_next_sexagenary_day",
            "horizon_days": horizon_days,
            "horizon_band": (
                "near_upto_31_days"
                if horizon_days <= 31
                else "medium_32_366_days"
                if horizon_days <= 366
                else "far_over_366_days"
            ),
            "classical_far_near_remapping": (
                "near_day_far_month_year_named_classical_reading_not_automatic_verdict"
            ),
            "month_boundary": host_time.PROTOCOL if host_time.snapshot() else "solar_jie_minute_from_audited_calendar_provider",
        },
        "targets": targets,
        "candidates": candidates,
        "conflicts": conflicts,
        "insufficient_conditions": insufficient_conditions,
        "summary": {
            "within_or_partial": len(inside),
            "outside_deadline": len(outside),
            "day_granularity": sum(item["granularity"] == "day" for item in candidates),
            "month_granularity": sum(item["granularity"] == "month" for item in candidates),
            "counts_are_inventory_only": True,
        },
        "final_decision": {
            "can_enter_04e": True,
            "timing_candidates_are_predictions": False,
            "candidate_absence_is_a_valid_result": not candidates,
            "deadline_filters_do_not_change_the_chart": True,
        },
        "replay": {
            "deterministic": True,
            "candidate_ruleset": USE_CANDIDATES_RULESET,
            "strength_ruleset": STRENGTH_CHAIN_RULESET,
            "source_rule_reused": "liuyao_judgment._period_items",
        },
    }
