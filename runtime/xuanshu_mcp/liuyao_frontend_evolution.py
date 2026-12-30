"""Project frozen movement, relationships and readings for the three chart pages."""

from __future__ import annotations

from typing import Any

from .liuyao_frontend_use import field
from liuyao.assets import reading_copy

_COPY = reading_copy("evolution")

EVOLUTION_VERSION = "liuyao_frontend_evolution_v1"
GROUP_LABELS = {
    "use_shi": "用神与世爻",
    "use_ying": "用神与应爻",
    "moving_use": "动爻与用神",
    "calendar_use": "日月对用神",
}
QUALIFICATION_LABELS = {
    "effective": "有对应作用路径",
    "inactive": "路径未成立",
    "blocked": "路径受阻",
    "unresolved": "作用待定",
    "structure_only": "卦面关系",
}
CALENDAR = {"day": "日辰", "month": "月建"}


def _operand(line: dict[str, Any], side: str = "primary") -> dict[str, Any]:
    value = line[side]
    return {
        "ref": line["lineId"],
        "side": side,
        "position": line["position"],
        "label": f"{value['displayName']}（{value['relativeDisplay']}）",
        "branch": value["branch"],
        "element": value["element"],
    }


def _calendar_operand(plate: dict[str, Any], key: str) -> dict[str, Any]:
    value = plate[key]
    return {
        "ref": value["calendarId"],
        "side": "calendar",
        "position": None,
        "label": CALENDAR[key] + value["display"],
        "branch": value["branch"],
        "element": value["element"],
    }


def _line_label(position: int) -> str:
    return f"{position}爻"


