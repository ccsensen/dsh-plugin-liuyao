"""Ordered page data for the five Liuyao prototype artboards."""

from __future__ import annotations

from .liuyao_customer_reading import (
    cast_time_text,
    customer_reading,
    evolution_conclusion,
    hexagram_hint,
    interval_text,
    overview_cards,
    primary_window_text,
    target_time_text,
    timing_conclusion,
    timing_graph_summary,
)
from .liuyao_frontend_use import FrontendUseContext, project_use
from .liuyao_page_content import (
    APPLICATION_RULES,
    application_copy,
    application_source,
    basis_topic_rows,
    citation_heading,
    citation_page_text,
    factor_path_copy,
    hexagram_keywords,
    key_element_copy,
    keyword_source,
    movement_effects,
    rating_months,
    relation_copy,
    relation_judgment,
    timing_basis_rows,
    timing_node_rows,
    timing_window_evidence,
    visible_citations,
)

WINDOW_ROLES = {"primary": "主窗口", "runner-up": "次选", "follow-up": "跟进"}


def _fields(**values):
    """Omit unavailable optional fields while preserving the displayed order."""
    return {key: value for key, value in values.items() if value}


def _line(rows, side):
    return [
        {"position": row[side]["displayName"], "glyph": row[side]["glyph"]}
        for row in rows
    ]


def _anchors(plate):
    lines = {row["lineId"]: row["primary"] for row in plate["lines"]}
    result = {}
    for role in ("shi", "ying"):
        row = lines[plate["roles"][role]["lineId"]]
        result[role] = f"{row['displayName']}（{row['relativeDisplay']}）"
    return result


def _overview(view, rows):
    source = view["question"]["source"]["value"] or {}
    question = _fields(
        text=view["question"]["text"]["value"],
        source=source.get("label"),
        cast=cast_time_text(view["cast"]),
        targetTime=target_time_text(view["targetTime"]),
        followup=view["customerReading"]["missingInput"],
    )
    plate = view["plate"]
    target = (view["useAnalysis"]["event"]["target"]["value"] or {}).get("display")
    chart = _fields(
        primary={"name": plate["primary"]["name"], "lines": _line(rows, "primary")},
        movingLines=[
            {
                "position": row["primary"]["displayName"],
                "relative": row["primary"]["relativeDisplay"],
                "direction": row["polarityChange"]["label"],
            }
            for row in plate["lines"] if row["moving"]
        ],
        changed={"name": plate["changed"]["name"], "lines": _line(rows, "changed")},
        **_anchors(plate),
        useTarget=target,
    )
    cards = overview_cards(view)
    if window := cards.get("keyTime", {}).get("window"):
        cards["keyTime"]["window"] = primary_window_text(window)
    return {"question": question, "chart": chart, **cards}


def _hexagram(view, rows, refs):
    plate = view["plate"]
    chart = {}
    for side in ("primary", "changed"):
        hexagram = plate[side]
        keywords, _, locator = hexagram_keywords(hexagram)
        chart[side] = _fields(
            name=hexagram["name"], keywords=keywords,
            keywordSource=keyword_source(locator) if locator else None,
            lines=[
                _fields(
                    position=row[side]["displayName"], relative=row[side]["relativeDisplay"],
                    glyph=row[side]["glyph"], spirit=row["sixSpirit"],
                    moving=True if side == "primary" and row["moving"] else None,
                )
                for row in rows
            ],
        )
    chart.update(_anchors(plate))
    najia = [
        {
            "position": row["primary"]["displayName"],
            "primary": {k: row["primary"][k] for k in ("branchElement", "najia")},
            "primaryKinship": row["primary"]["relative"],
            "spirit": row["sixSpirit"],
            "motion": row["motionLabel"],
            "changed": {k: row["changed"][k] for k in ("branchElement", "najia")},
            "changedKinship": row["changed"]["relative"],
        }
        for row in rows
    ]
    use = view["useAnalysis"]
    target = use["event"]["target"]
    aspects = _anchors(plate) | {
        "use": (target["value"] or {}).get("display"),
        "day": plate["day"]["display"], "month": plate["month"]["display"],
    }
    text = key_element_copy(view)
    slots = {
        "use": target, "day": use["factors"]["dayEffect"], "month": use["factors"]["monthEffect"],
    }
    elements = {
        key: _fields(
            value=value, explanation=text[copy_key],
            citationIds=refs(slots.get(key, {}).get("evidenceIds", ())),
        )
        for (key, value), copy_key in zip(
            aspects.items(), ("shiMeaning", "yingMeaning", "useBasis", "dayEffect", "monthEffect"),
            strict=True,
        )
        if value or text[copy_key]
    }
    return _fields(
        chart=chart, najiaAndKinship=najia, keyElements=elements,
        hint=view["hexagram"]["hint"].get("text") or hexagram_hint(view),
    )


