"""Derive conditional timing windows from the saved supplier Liuyao chart."""

from liuyao.assets import load_json, reading_copy
from dataclasses import dataclass
from datetime import timedelta, timezone

from liuyao.calendar_facts.common import instant
from liuyao.horary_clock import facts, hour_window, jie_changes, day_window, ganzhi_date

from ..elements import BRANCH_ELEMENTS, ELEMENTS
from ..elements import BRANCHES, CYCLE, xun

from . import chart_clock, candidate, enabled, validate_focus, source_references

_COPY = reading_copy("windows")

# The horizon uses the local calendar.
_REFERENCES = load_json("annotations/window-references.json")
HORIZON_DAYS = 31
MAX_ROWS = 12
# BT2 requires both calendar nodes whenever the chart produces them.
REQUIRED_RULES = ("out_of_xun", "solar_term_month_change")

KIN_NAMES = dict(zip("父兄子妻官", ("父母", "兄弟", "子孙", "妻财", "官鬼"), strict=True))
FOCUS_OPTIONS = (*KIN_NAMES.values(), "世", "应")
DEFAULT_FOCUS = ("世", "旬空爻", "被合爻")
FOCUS_SCOPE = ("取爻范围：本爻、变爻、伏神",)
FAR_NEAR = "liuyao.classical.far-near"
TRIGGERS = "liuyao-kb-timing-triggers-001"
PRODUCT = "平台约定，未见出处"
BRANCH_EFFECTS = {"value": "值", "clash": "冲", "combine": "合"}


@dataclass(frozen=True)
class Line:
    position: int
    branch: str
    element: str
    kin: str
    role: str = ""
    moving: bool = False
    form: str = "本爻"

    @property
    def sign(self):
        return self.branch + self.element

    @property
    def label(self):
        position = ("初", "二", "三", "四", "五", "上")[self.position - 1] + "爻"
        form = "" if self.form == "本爻" else self.form
        return f"{position}{self.role}{form} {self.sign}{self.kin}"


def _clash(branch):
    return BRANCHES[(BRANCHES.index(branch) + 6) % 12]


def _combine(branch):
    # Branch indices are zero-based.
    return BRANCHES[(1 - BRANCHES.index(branch)) % 12]


def _branch_relation(source, target):
    return {target: "value", _clash(target): "clash", _combine(target): "combine"}.get(source)


def _element_fact(branch, line, actor=""):
    element = BRANCH_ELEMENTS[BRANCHES.index(branch)]
    distance = (ELEMENTS.index(line.element) - ELEMENTS.index(element)) % 5
    other = actor + branch + element
    sign = line.sign + ("爻" if actor else "")
    subject, object_ = (other, sign) if distance < 3 else (sign, other)
    return {"subject": subject, "verb": ("同气", "生", "克", "克", "生")[distance], "object": object_}


def _describe(fact):
    subject, verb, other = fact["subject"], fact["verb"], fact["object"]
    return f"{subject}与{other}同气" if verb == "同气" else f"{subject}{verb}{other}"


def _element_relation(branch, line):
    return _describe(_element_fact(branch, line))


def _lines(chart):
    base, changed = chart["本卦"], chart["之卦"]
    moving = set(chart["动爻"])
    roles = {"世": "世", "應": "应", "应": "应"}
    base_lines = [
        Line(i, branch, element, KIN_NAMES[kin], roles.get(role, ""), i in moving)
        for i, (branch, element, kin, role) in enumerate(
            zip(base["地支"], base["五行"], base["六親用神"], base["世應爻"], strict=True), 1)
    ]
    transformed = [
        Line(i, changed["地支"][i - 1], changed["五行"][i - 1],
             KIN_NAMES[changed["六親用神"][i - 1]], base_lines[i - 1].role, form="变爻")
        for i in sorted(moving)
    ]
    hidden = [
        Line(row["爻位"], row["地支"], row["五行"], KIN_NAMES[row["六亲"]], form="伏神")
        for row in base.get("伏神列表", ())
    ]
    return base_lines, transformed, hidden


def _month_changes(cast_at):
    for crossing, incoming in jie_changes(cast_at, cast_at + timedelta(days=HORIZON_DAYS)):
        yield crossing, incoming["jie"], incoming["month_pillar"][1]