class _Relations:
    def __init__(self, chart: dict[str, Any], view: dict[str, Any]) -> None:
        self.chart = chart
        self.plate = view["plate"]
        self.use = view.get("useAnalysis")
        self.evidence: dict[str, Any] = {}
        self.facts: dict[str, Any] = {}
        self.by_id = {row["lineId"]: row for row in self.plate["lines"]}
        self.basic = chart["基础关系事实"]
        self.advanced = chart["高级关系事实"]["关系图"]

    def record(self, fact_id: str, path: str, rule: str, raw: Any) -> str:
        ref = f"evolution.{fact_id}"
        self.evidence[ref] = {"id": ref, "path": path, "rule": rule, "facts": raw}
        return ref

    def relation(
        self,
        fact_id: str,
        source: dict[str, Any],
        target: dict[str, Any],
        relation: str,
        direction: str,
        ref: str,
        *,
        qualification: str,
        condition: Any = None,
        order: Any = None,
        action: dict[str, Any] | None = None,
    ) -> str:
        refs = [ref]
        if action:
            refs.append(action["evidenceId"])
        state = action["status"] if action else qualification
        label = QUALIFICATION_LABELS.get(state, "作用待定")
        if relation == "同行":
            mark = f"与{target['label']}同五行"
        elif direction == "bidirectional" and relation in ("合", "冲", "害"):
            mark = f"与{target['label']}相{relation}"
        else:
            mark = f"{relation}{target['label']}"
        text = f"{source['label']}{mark}。"
        reason = _COPY["relation"]
        if action:
            reason = {
                "effective": _COPY["relation_2"],
                "blocked": "现有规则登记此路径受阻，具体中断条件见依据。",
                "inactive": "现有规则判此路径未成立，原因见依据。",
            }.get(state, "路径资格仍待判，具体前提见依据。")
        self.facts[fact_id] = {
            "factId": fact_id,
            "source": source,
            "target": target,
            "relation": relation,
            "direction": direction,
            "text": text,
            "condition": condition,
            "qualification": qualification,
            "order": order,
            "action": action,
            "effect": field(state, label, reason, tuple(refs)),
            "reading": field("conditional", reason, refs=tuple(refs)),
            "evidenceIds": refs,
        }
        return fact_id

    def action(
        self,
        source: dict[str, Any],
        target: dict[str, Any],
        verb: str,
    ) -> dict[str, Any] | None:
        if not self.use or verb not in ("生", "克") or target["side"] != "primary":
            return None
        selected = self.use["event"]["targetRefs"]
        if selected != [target["ref"]]:
            return None
        if source["side"] == "calendar":
            key = next(k for k in CALENDAR if self.plate[k]["calendarId"] == source["ref"])
            name = CALENDAR[key]
        else:
            role = "元神" if verb == "生" else "忌神"
            name = f"{role}爻{source['position']}"
        evidence_id = "event.externalSupport" if verb == "生" else "event.restraint"
        proof = self.use["evidence"].get(evidence_id)
        if proof:
            for path in proof["facts"]:
                if path["源"] == name and path["目标"] == "用神" and path["关系"] == verb:
                    return {
                        "status": path["状态"],
                        "evidenceId": evidence_id,
                        "conditions": path["前提"],
                        "limits": path["中断点"],
                    }
        return None

    def branches(self, operands: dict[str, dict[str, Any]]) -> list[str]:
        refs = []
        for raw in self.advanced["合冲刑害"]:
            first, second = raw["参与方"]
            if first not in operands or second not in operands:
                continue
            fid = raw["fact_id"]
            ref = self.record(
                fid,
                f"高级关系事实.关系图.合冲刑害[{fid}]",
                raw["来源规则"],
                raw,
            )
            refs.append(
                self.relation(
                    fid,
                    operands[first],
                    operands[second],
                    raw["关系"],
                    raw["条件"]["方向语义"],
                    ref,
                    qualification=raw["资格"]["状态"],
                    condition=raw["条件"],
                    order=raw["顺序"],
                )
            )
        return refs

    def pair(self, a: dict[str, Any], b: dict[str, Any]) -> list[str]:
        if a["ref"] == b["ref"]:
            return []
        if a["side"] == "calendar" or b["side"] == "calendar":
            calendar, line = (a, b) if a["side"] == "calendar" else (b, a)
            return self.calendar_pair(calendar, line)
        operands = {a["position"]: a, b["position"]: b}
        refs = []
        for index, raw in enumerate(self.basic["动静生克"]):
            first, second = raw["参与爻"]
            if {first, second} != operands.keys():
                continue
            fid = f"elements-{first}-{second}"
            ref = self.record(fid, f"基础关系事实.动静生克[{index}]", raw["来源规则"], raw)
            source, target = operands[first], operands[second]
            refs.append(
                self.relation(
                    fid,
                    source,
                    target,
                    raw["关系"],
                    "directed",
                    ref,
                    qualification="structure_only",
                    action=self.action(source, target, raw["关系"]),
                )
            )
        if a["element"] == b["element"]:
            first, second = sorted((a, b), key=lambda row: row["position"])
            positions = (first["position"], second["position"])
            fid = f"same-element-{positions[0]}-{positions[1]}"
            ref = self.record(
                fid,
                "静态卦盘.爻",
                "same_element_identity",
                {
                    "爻位": list(positions),
                    "五行": first["element"],
                },
            )
            refs.append(
                self.relation(
                    fid,
                    first,
                    second,
                    "同行",
                    "bidirectional",
                    ref,
                    qualification="structure_only",
                )
            )
        refs.extend(self.branches({_line_label(k): v for k, v in operands.items()}))
        return refs

    def calendar_pair(self, calendar: dict[str, Any], line: dict[str, Any]) -> list[str]:
        key = next(k for k in CALENDAR if self.plate[k]["calendarId"] == calendar["ref"])
        pos = line["position"]
        label = CALENDAR[key]
        raw = self.basic["爻"][pos - 1][f"{label}作用"]
        verb = raw["关系"]
        source, target = calendar, line
        if verb in ("受生", "受克"):
            verb = verb[1:]
            source, target = line, calendar
        fid = f"elements-{key}-{pos}"
        ref = self.record(
            fid,
            f"基础关系事实.爻[{pos - 1}].{label}作用",
            raw["来源规则"],
            raw,
        )
        refs = [
            self.relation(
                fid,
                source,
                target,
                verb,
                "bidirectional" if verb == "同行" else "directed",
                ref,
                qualification="structure_only",
                action=self.action(source, target, verb),
            )
        ]
        refs.extend(self.branches({label: calendar, _line_label(pos): line}))
        return refs

    def moving_lines(self) -> list[dict[str, Any]]:
        rows = []
        for line_id in self.plate["movingLineIds"]:
            row = self.by_id[line_id]
            pos = row["position"]
            primary, changed = _operand(row), _operand(row, "changed")
            raw_change = self.chart["动变对应"]["爻"][pos - 1]
            ref = self.record(
                f"line-change-{pos}",
                f"动变对应.爻[{pos - 1}]",
                self.chart["动变对应"]["rule_version"],
                raw_change,
            )
            static = self.chart["静态卦盘"]
            static_ref = self.record(
                f"static-line-{pos}", f"静态卦盘.爻[{pos - 1}]",
                static["schema_version"], static["爻"][pos - 1],
            )
            matches = [raw for raw in self.advanced["动变"] if f"本卦{pos}爻" in raw["参与方"]]
            ids = []
            refs = [ref, static_ref]
            for raw in matches:
                fid = raw["fact_id"]
                basis = self.record(fid, f"高级关系事实.关系图.动变[{fid}]", raw["来源规则"], raw)
                refs.append(basis)
                source, target = primary, changed
                if raw["关系"].startswith("回头"):
                    source, target = changed, primary
                ids.append(
                    self.relation(
                        fid,
                        source,
                        target,
                        raw["关系"],
                        "bidirectional" if raw["关系"] in ("回头合", "回头冲") else "directed",
                        basis,
                        qualification=raw["资格"]["状态"],
                        condition=raw["条件"],
                        order=raw["顺序"],
                    )
                )
            text = f"{primary['label']}变为{changed['label']}。{row['polarityChange']['label']}。"
            if matches:
                text += (
                    "卦面命中"
                    + "、".join(raw["关系"] for raw in matches)
                    + _COPY["moving_lines"]
                )
            line_text = field("source_pending", reason="此爻的经文与出处待核。")
            rows.append(
                {
                    "lineId": line_id,
                    "position": pos,
                    "primary": primary,
                    "changed": changed,
                    "sixSpirit": row["sixSpirit"],
                    "polarityChange": row["polarityChange"],
                    "primaryLineText": line_text,
                    "changedLineText": dict(line_text),
                    "relationIds": ids,
                    "evidenceIds": refs,
                    "reading": field(
                        "conditional" if matches else "facts_only", text, refs=tuple(refs)
                    ),
                }
            )
        return rows

    def groups(self, shi: dict[str, Any], ying: dict[str, Any]) -> dict[str, Any]:
        def group(key: str, ids: list[str], state: str, reason: str | None) -> dict[str, Any]:
            return {
                "label": GROUP_LABELS[key],
                "relationIds": list(dict.fromkeys(ids)),
                "status": "ready" if ids else state,
                "reason": None if ids else reason,
            }

        event = self.use["event"] if self.use else None
        if not event or event["target"]["status"] != "ready":
            reason = event["target"]["reason"] if event else "需要提供本题取用语义。"
            return {k: group(k, [], "needs_use", reason) for k in GROUP_LABELS}

        sources = event["target"]["value"]["sources"]
        calendars = [_calendar_operand(self.plate, key) for key in CALENDAR]
        targets = [
            _operand(self.by_id[source["lineId"]])
            if source["lineId"]
            else next(cal for cal in calendars if cal["ref"] == source["calendarId"])
            for source in sources
        ]
        pairs = {
            "use_shi": [(target, shi) for target in targets],
            "use_ying": [(target, ying) for target in targets],
            "moving_use": [
                (_operand(self.by_id[line_id]), target)
                for line_id in self.plate["movingLineIds"]
                for target in targets
            ],
            "calendar_use": [
                (cal, target)
                for cal in calendars
                for target in targets
                if target["side"] == "primary"
            ],
        }
        absent = {
            "use_shi": _COPY["groups"],
            "use_ying": _COPY["groups_2"],
            "moving_use": _COPY["groups_3"]
            if self.plate["movingLineIds"]
            else _COPY["groups_4"],
            "calendar_use": _COPY["groups_5"],
        }
        return {
            key: group(
                key,
                [fid for a, b in entries for fid in self.pair(a, b)],
                "not_applicable",
                absent[key],
            )
            for key, entries in pairs.items()
        }