def _line_text(slot, known):
    cid = slot["citationId"]
    if cid in known:
        return {"text": slot["value"], "citationId": cid}
    if slot["status"] == "source_pending":
        return {"status": "出处待核"}
    return None


def _evolution(view, refs, known):
    use = view["useAnalysis"]
    target = use["event"]["target"]
    factors = use["factors"]
    plate, evolution, reading = view["plate"], view["evolution"], view["customerReading"]
    copy = key_element_copy(view, include_season=False)
    analysis = _fields(
        target=(target["value"] or {}).get("display"), explanation=copy["useBasis"],
        conclusion=reading["useConclusion"],
    )

    def factor_view(key, value, explanation=None):
        return _fields(
            value=value, explanation=explanation, citationIds=refs(factors[key]["evidenceIds"]),
        ) if value or explanation else None

    season = factors["seasonSupport"]["value"] or {}
    strength = factors["strength"]["value"] or {}
    root = factors["rootSupport"]
    support, _ = factor_path_copy(use, "externalSupport", "生助")
    restraint, _ = factor_path_copy(use, "restraint", "克制")
    analysis.update(_fields(
        day=factor_view("dayEffect", plate["day"]["display"], copy["dayEffect"]),
        month=factor_view("monthEffect", plate["month"]["display"], copy["monthEffect"]),
        strength=factor_view("strength", (
            strength.get("label") if factors["strength"]["status"] == "ready"
            else f"月令{season['fiveState']}" if season.get("fiveState") else None
        )),
        season=factor_view("seasonSupport", season.get("label")),
        root=factor_view("rootSupport", (root["value"] or {}).get("label"))
        if root["status"] == "ready" else None,
        support=factor_view("externalSupport", support),
        restraint=factor_view("restraint", restraint),
    ))

    indexed = {row["lineId"]: row for row in plate["lines"]}
    effects = movement_effects(view)
    movements = []
    for row in evolution["movingLines"]:
        line = indexed[row["lineId"]]
        old, new = line["primary"], line["changed"]
        effect = row["polarityChange"]["label"]
        if applies := effects.get(row["lineId"]):
            effect += f"，{applies}。"
        movements.append(_fields(
            position=f"{old['displayName']} → {new['displayName']}",
            kinship=f"{old['relativeDisplay']} → {new['relativeDisplay']}",
            spirit=row["sixSpirit"],
            primaryLineText=_line_text(row["primaryLineText"], known),
            changedLineText=_line_text(row["changedLineText"], known),
            effect=effect, citationIds=refs(row["reading"]["evidenceIds"]),
        ))
    roles = evolution["shiYing"]
    facts = evolution["facts"]
    shi_ying = _fields(
        shi=_fields(value=roles["shi"]["label"], explanation=copy["shiMeaning"]),
        ying=_fields(value=roles["ying"]["label"], explanation=copy["yingMeaning"]),
        explanation="".join(relation_copy(view, facts[fid], roles_only=True)
                            for fid in roles["relationIds"]),
    )
    seen, relations = set(), []
    for group in evolution["groups"].values():
        for fid in group["relationIds"]:
            if fid in seen:
                continue
            seen.add(fid)
            fact = facts[fid]
            grade, reason, extra = relation_judgment(view, fact)
            if grade in ("有利", "不利"):
                relations.append(_fields(
                    category=group["label"], relation=relation_copy(view, fact), rating=grade,
                    explanation=reason, citationIds=refs((*fact["evidenceIds"], *extra)),
                ))
    return _fields(
        useAnalysis=analysis, movingLines=movements, shiYing=shi_ying,
        relations=_fields(conclusion=reading["relationshipConclusion"], rows=relations),
        conclusion=reading.get("evolutionConclusion") or evolution_conclusion(view),
    )


