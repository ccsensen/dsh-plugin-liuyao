"""只从本轮同一张盘的明爻和取用裁决核对解读，不推算日期或重选用神。"""
from __future__ import annotations

import re

from .liuyao_effects import record_supplements
from liuyao.assets import reading_copy

_COPY = reading_copy("reply_basis")

_POSITION = "初二三四五上"
_POSITION_ALIASES = ("初一1", "二2", "三3", "四4", "五5", "上六6")
_ROLES = {"父": "父母", "官": "官鬼", "妻": "妻财", "子": "子孙", "兄": "兄弟", "应": "应", "世": "世"}
_RELATIVE = re.compile(r"父亲|母亲|爸爸|妈妈|丈夫|妻子|儿子|女儿|哥哥|姐姐|弟弟|妹妹")
_EVENT = {"teacher": "老师本人", "counterparty": "对方的态度", "payment": "款项能否收回",
          "job_offer": "能否取得职位", "document": "文书", "teaching": "课程内容"}
_EXAMPLE = re.compile(r"假设|假如|例如|举例|引用|原文|别卦|另一卦|若是|[？?]|^\s*>")
_QUOTES = re.compile(r'“[^”]*”|「[^」]*」|『[^』]*』|"[^"\n]*"|`[^`]*`')
_RECOVERY = re.compile(r"恢复条件|如何恢复|何时恢复|解除条件|如何解除|怎么解除|解空|解破|怎么恢复|如何解空破")
_COMPARE = re.compile(r"(?:用神|官鬼|妻财|父母|兄弟|子孙)(?:爻)?(?:两现|(?:有|出现)两处)|"
                      r"(?:候选|用神|两现).{0,10}逐爻|逐爻.{0,10}(?:候选|用神|两现)")


def _get(value, *keys):
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def bound_chart(rows, *, retry=False):
    """Require the calculation, request and result to identify the same plate.

    A retry may leave earlier unused calculations. Only line spelling may use
    that exception, and only when the last cast is the sole analysed one.
    """
    if not rows or not all(isinstance(r, dict) for r in rows):
        return None
    calc = [r for r in rows if r.get("tool") == "liuyao_calculate_v2"]
    analyses = [r for r in rows if r.get("tool") == "liuyao_analyze_v2"]
    if not calc or not analyses or len(calc) + len(analyses) != len(rows):
        return None
    if retry:
        if len(calc) < 2 or rows != calc + analyses:
            return None
    elif len(calc) != 1:
        return None
    current = calc[-1]
    chart_id = current.get("chart_id")
    portable = _get(current, "result", "data", "portable_chart")
    digest = _get(portable, "chart_sha256")
    if not isinstance(chart_id, str) or not chart_id or not isinstance(digest, str) or not digest:
        return None
    if _get(current, "result", "ok") is not True:
        return None
    for row in analyses:
        if (row.get("chart_id") != chart_id or _get(row, "arguments", "chart_id") != chart_id
                or _get(row, "result", "actual_input", "chart_sha256") != digest
                or _get(row, "result", "ok") is not True):
            return None
    return current, analyses


def _name(pos, line):
    return f"{_POSITION[pos - 1]}爻{line['地支']}{line['五行']}"


def _selection(candidate, lines):
    """Only quote visible primary lines. Hidden and substituted roles need separate evidence."""
    role = _get(candidate, "role")
    selection = _get(candidate, "selection")
    if not isinstance(role, str) or role not in _ROLES or not isinstance(selection, dict):
        return None
    if not isinstance(selection.get("候选"), list):
        return None
    positions = []
    for item in selection.get("候选") or []:
        pos = _get(item, "爻位")
        if type(pos) is not int or pos not in lines or pos in positions:
            return None
        layer = "本卦" + role + "爻" if role in ("世", "应") else "本卦明爻"
        line = lines[pos]
        actual = str(line.get("世应角色")).replace("應", "应") if role in ("世", "应") else line.get("六亲")
        if actual != role or item.get("来源层") != layer or item.get("目标六亲") != role:
            return None
        positions.append(pos)
    chosen = selection.get("选定爻位")
    if selection.get("不确定") is True and chosen == [] and len(positions) > 1:
        return role, positions
    if (selection.get("不确定") is False and isinstance(chosen, list) and len(chosen) == 1
            and type(chosen[0]) is int and chosen[0] in positions):
        return role, chosen
    return None