def _hour_window(hour_start, cast_at):
    _, end = hour_window(hour_start)
    inclusive_end = end.astimezone(timezone.utc) - timedelta(microseconds=1)
    return max(cast_at, hour_start, key=instant), inclusive_end.astimezone(cast_at.tzinfo)


def _row(rule_id, source, window, condition, basis, line=None, *, scale="日", kind="条件解除", label=None, state=None, relation=None):
    if basis == PRODUCT:
        level = "产品口径"
    else:
        level = "原典" if basis.startswith("K1-") else "知识卡"
    return candidate(rule_id=rule_id, source=source, kind=kind, scale=scale, start=window[0],
                     end=window[1], condition=condition, basis=basis, basis_level=level,
                     target=line.label if line else "月建", role=line.role or line.kin if line else "月建",
                     label=label, state=state, relation=relation)


def _binding(line, base, transformed, month, day):
    """The cast's potential binding sources. A static peer alone has no active binding here."""
    partner = _combine(line.branch)
    sources = []
    if month == partner:
        sources.append(f"月建{partner}")
    if day == partner:
        sources.append(f"起卦日辰{partner}")
    sources.extend(other.label for other in base if other.moving and other.branch == partner)
    sources.extend(other.label for other in transformed
                   if line.moving and line.position == other.position and other.branch == partner)
    return sources


def _openings(focus, bindings, pillar, window, scale, today, first_change):
    for line in focus:
        partner = _combine(line.branch)
        if pillar[1] not in (_clash(line.branch), _clash(partner)):
            continue
        sources = bindings.get(line, ())
        if not today and first_change and window[0] >= first_change:
            sources = [source for source in sources if source != f"月建{partner}"]
        if sources:
            condition = _COPY["openings"].format(pillar, '本爻' if pillar[1] == _clash(line.branch) else '合方', '、'.join(sources))
            yield _row("binding_open_now" if today else "binding_open_day", "合处逢冲", window,
                       condition, "K1-060", line, scale=scale,
                       label=_COPY["opening_label"] if today else None)


def _void_route(line, sources, day):
    """K1-061 classifies the initial obstacle, with day clash before combination."""
    if day == _clash(line.branch):
        if line.moving:
            return "void_moving_clash_now", _COPY["moving_immediate"], day
        return "void_static_clashed_out_combine", _COPY["static_combination"], _combine(line.branch)
    if line.moving and sources:
        return "void_moving_bound_out_clash", _COPY["moving_bound"], _clash(line.branch)
    if line.moving:
        return "void_moving_out_value", _COPY["moving_direct"], line.branch
    return "void_static_out_clash", _COPY["static_clash"], _clash(line.branch)


def _void_rows(focus, all_lines, bindings, void, pillar, gan_day, cast_at, now_window, now_scale):
    day_index = CYCLE.index(pillar)
    next_xun_index = day_index + 10 - day_index % 10
    left_xun = gan_day + timedelta(days=next_xun_index - day_index)
    window = day_window(left_xun, cast_at)
    for line in all_lines:
        if line.branch in void:
            yield _row("out_of_xun", f"出旬（{line.sign}）", window,
                       _COPY["void_rows"].format(line.label), TRIGGERS, line, kind="落地")
    for line in focus:
        if line.branch not in void or line.form == "变爻":
            continue
        rule, source, trigger = _void_route(line, bindings[line], pillar[1])
        if rule == "void_moving_clash_now":
            yield _row(rule, source, now_window, _COPY["void_rows_2"].format(pillar, line.label),
                       "K1-061", line, scale=now_scale)
            continue
        if rule == "void_static_clashed_out_combine":
            yield _row("void_clash_case_now", _REFERENCES["void_title"], now_window,
                       f"{pillar}日冲{line.label}" + _REFERENCES["void_case"],
                       "K1-062", line, scale=now_scale)
        after_xun = (BRANCHES.index(trigger) - next_xun_index) % 12
        next_day = left_xun + timedelta(days=after_xun)
        next_pillar = CYCLE[(next_xun_index + after_xun) % 60]
        condition = _COPY["void_rows_3"].format(line.label, source, next_pillar)
        if rule == "void_moving_bound_out_clash":
            condition += _COPY["binding_sources"].format('、'.join(bindings[line]))
        yield _row(rule, source, day_window(next_day, cast_at), condition, "K1-061", line,
                   kind="落地" if rule == "void_moving_out_value" else "条件解除")


