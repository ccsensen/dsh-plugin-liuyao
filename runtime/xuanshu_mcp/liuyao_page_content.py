"""Customer-facing values shared by the Liuyao page JSON and the local preview."""

from liuyao.assets import load_json, reading_copy

import re
from datetime import date, datetime, timedelta

from .liuyao_customer_reading import missing_input_copy, timing_window_reading

_COPY = reading_copy("page")

_PAGE_NOTES = load_json("annotations/page-notes.json")
HEXAGRAM_MEANINGS = {(up, low): (meaning, volume, page) for up, low, meaning, volume, page in _PAGE_NOTES["meanings"]}


ZHOUYI_FACSIMILE = (
    _PAGE_NOTES["facsimile"]
)


def key_element_copy(view, *, include_season=True):
    use = view["useAnalysis"]
    event = use["event"]
    target = event["target"]
    selected = target["value"] or {}
    plate = view["plate"]
    factors = use["factors"]
    consultation = use["consultation"]
    if consultation == "self":
        shi = _COPY["key_element_copy"]
    elif consultation == "proxy":
        shi = _COPY["key_element_copy_2"]
    else:
        shi = ""
    ying = ""
    ying_ref = plate["roles"]["ying"]["lineId"]
    if target["status"] == "ready" and event["targetRefs"] == [ying_ref]:
        ying = (
            _COPY["key_element_copy_3"]
            if event["role"] == "应"
            else _COPY["key_element_copy_4"]
        )

    if target["status"] == "ready":
        if event["decisionCode"] == "calendar_substitute_selected":
            basis = _COPY["key_element_copy_5"]
        elif event["decisionCode"] == "single_visible_selected":
            role = selected["roleLabel"]
            if use["scene"] == "job_application" and event["role"] == "官":
                basis = _COPY["key_element_copy_6"]
            elif event["role"] in ("世", "应"):
                basis = _COPY["key_element_copy_7"].format(role)
            else:
                basis = _COPY["key_element_copy_8"].format(role)
        else:
            basis = _COPY["key_element_copy_9"].format(selected['roleLabel'])
    else:
        basis = missing_input_copy(use)

    copy = {"shiMeaning": shi, "yingMeaning": ying, "useBasis": basis}
    season = factors["seasonSupport"]
    for key, name in (("day", "日辰"), ("month", "月建")):
        effect = factors[f"{key}Effect"]["value"]
        if effect is not None:
            calendar = plate[key]
            source_symbol = calendar["branch"] + calendar["element"]
            candidate = next(
                (
                    item
                    for item in selected.get("sources", [])
                    if item["lineId"] == effect["targetRef"]
                ),
                None,
            )
            focus_symbol = (
                candidate["branch"] + candidate["element"] if candidate else effect["targetElement"]
            )
            source, focus = name + source_symbol, "用神" + focus_symbol
            relation = effect["relation"]
            sentence = {
                "生": f"{source}生{focus}。",
                "克": f"{source}克{focus}。",
                "受生": f"{focus}生{source}。",
                "受克": f"{focus}克{source}。",
                "同行": f"{source}与{focus}同属{effect['sourceElement']}。",
            }[relation]
            if relation == "同行" and source_symbol == focus_symbol:
                sentence = _COPY["key_element_copy_10"].format(name, focus_symbol)
            if include_season and key == "month" and season["status"] == "ready":
                sentence = f"{sentence.rstrip('。')}，按月令用神属{season['value']['fiveState']}。"
        elif event["decisionCode"] == "calendar_substitute_selected":
            sentence = _COPY["key_element_copy_11"].format(name)
        else:
            sentence = ""
        copy[f"{key}Effect"] = sentence
    return copy