def _unranked_lines(row, target, lines):
    if not target or len(target[1]) < 2:
        return None
    groups = [g for g in record_supplements(row).get("candidate_comparisons") or []
              if _get(g, "scope") == "event" and g.get("role") == target[0]]
    if len(groups) != 1 or groups[0].get("selected_positions") != [] or groups[0].get("preferred_position") is not None:
        return None
    items = groups[0].get("lines") or []
    if (len(items) == len(target[1]) and {(_get(v, "position"), _get(v, "branch")) for v in items}
            == {(p, lines[p]["地支"]) for p in target[1]}):
        return items
    return None


def _compare_missing(text, row, lines, request):
    event = _get(row, "result", "data", "analyses", "use_candidates", "candidates", "event")
    if not isinstance(event, list) or len(event) != 1:
        return text
    target = _selection(event[0], lines)
    comparison = _unranked_lines(row, target, lines)
    if not comparison:
        return text
    if _get(event[0], "selection", "最终裁决", "选定爻位"):
        return text
    role = _ROLES[target[0]]
    named = set(re.findall(r"(官鬼|妻财|父母|兄弟|子孙)(?:爻)?(?:两现|(?:有|出现)两处)", request))
    if named and named != {role}:
        return text
    visible = _QUOTES.sub("", text)
    visible = "".join(p for p in re.split(r"(?<=[。！？；\n])", visible) if not _EXAMPLE.search(p))
    if (role not in visible and "用神" not in visible) or re.search(
            r"尚未起卦|没有卦盘|未取得|无法排盘|请先|只取|唯一主用|已经选定", visible):
        return text
    source = {v["爻位"]: v for v in event[0]["selection"]["候选"]}
    missing = []
    for item in comparison:
        pos = item["position"]
        raw = source[pos]
        flags = (("moving", "发动"), ("void", "旬空"), ("month_break", "月破"))
        if (item.get("element") != lines[pos]["五行"] or item.get("strength") not in ("旺", "相", "休", "囚", "死")
                or raw.get("旺衰") != item["strength"] or type(lines[pos].get("发动")) is not bool
                or lines[pos]["发动"] is not item.get("moving")
                or any(type(item.get(k)) is not bool or item[k] is not raw.get(f) for k, f in flags)):
            return text
        # A joint comparison ("二、上爻均安静") already describes both lines.
        label = _POSITION[pos-1] + "[六九]" if pos in (1, 6) else "[六九]" + _POSITION[pos-1]
        mark = rf"(?:第?[{_POSITION_ALIASES[pos-1]}](?:爻|(?=、))|{label})"
        if re.search(mark + r"[^。；\n]{0,48}(?:。(?=旺衰|动静|此爻|该爻|月令))?"
                     r"(?:旺|相地|休|囚|死|静|不动|发动|明动|暗动|旬空|月破|生扶|受克|空破)", visible):
            continue
        movement = "明动" if item["moving"] else "暗动" if item.get("dark_moving") else "静爻"
        limits = [label for key, label in (("void", "旬空"), ("month_break", "月破")) if item[key]]
        state = "、".join(limits) or "不空不破"
        controls = [v[:2] for v in item.get("controlled_by") or [] if v in ("月建克", "日辰克")]
        restraint = "，受" + "、".join(controls) + "克制" if controls else ""
        missing.append(f"{_name(pos, lines[pos])}为{role}，{movement}，月令旺衰为“{item['strength']}”{restraint}，{state}。")
    if not missing:
        return text
    if not re.search(r"保留各|均为候选|都保留|不分主次|不强选|分不出主次", visible):
        missing.append(f"这些{role}爻都保留，暂不分主次。")
    return text.rstrip() + "\n\n" + "".join(missing)