def _daily_rows(focus, lines, day, window, scale):
    relation_names = {"value": "值日", "clash": "逢冲", "combine": "逢合"}
    for line in lines:
        matched = _branch_relation(day[1], line.branch)
        if not matched:
            continue
        source = relation_names[matched]
        condition = _COPY["daily_rows"].format(day, source, line.label)
        if line in focus and matched in ("value", "clash"):
            yield _row(f"focus_{matched}_day", f"用神{source}", window, condition,
                       FAR_NEAR, line, scale=scale, kind="落地", relation=BRANCH_EFFECTS[matched])
        if line.moving and matched in ("value", "combine"):
            yield _row(f"moving_{matched}_day", f"动爻{source}", window, condition,
                       FAR_NEAR, line, scale=scale, kind="落地", relation=BRANCH_EFFECTS[matched])
        if line.role and line.form == "本爻" and matched in ("value", "clash"):
            rule = "shi" if line.role == "世" else "ying"
            yield _row(f"{rule}_{matched}_day", f"{line.role}爻{source}", window, condition,
                       PRODUCT, line, scale=scale, kind="落地", relation=BRANCH_EFFECTS[matched])


def _near_hours(focus, shi, transformed_shi, pillar, void, cast_at, first_hour, hour_pillar):
    hour_lines = [shi, *(line for line in focus if line != shi)]
    hour = hour_pillar[1]
    for line in hour_lines:
        hour_effect = BRANCH_EFFECTS.get(_branch_relation(hour, line.branch), "")
        day_effect = BRANCH_EFFECTS.get(_branch_relation(pillar[1], line.branch), "")
        elements = [_element_fact(pillar[1], line, "日辰"), _element_fact(hour, line, "时支")]
        condition = (_COPY["near_hours"].format(pillar, day_effect, hour_pillar, hour_effect, line.label, _describe(elements[0]), _describe(elements[1])))
        if line.branch in void:
            condition += _COPY["near_hours_2"]
        yield _row("near_now", "当日当时", _hour_window(first_hour, cast_at), condition,
                   "K1-059", line, scale="时", kind="落地", state={"五行关系": elements})

    hour_start = first_hour
    _, day_end = day_window(ganzhi_date(cast_at), cast_at)
    while hour_start <= day_end:
        current = facts(hour_start)
        hour_day, hour_pillar = current["day_pillar"], current["hour_pillar"]
        branch = hour_pillar[1]
        window = _hour_window(hour_start, cast_at)
        still_void = xun(hour_day)[1]
        if transformed_shi and branch == transformed_shi.branch and branch not in still_void:
            yield _row("shi_changed_hour_value", "世爻所化逢值时", window,
                       _COPY["changed_hour"].format(hour_pillar, transformed_shi.label),
                       FAR_NEAR, transformed_shi, scale="时", kind="落地")
        if hour_start > first_hour:
            for line in hour_lines:
                effect = BRANCH_EFFECTS.get(_branch_relation(branch, line.branch))
                if effect and line.branch not in still_void:
                    fact = _element_fact(branch, line, "时支")
                    condition = _COPY["near_condition"].format(hour_pillar, effect, line.label, _describe(fact))
                    yield _row("near_hour_relation", f"当日时辰逢{effect}", window, condition,
                               "K1-059", line, scale="时", kind="落地", state={"五行关系": [fact]})
        hour_start = hour_window(hour_start)[1]