def factor_path_copy(use, name, verb):
    # Historical results still carry the original rulings in their evidence rows.
    factor = use["factors"][name]
    paths = use["evidence"].get(f"event.{name}", {}).get("facts", [])
    if not paths:
        return None, factor["status"]

    def source_label(path):
        source = path["源"]
        match = re.fullmatch(r"(元神|忌神)爻([1-6])", source)
        return f"{'初二三四五上'[int(match[2]) - 1]}爻" if match else source

    phrases = []
    labels = {
        "effective": f"能{verb}用神",
        "inactive": _COPY["factor_path_copy"].format(verb),
        "blocked": _COPY["factor_path_copy_2"].format(verb),
    }
    for status, label in labels.items():
        rows = [path for path in paths if path["状态"] == status]
        if not rows:
            continue
        names = "、".join(dict.fromkeys(source_label(path) for path in rows))
        phrases.append(f"{names}{label}。")
    root = use["factors"]["rootSupport"]["value"] or {}
    if verb == "生助" and root.get("rootState") == "rootless":
        phrases.append(_COPY["rootless"])
    state = factor["status"]
    states = {path["状态"] for path in paths}
    if states == {"inactive"}:
        state = "inactive"
    return "".join(phrases), state


def relation_copy(view, fact, *, roles_only=False):
    plate = view["plate"]
    use_refs = view["useAnalysis"]["event"]["targetRefs"]
    roles = {item["lineId"]: item["label"] for item in plate["roles"].values()}
    calendars = {plate["day"]["calendarId"]: "日辰", plate["month"]["calendarId"]: "月建"}

    def label(operand):
        ref, side = operand["ref"], operand["side"]
        symbol = operand["branch"] + operand["element"]
        if side == "calendar":
            suffix = "（代作本题用神）" if ref in use_refs else ""
            return calendars[ref] + symbol + suffix
        if side == "primary" and not roles_only and ref in use_refs:
            role = f"（{roles[ref]}）" if ref in roles else ""
            return f"用神{symbol}{role}"
        if side == "primary" and ref in roles:
            return roles[ref] + symbol
        return operand["label"]

    source, target = label(fact["source"]), label(fact["target"])
    verb = fact["relation"]
    if verb == "同行":
        return f"{source}与{target}同属{fact['source']['element']}。"
    if fact["direction"] == "bidirectional":
        return f"{source}与{target}相{verb}。"
    return f"{source}{verb}{target}。"


def calendar_assessment(view, fact):
    if fact["action"]:
        return None
    use = view["useAnalysis"]
    factors = use["factors"]
    selected = (use["event"]["target"]["value"] or {}).get("sources", ())
    if (
        fact["relation"] == "冲"
        and fact["source"]["ref"] == view["plate"]["month"]["calendarId"]
        and any(
            item["kind"] == "primary_line"
            and item["lineId"] == fact["target"]["ref"]
            and item["baseLineComparison"]["月破"]
            for item in selected
        )
    ):
        return (
            "不利",
            _COPY["month_clash"],
            ("event.profile", "event.restraint"),
        )
    pair = {fact["source"]["ref"], fact["target"]["ref"]}
    for key in ("day", "month"):
        factor = factors[f"{key}Effect"]
        if factor["status"] != "ready" or not factor["value"]:
            continue
        value = factor["value"]
        if pair != {value["sourceRef"], value["targetRef"]}:
            continue
        if key == "day" and value["relation"] == "受克" and fact["relation"] == "克":
            return (
                "无直接影响",
                _COPY["day_control"],
                ("event.day",),
            )
        season = factors["seasonSupport"]
        if (
            key == "month"
            and value["relation"] == fact["relation"] == "同行"
            and season["status"] == "ready"
            and season["value"]
            and season["value"]["receivesSeasonSupport"]
        ):
            root = (factors["rootSupport"]["value"] or {}).get("rootState")
            restraint = (factors["restraint"]["value"] or {}).get("effectiveSources")
            reading = (
                _COPY["season_limited"]
                if root == "rootless" and restraint else _COPY["season_support"]
            )
            return (
                "有利",
                reading,
                ("event.month", "event.season"),
            )
    return None