def _proxy_basis(text, row, lines):
    focus = record_supplements(row).get("focus_decision") or {}
    subject = _get(row, "arguments", "parameters", "use_candidates", "use_context", "professional", "subject")
    who = _get(subject, "event_subject")
    if (_get(focus, "consultation") != "proxy" or _get(subject, "consultation") != "proxy"
            or not isinstance(who, str) or not _RELATIVE.fullmatch(who)):
        return text
    candidates = _get(row, "result", "data", "analyses", "use_candidates", "candidates")
    person, matter = _get(candidates, "subject"), _get(candidates, "event")
    if not all(isinstance(v, list) and len(v) == 1 for v in (person, matter)):
        return text
    anchor, target = _selection(person[0], lines), _selection(matter[0], lines)
    if not anchor or not target or anchor[0] in ("世", "应") or target[0] != focus.get("event_focus"):
        return text
    if any(lines[p].get("世应角色") == "世" for p in anchor[1]):
        return text

    def describe(selection):
        role, positions = selection
        names = "、".join(_name(p, lines[p]) for p in positions)
        if len(positions) > 1:
            return f"{_ROLES[role]}爻，{names}均为候选，暂不分主次"
        return f"{_ROLES[role]}爻（{names}）"

    # Keep offsets in the original reply, even if a quote contains punctuation.
    # A mention of 世 and a relative in one sentence is not evidence of identity.
    protected = rf"(?m)^[ \t]*>[^\n]*|{_QUOTES.pattern}|‘[^’]*’|《[^》]*》|'[^'\n]*'"
    visible = re.sub(protected, lambda m: "□" * len(m[0]), text)
    person = rf"(?:你|您)?{who}(?:本人|这一?方|这边)?"
    identify = re.compile(
        rf"(?P<prefix>(?:代表|指代|对应){person}的)(?=世爻)|"
        rf"(?:世爻(?:代表|指代|对应|就是|是){person}|{person}(?:以|看|取|用|由|是|在)世爻)"
        rf"(?=[，。；！\n]|$)")
    topic = _EVENT.get(focus.get("focus_target"), "所问事项")
    ambiguous = bool(_unranked_lines(row, target, lines))
    # Require an actual candidate and its branch, not just a position that
    # might be mentioned for a different purpose (e.g. to discuss movement).
    choices = "|".join(rf"[{_POSITION_ALIASES[p-1]}]爻(?:应位的?)?{_name(p, lines[p])[2:]}" for p in target[1])
    rank = re.compile(rf"(?:我)?(?:主要看|主取|只取|仅取|只看)(?=(?:第)?(?:{choices})(?:[，。；！\n]|$))")
    host = next(_name(p, line)[2:] for p, line in lines.items() if line.get("世应角色") == "世")
    explanation = f"这次是代占，{who}本人看{describe(anchor)}。"
    if target[0] != anchor[0]:
        event = describe(target)
        if ambiguous and all(_name(p, lines[p]) in visible for p in target[1]):
            event = f"{_ROLES[target[0]]}爻，各候选暂不分主次"
        explanation += f"{topic}另看{event}。"

    edits = []
    for sentence in re.finditer(r"[^。！？；\n]+[。！？；\n]?", visible):
        piece = sentence[0]
        if _EXAMPLE.search(piece):
            continue

        def replace(match, value):
            edits.append((sentence.start() + match.start(), sentence.start() + match.end(), value))

        previous = len(edits)
        for match in identify.finditer(piece):
            if re.search(r"[不未非别无莫]|假定|如果|是否", piece[:match.start()].rsplit("，", 1)[-1]):
                continue
            replace(match, "" if match["prefix"] else _COPY["proxy_basis"])
        separate_basis = _ROLES[anchor[0]] + "爻" in piece or any(_name(p, lines[p]) in piece for p in anchor[1])
        if len(edits) > previous and not separate_basis:
            attribution = re.search(rf"(?<=，)说明(?={person}(?:现在|还)?(?:未必|没|尚未)准备)", piece)
            if attribution and sentence.start() + attribution.start() >= edits[previous][1]:
                replace(attribution, "仅凭世爻不能断定")
        if ambiguous:
            for match in rank.finditer(piece):
                if not match.start() or piece[match.start()-1] in "，：":
                    replace(match, "也要看")
        if target[0] == "妻" and "世爻" in piece and not separate_basis:
            # Only a direct claim that 世 receives (or cannot receive) the
            # payment on the relative's behalf conflicts with the binding.
            gain = re.search(rf"(?<=，)(?:方向上)?(?=(?:钱|款项|钱款)(?:一定|肯定)?会(?:往|向){who}这边来)", piece)
            transfer = re.search(r"(?<=，)(?:这是)?财来生我(?=，)", piece)
            if (gain and transfer and transfer.end() < gain.start()
                    and re.search(rf"(?<![不未非])生世爻(?:{host})?，$", piece[:transfer.start()])):
                replace(transfer, _COPY["proxy_basis_2"])
                replace(gain, "但不能据此断定")
            loss = re.search(rf"(?<=，)(?={who}(?:这端|这边)?(?:暂时)?(?:接不住|收不到钱))", piece)
            if loss and re.search(rf"世爻(?:{host})?[还又逢]?旬空，(?:等于|说明)[^，□]{{1,15}}，$", piece[:loss.start()]):
                replace(loss, "但不能据此断定")
        if not previous and edits:
            edits.append((sentence.start(), sentence.start(), explanation))
    for start, end, value in sorted(edits, reverse=True):
        text = text[:start] + value + text[end:]
    return text