def _month_rows(changes, cast_at, old_month, focus, all_lines, initial_breaks):
    broken = initial_breaks
    for crossing, term, new_month in changes:
        window = day_window(ganzhi_date(crossing), crossing)
        yield _row("solar_term_month_change", f"换月（{term}）", window,
                   _COPY["month_crossing"].format(term, old_month, new_month), PRODUCT,
                   state={"交节时刻": crossing.isoformat(), "交节前月建": old_month, "交节后月建": new_month})
        for line in focus:
            old_effect = _element_relation(old_month, line)
            new_effect = _element_relation(new_month, line)
            yield _row("month_focus_relation", "换月对用神的生克", window,
                       _COPY["month_rows"].format(term, old_effect, new_effect), PRODUCT, line)
        for line in all_lines:
            if broken[line] and new_month != old_month:
                yield _row("month_break_release", "月破出月", window,
                           _COPY["month_rows_2"].format(line.label, old_month, term, new_month),
                           TRIGGERS, line)
        old_month = new_month
        broken = {line: _clash(line.branch) == new_month for line in all_lines}


def _calendar(chart):
    environment = chart.get("基础关系事实", {}).get("日月", {})
    if environment:
        day = environment["日辰"]
        return environment["月建"]["地支"], day["干支"], day["旬空"]
    # 老盘只有日期栏中的干支。
    month, pillar = chart["日期"].split("年", 1)[1].split("日", 1)[0].split("月")
    return month[1], pillar, xun(pillar)[1]


def timing_annotations(chart, table, binding):
    """LY8 只引用完成排序和合并的原表位置，不改候选或再列一份日期。"""
    if not table.get("candidates"):
        return {}
    chart = chart.get("chart", chart)
    base, transformed, hidden = _lines(chart)
    month, pillar, _ = _calendar(chart)
    bound = {line.label for line in (*base, *transformed, *hidden)
             if _binding(line, base, transformed, month, pillar[1])}
    entries = []

    def annotate(item, pointer):
        state = item.get("state") or {}
        if not state.get("爻位"):
            return
        rule = item["rule_id"]
        release = rule.startswith(("void_", "binding_open")) or rule in ("out_of_xun", "month_break_release")
        recheck = [flag for flag in ("旬空", "月破") if state.get(flag)]
        if item["target"] in bound and not rule.startswith("binding_open"):
            recheck.append("合绊")
        entries.append({"pointer": pointer, "stage": "条件解除" if release else "事项推进",
                        "position": state["爻位"], "layer": state["爻类"],
                        "recheck": recheck, "result_date_allowed": False})

    for key in ("candidates", "additional_windows"):
        for index, item in enumerate(table.get(key, [])):
            pointer = f"/{key}/{index}"
            annotate(item, pointer)
            for offset, peer in enumerate(item.get("stacked", [])):
                annotate(peer, f"{pointer}/stacked/{offset}")
    return {"binding": binding, "result_date_allowed": False, "entries": entries,
            "usage_scope": _COPY["timing_annotations"]}