def relation_judgment(view, fact):
    if assessment := calendar_assessment(view, fact):
        return assessment

    verb = fact["relation"]
    status = fact["effect"]["status"]
    use_refs = view["useAnalysis"]["event"]["targetRefs"]
    affects_use = fact["target"]["ref"] in use_refs
    if verb in ("生", "克"):
        if status == "effective" and affects_use:
            source = "这一爻"
            if fact["source"]["side"] == "calendar":
                source = (
                    "日辰" if fact["source"]["ref"] == view["plate"]["day"]["calendarId"]
                    else "月建"
                )
            if verb == "生":
                return "有利", _COPY["helps"].format(source), ()
            return "不利", _COPY["pressure"].format(source), ()
        if status in ("inactive", "blocked"):
            copy = _COPY["inactive"] if verb == "生" else _COPY["inactive_2"]
            return "无直接影响", copy, ()
        if not affects_use:
            return "无直接影响", _COPY["role"].format(verb), ()
        return "", "", ()
    if verb == "同行":
        if (
            fact["source"]["ref"] == view["plate"]["day"]["calendarId"]
            and fact["source"]["branch"] == fact["target"]["branch"]
        ):
            return "不单独评", _COPY["relation_judgment"], ()
        return "", "", ()
    if fact["effect"]["status"] in ("inactive", "blocked"):
        return "无直接影响", _COPY["relation_judgment_2"].format(verb), ()
    return "", "", ()


APPLICATION_RULES = {
    "use": "按所问事项取用",
    "movement": "动爻与变卦同位对照",
    "calendar": "日月生克与月令旺衰",
    "roles": "按本卦定位世应",
    "changed": "由动爻推变卦",
}


def application_source(item, lookup):
    books = dict.fromkeys(
        citation["metadata"]["book"]
        for cid in item["citationIds"]
        if (citation := lookup[cid])["status"] == "verified_facsimile"
    )
    return "、".join(f"《{book}》" for book in books if book) or APPLICATION_RULES.get(
        item["topicId"], ""
    )


def calendar_judgments(view):
    plate = view["plate"]
    use = view["useAnalysis"]
    factors = use["factors"]
    profile = use["evidence"].get("event.profile", {}).get("facts", {})
    if not profile:
        return {}
    base = profile["状态摘要"]
    clauses = {}
    if plate["day"]["branch"] == profile["地支"]:
        clauses["day"] = _COPY["calendar_judgments"]
    else:
        day = (factors["dayEffect"].get("value") or {}).get("relation")
        if day in {"生", "克"}:
            clauses["day"] = _COPY["calendar_judgments_2"].format(day)
    season = (factors["seasonSupport"].get("value") or {}).get("fiveState")
    if season:
        state = f"月令{season}"
        clauses["season"] = state + _COPY["calendar_judgments_3"] if base.get("月破") else state
    elif base.get("月破"):
        clauses["season"] = "逢月破"
    month = (factors["monthEffect"].get("value") or {}).get("relation")
    if not base.get("月破") and month in {"生", "克"}:
        clauses["month"] = _COPY["calendar_judgments_4"].format(month)
    root = (factors["rootSupport"].get("value") or {}).get("rootState")
    if root == "rootless":
        clauses["root"] = _COPY["calendar_judgments_5"]
    return clauses


def calendar_application(view, *, include_root=True):
    plate = view["plate"]
    dates = f"{plate['day']['ganZhi']}日、{plate['month']['ganZhi']}月。"
    clauses = calendar_judgments(view)
    if not include_root:
        clauses.pop("root", None)
    return dates + ("，".join(clauses.values()) + "。" if clauses else "")


def application_copy(view, topic):
    use = view["useAnalysis"]
    evolution = view["evolution"]
    plate = view["plate"]
    if topic == "use":
        focus = use["event"]["target"]["value"]
        if not focus:
            return view["customerReading"]["missingInput"] or ""
        declared = use["evidence"].get("event.declared_focus", {}).get("facts")
        reason = (
            f"{declared.rstrip('。！？')}，"
            if isinstance(declared, str) and len(declared) <= 20 else ""
        )
        if focus["sources"] and focus["sources"][0]["kind"] == "calendar":
            return _COPY["application_copy"].format(reason)
        return _COPY["application_copy_2"].format(reason, focus['display'].replace(' · ', '', 1))
    if topic == "movement":
        return timing_movement_copy(view)
    if topic == "calendar":
        return calendar_application(view)
    if topic == "roles":
        roles = evolution["shiYing"]
        shi, ying = roles["shi"], roles["ying"]
        text = f"世爻在{shi['label'].split('（', 1)[0]}，应爻在{ying['label'].split('（', 1)[0]}"
        if shi["branch"] == ying["branch"]:
            return f"{text}，同为{shi['branch']}{shi['element']}。"
        if shi["element"] == ying["element"]:
            text += f"，同属{shi['element']}"
        facts = [evolution["facts"][ref] for ref in roles["relationIds"]]
        relation = next((
            fact for fact in facts if fact["relation"] in {"生", "克", "冲", "合"}
        ), None)
        if relation:
            verb = relation["relation"]
            if verb in {"冲", "合"}:
                text += f"，世应相{verb}"
            else:
                source, target = (
                    ("世", "应") if relation["source"]["ref"] == shi["ref"] else ("应", "世")
                )
                text += f"，{source}{verb}{target}"
        return text + "。"
    if topic == "changed":
        before, after = plate["primary"]["name"], plate["changed"]["name"]
        if evolution["movingLines"]:
            return f"本卦{before}，变卦{after}。"
        return f"本卦{before}，六爻皆静。"
    return ""