def _timing(view, refs):
    timing, reading = view["timing"], view["customerReading"]
    windows = timing["windows"]
    primary = windows.get(timing["primaryWindowId"])
    conclusion = reading.get("timingConclusion") or timing_conclusion(view)
    observation = (timing["observation"] or {}).get("effective")
    months = {}
    marks = rating_months(timing, observation)
    if any(marks.values()):
        for (year, month), entries in marks.items():
            months.setdefault(year, []).append(_fields(
                month=f"{month}月",
                windows=[
                    _fields(
                        windowId=window["windowId"], label=label, rating=group["rating"],
                        role=WINDOW_ROLES.get(order),
                    )
                    for window, group, label, order in entries
                ],
            ))
    nodes = [
        _fields(
            windowId=row["windowId"], time=interval_text(row["time"]), rating=row["rating"],
            basis=_fields(
                text=row["basis"],
                citationIds=refs(
                    ref for window in members for ref in timing_window_evidence(window)
                ),
            ),
            possibleOutcome=row["possibleOutcome"],
        )
        for row, members in timing_node_rows(timing)
    ]
    return _fields(
        conclusion=_fields(
            text=conclusion, primaryWindow=primary_window_text(primary) if primary else None,
            rating=primary["strength"]["value"] if primary else None,
        ) if conclusion else None,
        windowAnalysis=_fields(
            years=[{"year": f"{year}年", "months": values} for year, values in months.items()],
            explanation=reading.get("timingGraphSummary") or timing_graph_summary(timing),
        ),
        keyNodes=nodes,
        judgmentBasis=[
            _fields(number=index, topic=item["label"], explanation=text, detailId=item["id"])
            for index, (item, text) in enumerate(timing_basis_rows(view), 1)
        ],
    )


def _basis(view, originals, known):
    basis = view["basis"]
    lookup = {item["citationId"]: item for item in basis["citations"]}
    rules = [
        item for item in basis["applications"] if item["topicId"] in APPLICATION_RULES
    ]

    def detail_row(item, result, note):
        ids = [cid for cid in dict.fromkeys(item["citationIds"]) if cid in known]
        quoted = next((cid for cid in ids if result == lookup[cid]["original"]["value"]), None)
        if quoted:
            result = {"text": result, "citationId": quoted}
            ids.remove(quoted)
        return _fields(item=item["label"], result=result, explanation=note, citationIds=ids)

    def related_entry(topic):
        entry = next((lookup[cid] for cid in topic["citationIds"] if cid in known), None)
        if entry:
            return {
                "title": citation_heading(entry["metadata"]),
                "original": entry["original"]["value"],
                "citationId": entry["citationId"],
            }
        return None

    def citation_source(metadata):
        return _fields(
            book=metadata["book"], author=metadata["author"], edition=metadata["edition"],
            volume=metadata["volume"], page=citation_page_text(metadata),
            entry=metadata["entry"], url=metadata["url"],
        )

    return {
        "summary": {
            "books": list(dict.fromkeys(item["metadata"]["book"] for item in originals)),
            "rules": [item["label"] for item in rules],
            "topics": [topic["label"] for topic in basis["topics"]],
            "citationCount": len(originals),
        },
        "keyRules": [
            _fields(
                dimension=item["label"], source=application_source(item, lookup),
                application=application_copy(view, item["topicId"]), detailId=item["topicId"],
            )
            for item in rules
        ],
        "detail": [
            _fields(
                id=topic["id"], label=topic["label"],
                rows=[
                    detail_row(item, result, note)
                    for item, result, note in basis_topic_rows(view, topic)
                ],
                relatedEntry=related_entry(topic),
            )
            for topic in basis["topics"]
        ],
        "completeCitations": [
            _fields(
                id=item["citationId"], title=item["title"], original=item["original"]["value"],
                paraphrase=item["paraphrase"]["value"],
                source=citation_source(item["metadata"]),
            )
            for item in originals
        ],
    }


def project_prototype(view):
    """Emit only rendered page fields and the references their interactions use."""
    if "useAnalysis" not in view:
        use = project_use(None, view["plate"], view["chartSha256"], FrontendUseContext())
        view = {**view, "useAnalysis": use}
    if "customerReading" not in view:
        view = {**view, "customerReading": customer_reading(view)}
    plate = view["plate"]
    indexed = {row["lineId"]: row for row in plate["lines"]}
    rows = [indexed[line_id] for line_id in plate["displayLineIds"]]
    originals = visible_citations(view["basis"])
    known = {item["citationId"] for item in originals}
    bindings = view["basis"]["citationIdsByEvidenceId"]

    def refs(evidence_ids):
        return list(dict.fromkeys(
            cid for evidence in evidence_ids for cid in bindings.get(evidence, ()) if cid in known
        ))

    return {
        "overview": _overview(view, rows),
        "hexagram": _hexagram(view, rows, refs),
        "evolution": _evolution(view, refs, known),
        "timing": _timing(view, refs),
        "basis": _basis(view, originals, known),
    }