def project_evolution(chart: dict[str, Any], view: dict[str, Any]) -> dict[str, Any]:
    rel = _Relations(chart, view)
    plate = rel.plate
    moving = rel.moving_lines()
    shi, ying = (_operand(rel.by_id[plate["roles"][role]["lineId"]]) for role in ("shi", "ying"))
    role_ids = rel.pair(shi, ying)
    groups = rel.groups(shi, ying)
    anchors = rel.record(
        "anchors",
        "静态卦盘.爻",
        "liuyao_najia_primary_palace_v2",
        {"世爻": shi, "应爻": ying},
    )
    chart_ref = rel.record(
        "hexagrams",
        "本卦 / 之卦 / 动爻",
        "portable_chart",
        {
            "本卦": plate["primary"]["name"],
            "之卦": plate["changed"]["name"],
            "动爻": list(plate["movingLineIds"]),
        },
    )
    change_refs = (chart_ref, *(ref for item in moving for ref in item["evidenceIds"]))
    move_text = (
        f"本卦{plate['primary']['name']}。{view['overview']['movingSummary']}，"
        f"变卦为{plate['changed']['name']}。"
        if moving
        else f"本卦{plate['primary']['name']}，六爻皆静，变卦与本卦相同。"
    )
    has_transformations = any(item["relationIds"] for item in moving)
    for item in moving:
        matches = "、".join(rel.facts[fid]["relation"] for fid in item["relationIds"])
        if matches:
            move_text += (
                f"{item['primary']['label']}变{item['changed']['label']}，卦面见{matches}。"
            )
    movement_limit = _COPY["project_evolution"] if has_transformations else ""
    role_text = _COPY["project_evolution_2"].format(shi['label'], ying['label'])
    role_text += "".join(rel.facts[fid]["text"] for fid in role_ids)
    role_refs = (anchors, *(ref for fid in role_ids for ref in rel.facts[fid]["evidenceIds"]))
    structural = tuple(dict.fromkeys((*change_refs, *role_refs)))
    use = view.get("useAnalysis")
    event = use["event"]["target"] if use else None
    if use and event and event["status"] == "ready":
        selected = event["value"]["display"]
        strength = use["factors"]["strength"]
        state = strength["value"]
        condition = state["label"] if state else strength["reason"]
        suffix = f"本题取{selected}。{condition.rstrip('。')}。"
        if use["factors"]["rootSupport"]["status"] == "unresolved":
            suffix += _COPY["project_evolution_3"]
        elif strength["status"] == "not_applicable":
            suffix += _COPY["project_evolution_4"]
        else:
            suffix += _COPY["project_evolution_5"]
        action_facts = {
            fid: rel.facts[fid]
            for group in groups.values()
            for fid in group["relationIds"]
            if rel.facts[fid]["action"]
        }
        for fact in action_facts.values():
            suffix += fact["text"] + fact["effect"]["reason"]
        refs = tuple(
            dict.fromkeys(
                (
                    *structural,
                    *event["evidenceIds"],
                    *strength["evidenceIds"],
                    *use["factors"]["rootSupport"]["evidenceIds"],
                    *(ref for fact in action_facts.values() for ref in fact["evidenceIds"]),
                )
            )
        )
        status = "conditional"
    else:
        reason = event["reason"] if event else "需先明确本题取用语义。"
        suffix = _COPY["project_evolution_6"].format(reason.rstrip('。'))
        refs = tuple(dict.fromkeys((*structural, *(event["evidenceIds"] if event else ()))))
        status = "unresolved"
    suffix += movement_limit
    outcome = field(status, suffix, refs=refs)
    reading = {
        "overview": field(status, move_text + suffix, refs=refs)
        | {
            "facts": move_text,
            "interpretation": outcome,
            "findingId": "event_reading",
        },
        "hexagram": field(status, move_text + role_text + suffix, refs=refs)
        | {
            "facts": move_text + role_text,
            "interpretation": outcome,
            "findingId": "event_reading",
        },
        "evolution": field(status, move_text + role_text + suffix, refs=refs)
        | {
            "facts": move_text + role_text,
            "interpretation": outcome,
            "findingId": "event_reading",
        },
    }
    return {
        "schemaVersion": EVOLUTION_VERSION,
        "chartSha256": view["chartSha256"],
        "movingLines": moving,
        "movingSummary": field("facts_only", move_text, refs=change_refs),
        "shiYing": {
            "shi": shi,
            "ying": ying,
            "relationIds": role_ids,
            "shiMeaning": view["hexagram"]["keyElements"]["shi"]["meaning"],
            "yingMeaning": view["hexagram"]["keyElements"]["ying"]["meaning"],
            "summary": field("facts_only", role_text, refs=role_refs),
        },
        "groups": groups,
        "facts": rel.facts,
        "evidence": rel.evidence,
        "readings": reading,
    }