def movement_effects(view):
    timing = view["timing"]
    primary = timing["windows"].get(timing["primaryWindowId"]) or {}
    policy = (primary.get("strength") or {}).get("productPolicy") or {}
    factors = view["useAnalysis"]["factors"]
    help_lines = (factors["externalSupport"]["value"] or {}).get("effectiveSources") or ()
    control_lines = (factors["restraint"]["value"] or {}).get("effectiveSources") or ()
    effects = {}
    for move in view["evolution"]["movingLines"]:
        if move["lineId"] == primary.get("lineId") and policy.get("stage") == "base_activated":
            effects[move["lineId"]] = _COPY["fills"]
        elif f"元神爻{move['position']}" in help_lines:
            effects[move["lineId"]] = _COPY["supports"]
        elif f"忌神爻{move['position']}" in control_lines:
            effects[move["lineId"]] = _COPY["restrains"]
    return effects


def timing_movement_copy(view):
    phrases = []
    moves = view["evolution"]["movingLines"]
    effects = movement_effects(view)
    for move in moves:
        if effect := effects.get(move["lineId"]):
            old, new = move["primary"], move["changed"]
            name = old["label"].split("（", 1)[0]
            before, after = old["branch"] + old["element"], new["branch"] + new["element"]
            phrases.append(f"{name}{before}动化{after}，{effect}。")
    if phrases:
        return "".join(phrases)
    if moves:
        names = "、".join(move["primary"]["label"].split("（", 1)[0] for move in moves)
        return f"{names}动，变为{view['plate']['changed']['name']}。"
    return "六爻皆静。"


def topic_notes(view):
    use = view["useAnalysis"]
    calendar = calendar_judgments(view)
    day = calendar.get("day")
    month = calendar.get("month") or calendar.get("season")
    profile = use["evidence"].get("event.profile", {}).get("facts") or {}
    if (profile.get("状态摘要") or {}).get("月破"):
        command = view["plate"]["month"]
        month = _COPY["clash"].format(command['branch'], command['element'])
    support = (use["factors"]["externalSupport"]["value"] or {}).get("effectiveSources")
    state_note = calendar.get("root") or (_COPY["support"] if support else None)
    calendar_rows = {"日辰": day, "月建": month, "当前状态": state_note}
    question = use["evidence"].get("event.declared_focus", {}).get("facts")
    if not isinstance(question, str) or not use["event"]["target"]["value"]:
        question = view["customerReading"]["missingInput"]
    moves = view["evolution"]["movingLines"]
    effects = movement_effects(view)
    subject = _COPY["topic_notes"] if use.get("consultation") == "self" else None
    return {
        "use": {"用神": question, **calendar_rows},
        "calendar": calendar_rows,
        "movement": {
            f"{move['primary']['label']} → {move['changed']['label']}": effects.get(move["lineId"])
            for move in moves
        },
        "roles": {"世爻": subject},
    }


def citation_group(item):
    if item["kind"] == "collation_witness":
        return "witness"
    if item["status"] == "verified_facsimile":
        return "original"
    if item["status"] == "source_pending":
        return "pending"
    if item["statusLabel"] == "产品约定":
        return "policy"
    return "rules"