def _recoveries(text, row, lines, chart):
    facts = {f.get("爻位"): f for f in _get(chart, "基础关系事实", "爻") or [] if isinstance(f, dict)}
    additions = []
    for item in record_supplements(row).get("void_break_effects") or []:
        pos = _get(item, "position")
        if type(pos) is not int or pos not in lines or item.get("layer") != "本爻":
            continue
        branch = lines[pos]["地支"]
        if item.get("branch") != branch or _get(facts.get(pos), "地支") != branch:
            continue
        name = _name(pos, lines[pos])
        for recovery in item.get("recovery") or []:
            flag = _get(recovery, "flag")
            if (flag not in ("月破", "旬空") or flag not in (item.get("flags") or [])
                    or _get(facts[pos], flag, "成立") is not True):
                continue
            conditions = recovery.get("timing_conditions") or []
            terms = ("出月",) if flag == "月破" else ("出空", "填实")
            allowed = [v for v in terms if v in conditions]
            if not allowed:
                continue
            # The condition must belong to this line, not a neighbouring line.
            mentioned = "出月|换月|交节" if flag == "月破" else "出空|出旬|填实"
            if any((name[:2] in s or name[2:] in s) and re.search(mentioned, s)
                   for s in re.split(r"[。！？；\n]", text)):
                continue
            additions.append(f"{name}{flag}，待{'或'.join(allowed)}后再核实这层限制是否解除。")
    if not additions:
        return text
    return text.rstrip() + "\n\n" + "".join(dict.fromkeys(additions)) + _COPY["recoveries"]


def checked_basis(text, rows, question):
    recover = _RECOVERY.search(question or "") and not re.search(r"(?:不要|不用|无需|不讲|不问).{0,6}(?:恢复|解除|空破)", question)
    request = _QUOTES.sub("", question or "")
    compare = _COMPARE.search(request) and not re.search(r"(?:不要|不用|无需|不必|别|不问).{0,8}(?:逐爻|两现|候选)", request)
    if not compare and not recover and not ("世爻" in text and _RELATIVE.search(text)):
        return text
    bound = bound_chart(rows)
    if not bound:
        return text
    calc, analyses = bound
    if len({(r.get("context") or {}).get("matter") for r in rows} - {None, ""}) > 1:
        return text
    chart = _get(calc, "result", "data", "portable_chart", "chart")
    lines = {}
    for line in _get(chart, "静态卦盘", "爻") or []:
        pos = _get(line, "爻位")
        if (type(pos) is not int or not 1 <= pos <= 6 or pos in lines
                or not re.fullmatch(r"[子丑寅卯辰巳午未申酉戌亥][金木水火土]", str(line.get("地支")) + str(line.get("五行")))):
            return text
        lines[pos] = line
    if len(lines) != 6 or sum(line.get("世应角色") == "世" for line in lines.values()) != 1:
        return text
    body, marker, timing = text.partition("**应期核对**")
    # Multiple analyses can address different subjects on the same plate.
    focused = [r for r in analyses if record_supplements(r).get("focus_decision")]
    result = _proxy_basis(body, focused[0], lines) if len(focused) == 1 else body
    if compare:
        candidates = [r for r in analyses if _get(r, "result", "data", "analyses", "use_candidates")]
        if len(candidates) == 1:
            result = _compare_missing(result, candidates[0], lines, request)
    if recover:
        result = _recoveries(result, analyses[-1], lines, chart)
    if result == body:
        return text
    return result.rstrip() + ("\n\n" + marker + timing if marker else "")