def derive(chart, cast_at, timing):
    """Produce Liuyao rows. The public layer applies hard dates, merging and ranking."""
    if not enabled("liuyao") or timing.get("schedule_type") == "official_release":
        return []
    markers = validate_focus("liuyao", timing.get("focus"))
    cast_at = chart_clock(chart, cast_at)
    chart = chart.get("chart", chart)
    try:
        base, transformed, hidden = _lines(chart)
        shi = next(line for line in base if line.role == "世")
        gan_day = ganzhi_date(cast_at)
        month, pillar, void = _calendar(chart)
    except KeyError as exc:
        return {"rows": [], "notes": [f"六爻存盘缺少字段 {exc.args[0]}，无法派生盘面应期。"]}
    except (IndexError, ValueError, TypeError, StopIteration):
        return {"rows": [], "notes": ["六爻存盘的爻位或日月资料不全，无法派生盘面应期。"]}

    all_lines = [*base, *transformed, *hidden]
    bindings = {line: _binding(line, base, transformed, month, pillar[1]) for line in all_lines}
    if markers:
        focus = [line for line in all_lines if line.kin in markers or line.role in markers]
    else:
        focus = [line for line in all_lines if line.role == "世" or line.branch in void or bindings[line]]

    changes = tuple(_month_changes(cast_at))
    first_change = changes[0][0] if changes else None
    first_hour = hour_window(cast_at)[0]
    near = timing.get("pace") == "near"
    now_window = _hour_window(first_hour, cast_at) if near else day_window(gan_day, cast_at)
    scale = "时" if near else "日"
    rows = list(_openings((line for line in focus if line.branch not in void), bindings,
                          pillar, now_window, scale, True, first_change))
    if near:
        transformed_shi = next((line for line in transformed if line.position == shi.position), None)
        stored_hour = chart.get("日期", "").partition("日")[2][:2]
        hour_pillar = stored_hour if stored_hour in CYCLE else facts(cast_at)["hour_pillar"]
        rows.extend(_near_hours(focus, shi, transformed_shi, pillar, void, cast_at, first_hour, hour_pillar))
    rows.extend(_void_rows(focus, all_lines, bindings, void, pillar, gan_day, cast_at, now_window, scale))

    # The stored day pillar anchors the cycle, including casts during 子初 at 23:00.
    index = CYCLE.index(pillar)
    last_date = ganzhi_date(cast_at + timedelta(days=HORIZON_DAYS))
    for offset in range((last_date - gan_day).days + 1):
        day = CYCLE[(index + offset) % 60]
        window = day_window(gan_day + timedelta(days=offset), cast_at) if offset else now_window
        day_scale = "日" if offset else scale
        daily_void = xun(day)[1] if offset else void
        available = [line for line in all_lines if line.branch not in daily_void]
        available_focus = set(focus).intersection(available)
        if offset:
            rows.extend(_openings((line for line in focus if line in available_focus), bindings,
                                  day, window, day_scale, False, first_change))
        rows.extend(_daily_rows(available_focus, available, day, window, day_scale))

    by_label = {line.label: line for line in all_lines}
    stored = {r["爻位"]: r for r in chart.get("基础关系事实", {}).get("爻", [])}
    initial_breaks = {}
    for line in all_lines:
        line_facts = stored.get(line.position, {}) if line.form == "本爻" else {}
        value = line_facts.get("月破", {}).get("成立")
        initial_breaks[line] = _clash(line.branch) == month if value is None else value
    rows.extend(_month_rows(changes, cast_at, month, focus, all_lines, initial_breaks))
    for row in rows:
        line = by_label.get(row["target"])
        if line is None:
            continue
        row["role"] = "、".join(filter(None, (line.role, "用神" if line in focus else "", line.kin)))
        line_facts = stored.get(line.position, {}) if line.form == "本爻" else {}
        day_offset = (ganzhi_date(row["start"]) - gan_day).days
        named_day = CYCLE[(index + day_offset) % 60]
        state = row["state"]
        is_void = line.branch in xun(named_day)[1] if day_offset else line_facts.get("旬空", {}).get("成立", line.branch in void)
        state.update(干支日=named_day, 爻支=line.branch, 值日=named_day[1] == line.branch,
                     旬空=is_void)
        current_month = month
        broken = initial_breaks[line]
        state.update(月建=month, 月破=broken, 爻位=line.position, 爻类=line.form, 动爻=line.moving)
        for crossing, term, incoming in changes:
            if broken and incoming != current_month:
                state["出月"] = crossing.isoformat()
            next_broken = _clash(line.branch) == incoming
            if crossing <= row["start"]:
                state.update(月建=incoming, 月破=next_broken)
            elif crossing <= row["end"]:
                state.update(交节时刻=crossing.isoformat(), 交节后月建=incoming, 交节后月破=next_broken)
            current_month, broken = incoming, next_broken
        if row["rule_id"] == "out_of_xun":
            row["references"] += source_references("K1-061", "动静旬空")
        if state["月破"] or row["rule_id"] == "month_break_release":
            row["references"] += source_references("e:abc60b9b7d3956", "月破逢合填实")
            if line.moving:
                row["references"] += source_references("e:d46bd8d1accb70", "月破动爻")
        if state["旬空"] and not day_offset and line_facts.get("填实"):
            state["原旬填实候选"] = line_facts["填实"]
        if state["月破"]:
            state["月破逢值候选"] = state["值日"]
            detail = _COPY["break_start"]
            if state["值日"]:
                detail += _COPY["break_day"]
            if "出月" in state:
                detail += _COPY["break_transition"] + state["出月"]
            row["condition"] += detail + "。"
    return rows