CONFLICT_COPY = {(key, status): (name, note) for key, status, name, note in _PAGE_NOTES["conflicts"]}


def periods_in_observation(timing):
    if priority := timing.get("priority"):
        return sorted(
            [*priority["tiers"]["within"], *priority["tiers"]["partial"]], key=bounds
        )
    # Some saved pages predate the grouping by dates.
    return group_windows(w for w in timing["windows"].values() if w["deadline"]["overlap"])


def group_windows(windows):
    periods = {}
    for window in windows:
        group = periods.setdefault(bounds(window), {
            "deadline": window["deadline"], "rating": window["strength"]["value"],
            "windowIds": [],
        })
        group["windowIds"].append(window["windowId"])
        if group["rating"] != window["strength"]["value"]:
            group["rating"] = None
    return [group for _, group in sorted(periods.items())]


def display_periods(periods, windows):
    return sorted(periods, key=lambda group: (
        group["rating"] is None,
        group["rating"] != "较强",
        windows[group["windowIds"][0]]["granularity"] != "day",
        *bounds(group if "startAt" in group else windows[group["windowIds"][0]]),
    ))


def bounds(interval):
    return tuple(datetime.fromisoformat(interval[key]) for key in ("startAt", "endExclusive"))


def clipped(interval, lower, upper):
    # Frozen preview records may predate the explicit clipped graph fields.
    if not interval:
        return None
    start, stop = bounds(interval)
    start, stop = max(lower, start), min(upper, stop)
    return (
        {"startAt": start.isoformat(), "endExclusive": stop.isoformat()} if start < stop else None
    )


def hexagram_keywords(hexagram):
    keywords = hexagram["keywords"]
    text, status, locator = keywords["value"], keywords["status"], None
    summary = HEXAGRAM_MEANINGS.get((hexagram["upper"], hexagram["lower"]))
    if not text and summary:
        text, volume, page = summary
        status, locator = "source_based_summary", (volume, page)
    if isinstance(text, list):
        text = " · ".join(text)
    return text, status, locator


def keyword_source(locator):
    volume, page = locator
    return {
        "text": _PAGE_NOTES["keyword_source"].format(volume=volume, page=page),
        "url": f"{ZHOUYI_FACSIMILE}#page={page}",
    }


def citation_page_text(metadata):
    page, leaf = metadata["page"], metadata["leaf"]
    if page is None:
        return leaf
    return f"PDF 第 {page} 页" + (f"（{leaf}）" if leaf else "")


def citation_heading(metadata):
    return " · ".join(filter(None, (
        f"《{metadata['book']}》" if metadata["book"] else None,
        metadata["volume"], metadata["entry"],
    )))


def visible_citations(basis):
    witnesses = {cid for conflict in basis["conflicts"] for cid in conflict["citationIds"]}
    return [
        item for item in basis["citations"]
        if citation_group(item) == "original" and item["citationId"] not in witnesses
    ]


def basis_topic_rows(view, topic):
    notes = topic_notes(view).get(topic["id"], {})
    calendar = calendar_judgments(view)
    target = view["useAnalysis"]["event"]["target"]["value"]
    for item in topic["rows"]:
        label = item["label"]
        result = item["result"]
        if label == "用神":
            result = target["display"] if target else None
        elif label == "当前状态":
            result = calendar.get("season")
        if item["status"] == "source_pending":
            result = "出处待核"
        note = notes.get(label)
        yield item, result, (note.rstrip("。") + "。" if note else None)


def timing_basis_rows(view):
    use = view["useAnalysis"]
    factors = use["factors"]
    selected = use["event"]["target"]["value"]
    use_copy = view["customerReading"]["missingInput"] or ""
    if selected:
        name = selected["display"].replace(" · ", "", 1)
        support = (factors["externalSupport"]["value"] or {}).get("effectiveSources")
        root = (factors["rootSupport"]["value"] or {}).get("rootState")
        use_copy = f"本题取{name}为用神"
        if root == "rootless":
            use_copy += "，当前无根"
        elif support:
            use_copy += "，已有生扶"
        elif root == "rooted":
            use_copy += "，用神有根"
        use_copy += "。"
    roles = application_copy(view, "roles")
    if (
        use.get("consultation") == "self"
        and view["evolution"]["shiYing"]["shiMeaning"]["status"] == "ready"
    ):
        roles += _COPY["timing_basis_rows"]
    copies = {
        "use": use_copy,
        "movement": timing_movement_copy(view),
        "calendar": calendar_application(view, include_root=False),
        "roles": roles,
    }
    return [(item, copies[item["id"]]) for item in view["timing"]["basis"]]


def rating_months(timing, observation):
    if not observation:
        return {}
    series = timing["graph"]["series"]
    cells = {
        (year["year"], month["month"]): (month, [])
        for year in series for month in year["months"] if clipped(observation, *bounds(month))
    }
    windows = timing["windows"]
    periods = periods_in_observation(timing)
    priority = timing.get("priority") or {}
    grain = priority.get("comparisonGranularity") or (
        "day" if any(windows[g["windowIds"][0]]["granularity"] == "day" for g in periods)
        else "month"
    )
    runners = ((priority.get("tieBreak") or {}).get("runnerUpWindowIds") or [])
    for group in periods:
        wid = group["windowIds"][0]
        window = windows[wid]
        overlap = group["deadline"]["overlap"]
        if not overlap or not group["rating"] or window["granularity"] != grain:
            continue
        start, end = bounds(overlap)
        civil = date.fromisoformat(window["sexagenaryDate"]) if window["sexagenaryDate"] else None
        key = (start.year, start.month)
        if civil:
            month_key = (civil.year, civil.month)
            last_included_date = (end - timedelta.resolution).date()
            if month_key in cells and start.date() <= civil <= last_included_date:
                key = month_key
            else:
                civil = start.date()
        if key not in cells:
            continue
        order = ""
        if wid == timing["primaryWindowId"]:
            order = "primary"
        elif wid in runners:
            order = "runner-up"
        elif group.get("productStage") == "changed_follow_up":
            order = "follow-up"
        label = f"{civil.day}日" if civil else "节月"
        cells[key][1].append((window, group, label, order))
    return {key: marks for key, (_, marks) in cells.items()}


def timing_window_evidence(window):
    wid = window["windowId"]
    refs = (
        window["evidenceIds"][0], f"timing.rating.{wid}", f"timing.monthReview.{wid}",
    )
    policy_ref = "timing.dualVoid.policy"
    return (*refs, policy_ref) if policy_ref in window["strength"]["evidenceIds"] else refs


def timing_possible_outcome(rating, event):
    # The event names come from the investigation, and the strength is already adjudicated.
    if rating == "一般":
        if event == "本人抵达目的地":
            return _COPY["travel_neutral"]
        if event == "收到明确录用通知":
            return _COPY["offer_neutral"]
        return _COPY["neutral"]
    if rating == "不利":
        if event == "本人抵达目的地":
            return _COPY["travel_blocked"]
        if event == "收到明确录用通知":
            return _COPY["offer_blocked"]
        return _COPY["blocked"]
    if rating in ("有利", "较强"):
        if event == "本人抵达目的地":
            return _COPY["travel_helped"]
        if event == "收到明确录用通知":
            return _COPY["offer_helped"]
        if event:
            return _COPY["favored"].format(event)
        return _COPY["helped"]
    return None


def timing_node_rows(timing):
    """The rated time nodes, shared by the API projection and the local result."""
    windows = timing["windows"]
    for group in display_periods(periods_in_observation(timing), windows):
        overlap = group["deadline"]["overlap"]
        if not overlap:
            continue
        rated = [windows[wid] for wid in group["windowIds"] if windows[wid]["strength"]["value"]]
        if not rated:
            continue
        groups = [rated] if group["rating"] else [[window] for window in rated]
        for members in groups:
            first = members[0]
            rating = first["strength"]["value"]
            details = dict.fromkeys(
                timing_window_reading(window, timing["evidence"], basis_only=True)
                for window in members
            )
            event = (first.get("possibleManifestation") or {}).get("value")
            yield {
                "windowId": first["windowId"],
                "time": {key: overlap[key] for key in ("startAt", "endExclusive")},
                "rating": rating,
                "basis": "".join(filter(None, details)),
                "possibleOutcome": timing_possible_outcome(rating, event),
            }, members
