"""Check line names, role effects, day clashes and this turn's timing windows against the chart."""
from __future__ import annotations

from datetime import datetime, timedelta
import logging
import re
import unicodedata

from .liuyao_reply_basis import checked_basis
from liuyao.assets import reading_copy

_COPY = reading_copy("reply")

logger = logging.getLogger("liuyao")
_WHEN = re.compile(r"应期|何时|什么时候|哪天|几号|哪日|多久|时间窗|具体日期|未来.{0,6}[周天月]|[天周月]内"
                   r"|截至|截止|观察(?:期|期限|时段|从|至|到|范围|窗口)"
                   r"|放榜日|录用日|上班日|入职日|公示日|到账日|出空日|通知日|检查日|占位日|复核日"
                   r"|几点|几时|哪一刻|具体时刻|时间点|选个?日子|哪一天|哪一周|哪一日|哪一号")
_FOLLOWUP = re.compile(r"原卦|原盘|此卦|这卦|这个卦|窗口|具体.{0,6}日|日期|选一天|挑一天|给个日子|几月几|哪一天"
                       r"|几月|哪月|哪年|哪一?周|哪一?日|哪一?号|日子|定个时间|什么时候|什么时间")
_DATE = re.compile(
    r"\d{4}[-./年]\d{1,2}[-./月]\d{1,2}|(?<!\d)\d{1,2}[./-]\d{1,2}(?!\d)"
    r"|[0-9一二三四五六七八九十冬腊正]+月(?:份|底|初|末|中|上旬|下旬|[\d初一二三四五六七八九十廿]+)"
    r"|(?:[0-9一二三四五六七八九十廿]+[日号]|[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]日)"
    r"|今天|明天|后天|明日|后日|下周|下个月|月底|月末|周[一二三四五六日天]|星期[一二三四五六日天]"
    r"|[0-9一二三四五六七八九十]+(?:天|周|个月)内|[本下这]月|[上中下]旬|[子丑寅卯辰巳午未申酉戌亥]日"
    r"|[0-9一二三四五六七八九十]+[天周]后")
_TIME = re.compile(
    r"(?<!\d)(?:[01]?\d|2[0-3]):[0-5]\d|(?<![\d第])(?:[01]?\d|2[0-3])点"
    r"|(?:凌晨|早上|上午|中午|下午|傍晚|晚上|今晚|明早|明晚|到|截至)[零〇一二两三四五六七八九十]+点"
    r"|[零〇一二两三四五六七八九十]+点(?:钟|整|半|以?前|以?后|左右)"
    r"|(?<!\d)(?:[01]?\d|2[0-3])时(?:[0-5]?\d分|整|前|后|许|[，。；]|$)"
    r"|[子丑寅卯辰巳午未申酉戌亥]时|今日|今晚|明早|明晚|本周|这周|下下周|下月|次日|翌日"
    r"|(?:这|近|接下来|未来|再过|隔|过)[\d一二两三四五六七八九十几]+个?(?:工作日|天|周|星期|月|小时)"
    r"|[\d一二两三四五六七八九十几]+个?(?:工作日|小时|天|周|星期|月)(?:以?后|之内|内|左右)"
    r"|[\d一二两三四五六七八九十几]+个?工作日|下班前|观察期(?:末|最后一天)")
_TIME_LINK = re.compile(
    r"(?:这|那|该|当|此)(?:一|个)?(?:天|日子|日期|时刻|时间点|时段|节点|两天)"
    r"|(?:这|那)(?:类|些)(?:日子|日期|时间点|时段|节点)"
    r"|(?:这|那)个时间|(?:该|当|那一)日(?!辰)|届时|到时候|若此前|在此之前|在此之后"
    r"|(?:占位|检查|复核)(?:日|时间|节点)|内部确认点|最后一天")
_OUTCOME = re.compile(r"应期|窗口|最强|首选|次选|发放|录用|收到|签约|到账|落地|出结果|兑现|出空|出破|解合|推进"
                      r"|通知|公布|确认|跟进|催问|会有消息|定为|安排|截止|建议")
_CAST = re.compile(r"^[#>*\s]*(?:起卦|起课|排盘时间|卦时|摇卦|本卦起于)(?!后|之后)")
_TIME_HEADING = re.compile(r"^[#>*\s一二三四五六七八九十\d、.（）()]*"
                           r"(?:应期|时间|日期|建议|跟进|操作|行动|检查|安排|首选|次选)[^。！？；\n]{0,18}$")
_DEPENDENT = re.compile(r"^(?:这样(?:一来|即使|就|能)|若此前|到时|按此|在此期间|如果届时|这只是|否则就)")
_DEADLINE_VERDICT = re.compile(
    r"(?:按|视作|视为|当作|判为|算作|说明|意味着|就是)[“「]?(?:未获?(?:该岗)?录用|没有录用|没被录用|被拒|失败|未成|没成)")
_NUMBERED = re.compile(r"(?m)^([一二三四五六七八九十]+、|[（(][一二三四五六七八九十\d]+[)）]|\d+[、.．] *(?!\d))")
_LIST_INTRO = re.compile(
    r"(?:主要|具体)?(?:原因|理由|依据|建议|步骤|安排|做法|要点|注意事项)"
    r"(?:如下|(?:主要)?(?:有|是|分为)?(?:以下)?[一二两三四五六七八九十几\d]+(?:个)?(?:点|条|项|步|方面|原因))"
    r"[。:：]?$")
_UNBOUND = re.compile(r"(?:取|定|选).{0,20}(?:为主用|为用神|为主爻)|主用神?是|最强窗口|首选窗口|"
                      r"偏向能|偏向会|偏向成|最可能|落到你身上|必然|定能|一定会|肯定会|"
                      r"正式通知.{0,6}(?:偏晚|更晚)|书面通知.{0,6}(?:偏晚|更晚)|节点如下|推进应期按|只作副线"
                      r"|(?:占位|检查|复核)(?:日|节点)|(?:到|在)这天")
_RELEASE = r"(?:出空|出旬|解空|出月|换了?月(?:令)?|(?:这一?旬|本旬)过去|解破|填实|条件解除|解除限制)"
_NODE = r"^到了?(?:这|那)(?:种|类|个)?(?:时点|节点)"
_STAGE_CUE = re.compile(r"(?:推进|解除|出空|应期|候选)(?:日(?:期)?|时点|节点|窗口)")
_RELEASE_END = re.compile(rf"(?:(?:{_RELEASE}|{_STAGE_CUE.pattern})(?:[之以]?[前后]|时|日|当天)?|{_NODE})[，,]$")
_TIME_CUE = re.compile(
    rf"{_RELEASE}(?:之?日|当天|当日|[之以]?[前后]|时|的?节点|之际)|(?:等到?|待|到了?){_RELEASE}"
    rf"|{_RELEASE}(?=(?:可以?|适合|作为|当作|再|(?:顶多|至多|最多|只)?是.{{0,20}}(?:时间点|时点|时机|节点)))"
    rf"|{_NODE}")
_CONTACT = re.compile(r"联系|跟进|催问|催办|催款|发邮件|询问|(?:核实|确认|核查)进[度展]|问(?:问)?(?:HR|人事|对方)", re.I)
_RECHECK = re.compile(r"复核|复查|复盘")
_OBSERVE = re.compile(r"留意|关注|等候|等待|观察(?!期|范围|截止)")
_ACTION = re.compile(r"报到|到岗|上班|入职|辞职|设为提醒")
_DENIAL = re.compile(r"不要|不用|不必|无需|不可|不能|不应|不宜|不建议|不代表|不等于|并非|不是|无法|推不出|^别|勿|不妥|不合适")
_UNVERIFIED_HINT = re.compile(r"(?:几|多|[一二三四五六七八九十\d]+)(?:处|个|条)时间提示")
_WINDOW_CLAIM = re.compile(
    r"(?:[盘卦](?:里|中|上)?(?:出现的|只?(?:定下|给出|选定|列出)(?:了|的是?))"
    r"|列出的是[「“]?(?:事项推进|条件解除|限制解除))"
    r"[^，,。！？；]{0,40}(?:窗口|日期|时间提示)")
_VERDICT = re.compile(r"(?:本身|明显)?(?:就是|注定是?|已是)(?:不成|必败|必成)的格局")
_LABEL = {"job_application": "职位录用", "task_completion": "事项完成", "payment_trade": "款项交易",
          "relationship_communication": "沟通", "travel": "出行"}


_IMAGES = dict(zip("乾兑离震巽坎艮坤", "天泽火雷风水山地"))
_SIMPLIFIED = str.maketrans("兌離節風澤為變訟師謙隨蠱臨觀賁剝復無頤過恆遯壯晉損漸歸豐渙濟",
                             "兑离节风泽为变讼师谦随蛊临观贲剥复无颐过恒遁壮晋损渐归丰涣济")


def _plate_name(plate):
    if not isinstance(plate, dict):
        return None
    upper, lower, name = (str(plate.get(key) or "").translate(_SIMPLIFIED)
                          for key in ("上卦", "下卦", "卦"))
    if upper not in _IMAGES or lower not in _IMAGES or not 1 <= len(name) <= 2:
        return None
    if upper == lower:
        return (name, name + "为" + _IMAGES[upper]) if name == upper else None
    return name, _IMAGES[upper] + _IMAGES[lower] + name


def checked_hexagram_names(text, envelope):
    """Correct only a current cast's unambiguous display prefixes, never infer a new cast."""
    rows = (envelope or {}).get("results") or []
    if len({r.get("chart_id") for r in rows if r.get("chart_id")}) > 1:
        return text
    pairs = set()
    for row in rows:
        data = (row.get("result") or {}).get("data") or {}
        chart = (data.get("portable_chart") or {}).get("chart") or {}
        analysis = (data.get("analyses") or {}).get("hexagram") or {}
        primary = _plate_name(chart.get("本卦") or analysis.get("primary"))
        changed = _plate_name(chart.get("之卦") or analysis.get("changed"))
        if primary and changed:
            if primary == changed or chart.get("动爻") == []:
                return text
            pairs.add((primary, changed))
    if len(pairs) != 1:
        return text
    original, changed = pairs.pop()
    # Match in a length-preserving simplified copy, editing only incorrect labels.
    normalized = text.translate(_SIMPLIFIED)

    def pattern(name):
        if "为" in name[1]:
            return re.escape(name[0]) + r"为[天泽火雷风水山地]"
        return r"[天泽火雷风水山地]{2}" + re.escape(name[0])

    lead = r"(?:为|是|得|[:：])?\s*"
    pair = rf"(?:本卦{lead})?(?P<first>{pattern(original)})\s*(?:之|变为|变成|→)\s*(?P<second>{pattern(changed)})"
    single = rf"本卦{lead}(?P<primary>{pattern(original)})|(?:变卦|之卦){lead}(?P<changed>{pattern(changed)})"
    edits = []
    for match in re.finditer(pair + "|" + single, normalized):
        before = re.split(r"[。！？\n]", normalized[:match.start()])[-1]
        if re.search(r"举例|例如|假设|对照|古籍|引用|原文|另[一个]?卦|不是|并非|[「“『《>]", before):
            continue
        for group, name in (("first", original), ("second", changed), ("primary", original), ("changed", changed)):
            if match[group] and match[group] != name[1]:
                edits.append((*match.span(group), name[1]))
    for start, end, replacement in reversed(edits):
        text = text[:start] + replacement + text[end:]
    return text


_LINE = re.compile(r"初[六九]|[六九][二三四五]|上[六九]")
_LINE_QUESTION = re.compile(r"原卦|原盘|这[一张个]?卦|此卦|本卦|变卦|之卦|世应|[世应动变上下初二三四五]爻|第[一二三四五六1-6]爻|爻位|爻名")
_LINE_QUOTES = re.compile(
    r'(?m)^[ \t]*>[^\n]*|「[^」]*」|『[^』]*』|“[^”]*”|‘[^’]*’|《[^》]*》|"[^"\n]*"|\x60[^\x60]*\x60')
_LINE_EXAMPLE = re.compile(
    r"假设|假如|如果|若|例如|举例|对照|另一卦|别卦|古籍|原文|引用|爻辞|并非|不是|不能称|误写|误作|错写|写错|你说|你问")
_PLATE = re.compile(r"本卦|原卦|主卦|变卦|之卦|互卦|错卦|综卦|动化|变为|化为")
_OTHER_PLATE = re.compile(r"互卦|错卦|综卦|[乾坤震巽坎离艮兑]卦|[乾坤震巽坎离艮兑]为[天泽火雷风水山地]|[天泽火雷风水山地]{2}[\u4e00-\u9fff]{1,2}卦")
_POSITION = re.compile(r"(?:第?([初一二三四五上1-6])|第(六))爻[\s*，,（(:：]*(?:为|是|即|叫|叫作|称为|应为)?[\s*]*$")
_TURN = re.compile(r"[\s*]*(?:发?动)?[\s*，,]*(?:变|化|→)(?:成|作|为)?[\s*]*$")
_CHANGED = {"之卦", "变卦", "动化", "变为", "化为"}
_PAIR = re.compile(r"(本卦|变卦|之卦)[与和及、](本卦|变卦|之卦)")
_POLARITY = re.compile(r"[\s*，,（(:：]*(?:为|是|属)?(?:老|少)?([阴阳陰陽])(?=爻|[。），、；\s)]|$)")
_YANG_NAMES = ("初九", "九二", "九三", "九四", "九五", "上九")
_YIN_NAMES = ("初六", "六二", "六三", "六四", "六五", "上六")


def line_values(envelope):
    """Read one complete bottom-up cast. Display order is not storage order."""
    rows = (envelope or {}).get("results") or []
    if not rows or any(not isinstance(row, dict) for row in rows):
        return None
    if len({row.get("chart_id") for row in rows}) != 1:
        return None
    sources = set()
    for row in rows:
        data = (row.get("result") or {}).get("data") or {}
        chart = (data.get("portable_chart") or {}).get("chart") or {}
        analysis = (data.get("analyses") or {}).get("hexagram") or {}
        if chart.get("爻值") is not None:
            values = chart["爻值"]
            if not isinstance(values, list) or len(values) != 6 or any(
                    type(v) is not int or v not in (6, 7, 8, 9) for v in values):
                return None
            sources.add(tuple(values))
        for plate in (chart.get("静态卦盘"), analysis.get("display")):
            if not plate:
                continue
            if not isinstance(plate, dict) or not isinstance(plate.get("爻"), list):
                return None
            by_position = {}
            for line in plate["爻"]:
                if not isinstance(line, dict):
                    return None
                pos, value = line.get("爻位"), line.get("爻值")
                if (type(pos) is not int or not 1 <= pos <= 6 or pos in by_position
                        or type(value) is not int or value not in (6, 7, 8, 9)):
                    return None
                polarity = ("阳", "陽") if value in (7, 9) else ("阴", "陰")
                if line.get("阴阳") is not None and line["阴阳"] not in polarity:
                    return None
                by_position[pos] = value
            if len(by_position) != 6:
                return None
            sources.add(tuple(by_position[p] for p in range(1, 7)))
    return sources.pop() if len(sources) == 1 else None


def _chart_fingerprints(rows):
    hashes = set()
    for entry in rows:
        if not isinstance(entry, dict):
            return None
        result = entry.get("result") or {}
        plate = (result.get("data") or {}).get("portable_chart") or {}
        for source in (plate, result.get("actual_input") or {}):
            if source.get("chart_sha256"):
                hashes.add(source["chart_sha256"])
    return hashes


def _role_groups(envelope):
    rows = (envelope or {}).get("results") or []
    fingerprints = _chart_fingerprints(rows)
    if fingerprints is None or len(fingerprints) > 1:
        return None
    if len({row.get("chart_id") for row in rows}) != 1:
        return None
    matters = {(row.get("context") or {}).get("matter") for row in rows}
    if len(matters - {None, ""}) > 1:
        return None
    return [group for row in rows for group in row.get("role_effects") or []
            if isinstance(group, dict) and group.get("lines")] or None


_BRANCH_ELEMENT = r"[子丑寅卯辰巳午未申酉戌亥][金木水火土]"
_ROLE_SOURCE = re.compile(rf"(?P<name>{_BRANCH_ELEMENT})|(?P<role>[元忌仇]神)|(?P<pos>第六|[初一二三四五上1-6])爻")
_ROLE_TARGET = rf"(?:(?:[用忌元]神?|妻财爻?|财爻?|官鬼爻?|父母爻?|子孙爻?|兄弟爻?|[世应]爻)(?:{_BRANCH_ELEMENT})?|{_BRANCH_ELEMENT})"
_ROLE_ASSERTED = r"(?:已(?:经|然)?|确实|必然|肯定|一定|实际|足以|能够|可以|能|会|直接|直|有效|真正|必)"
_ROLE_RESULT = r"(?:的?作用|的?力量|这条路径)?(?:已经|已然|已|确实|必然)?(?:生效|有效|成立|坐实|起效|起了作用|发挥了作用)"
_ROLE_ACTION = re.compile(
    rf"(?:(?P<assert>{_ROLE_ASSERTED}{{1,4}})?(?P<verb>生扶?|克制?)(?P<target>{_ROLE_TARGET})(?P<result>{_ROLE_RESULT})?"
    rf"|对(?P<object>{_ROLE_TARGET})的?(?P<effect>克制?|生扶?){_ROLE_RESULT})"
    r"(?:[，,](?:化墓|入墓|回头克)(?:[与、和](?:化墓|入墓|回头克))?(?:尚未|未能|没有)(?:真正)?制住(?:它|该爻))?")
_ROLE_CAUTION = re.compile(
    r"未决|未定|待核|待定|尚未|仍需|须看|取决|有待|能否|是否|可能|未必|不一定|难以|未能|未生效|"
    r"不成立|不确定|不足以|不表示|不意味着|不能|不得|没有|不会|不可|不算|方向|关系|假定|仅凭|只能说|本可|[吗么？?]")
_ROLE_NAMES = {"妻": "妻财", "兄": "兄弟", "子": "子孙", "父": "父母", "官": "官鬼", "财": "妻财"}
_ROLE_POS = {n: pos for pos, names in enumerate(("初一1", "二2", "三3", "四4", "五5", "上六6"), 1) for n in names}
_UNRESOLVED = ("mixed_unresolved", "unresolved")


def _day_clashes(envelope):
    """Only use consistent per-line verdicts from a single chart, never provider flags."""
    rows = (envelope or {}).get("results") or []
    hashes = _chart_fingerprints(rows)
    if hashes is None or len(hashes) > 1 or len({r.get("chart_id") for r in rows}) != 1:
        return None
    lines, actors = {}, {}
    for row in rows:
        chart = ((row.get("result") or {}).get("data") or {}).get("portable_chart") or {}
        display = (chart.get("chart") or {}).get("静态卦盘") or {}
        for item in (display.get("爻") or []) if isinstance(display, dict) else []:
            if not isinstance(item, dict) or type(item.get("爻位")) is not int:
                continue
            role = {"應": "应", "应": "应", "世": "世"}.get(item.get("世应角色"))
            if role:
                actors[item["爻位"]] = role + "爻"
        for line in row.get("day_clash_effects") or []:
            if not isinstance(line, dict) or line.get("status") not in ("pending", "dark_moving", "day_break"):
                return None
            pos = line.get("position")
            if type(pos) is not int or not 1 <= pos <= 6:
                return None
            if pos in lines and any(lines[pos].get(k) != line.get(k) for k in ("branch", "status")):
                return None
            lines[pos] = line
    if any(line["status"] == "pending" for line in lines.values()):
        return {pos: dict(line, actor=actors.get(pos)) for pos, line in lines.items()}
    return None


_CLASH_POSITION = re.compile(rf"{_LINE.pattern}|(?:第六|(?<![这那同某每各哪有])一|[初二三四五上1-6])爻")
_NAMED_POSITION = {label: pos for labels in (_YANG_NAMES, _YIN_NAMES) for pos, label in enumerate(labels, 1)}
_CLASH_CONDITION = re.compile(r"假设|假如|假定|假使|如果|若|即使|即便|哪怕|就算|纵使|倘使|倘若")
_CLASH_EXAMPLE = re.compile(
    r"例如|举例|另一卦|别卦|变卦|之卦|变爻|一般(?:来说|而言)|你说|你问|原问|指的是"
    r"|(?:日破|暗动).{0,4}还是(?:算|属|属于|判为)?(?:日破|暗动)")
_CLASH_CAUTION = re.compile(
    r"(?:暗动|日破)[*_\s]*(?:是指|指的?是|指静爻|的定义|的条件|的前提|的区别)|"
    r"一律(?:叫|判|断|算|定|当|视)|"
    r"不能(?:直接|把(?:日破|暗动)|.{0,12}(?:断|判|说|定|视|算|认|按|当))|不具备|所需|"
    r"并非|不是|不算|不作|未必|不一定|未成立|不成立|尚未|还未|无法|未能|可能|"
    r"无定论|未确认|不确定|不足以|难以|的表述|的说法|"
    r"能否|是否|与否|到底|(?:日破|暗动).{0,5}或(?:者)?(?:日破|暗动)|"
    r"待判断|待核|待定|未定|待查|待确认|候选|标记|不代表|不宜|苗头|之象|[吗么]")
_CLASH_VERDICT = re.compile(
    r"(?P<prefix>(?:已经|已|确实|肯定|一定)?(?:判为|断为|构成|属于|算作|算是|冲成|冲为|冲而|成|为|是)?)"
    r"(?:日破|暗动|日上(?:也|又)破)(?:(?:已(?:经)?)?(?:成立|坐实))?"
    rf"(?P<action>[生克](?:{_ROLE_TARGET}|[世应]))?")
_CLASH_NEGATED_PREDICATE = re.compile(
    r"(?:不(?:能|可|宜|应|会|曾)?|没(?:有)?|未(?:能)?|无从|无法|难以|谈不上)"
    r"(?:再|就|被|把|将|予以|直接|正式|明确|最终|实际|简单|单独|绝对|轻易|确认|认定|"
    r"视作|叫作|列入|成立|按|作|当|断|定|算|判|称|是|为|成|属|[“”*_\s]){0,16}$")
_CLASH_MENTION = re.compile(
    r"(?:月日|日月|日辰|日建|日)(?:[甲乙丙丁戊己庚辛壬癸])?(?:[子丑寅卯辰巳午未申酉戌亥][木火土金水]?)?"
    rf"(?:又来|再|又|也|一同|一起|同时|相)?冲(?:克|起|它|{_BRANCH_ELEMENT}|[子丑寅卯辰巳午未申酉戌亥](?=[，,]|$))?")


def _pending_clash(lines, before, after, *, explicit=False):
    # Resolve the actor independently of the line.
    context = re.sub(rf"(?:月建|日辰|月令|日建)(?:[甲乙丙丁戊己庚辛壬癸])?{_BRANCH_ELEMENT}", "", before)
    for part in reversed(re.split(r"[，,：:]", context)):
        positions = _CLASH_POSITION.findall(part)
        branches = re.findall(_BRANCH_ELEMENT, part)
        actors = re.findall(r"[世应]爻", part)
        if not positions and not branches and not actors:
            continue
        if positions:
            label = positions[-1]
            pos = _ROLE_POS[label[-2]] if label.endswith("爻") else _NAMED_POSITION[label]
            lines = {pos: lines[pos]} if pos in lines else {}
        if branches:
            lines = {p: line for p, line in lines.items() if line.get("branch") == branches[-1][0]}
        if actors and ((explicit and not positions and not branches) or any(line.get("actor") for line in lines.values())):
            lines = {p: line for p, line in lines.items() if line.get("actor") == actors[-1]}
        break
    else:
        # An unnamed verdict in a summary is only attributable to a unique clash.
        if explicit:
            return None
        if not (re.search(r"月破|日辰(?!冲静爻)|日又冲|官鬼|父母|妻财|兄弟|子孙|用神|[本此原]卦|结论|总结", before)
                or re.search(r"^、.{1,22}(?:都还在|并见|仍在)", after)):
            return None
    if len(lines) == 1:
        line, = lines.values()
        if line["status"] == "pending":
            return line


def _conditional_clash(before):
    # A later hypothetical does not erase an earlier categorical assertion.
    scope = re.split(r"[，,](?:但(?:是)?|然而|不过|实际(?:上)?|本盘|此卦|本卦)", before)[-1]
    return bool(_CLASH_CONDITION.search(scope))


def _complete_day_clashes(text, lines):
    """A factual clash mentioned without its qualification needs one note per affected line."""
    visible = _LINE_QUOTES.sub(lambda m: " " * len(m[0]), text)
    mentions, evidence = {}, {}
    for sentence in re.finditer(r"[^。！？?；;\n]+[？?]?", visible):
        body = sentence[0]
        if body.endswith(("？", "?")) or _CLASH_EXAMPLE.search(body) or _DENIAL.search(body):
            continue
        for match in _CLASH_MENTION.finditer(body):
            before, after = body[:match.start()], body[match.end():]
            if _conditional_clash(before):
                continue
            if re.match(r"究竟|到底|是否|能否|的(?:条件|含义|定义|判断依据|判定标准)", after):
                continue
            if re.search(r"并未|未受|未逢|没有|不受|不继承|不算|不构成|未遭|(?:不|未)$", before):
                continue
            if re.search(r"(?:暗动|日破)(?:的苗头|之象|候选)|是否成暗动|不(?:作|算|判为)(?:暗动|日破)", after):
                continue
            line = _pending_clash(lines, before, after, explicit=True)
            if not line or not line.get("pending"):
                continue
            pos = line["position"]
            qualifier = re.match(r"(?:性质)?(?:仍|尚)?待判断", after)
            end = sentence.start() + match.end() + (qualifier.end() if qualifier else 0)
            mentions.setdefault(pos, (end, match[0]))
            evidence[pos] = evidence.get(pos, "") + body
    edits = []
    for pos, (end, term) in mentions.items():
        # A later explanation can complete a short reference in the opening summary.
        context = evidence[pos]
        if len(lines) == 1:
            context += " ".join(re.findall(
                r"日冲[（(]?(?:性质|暂作|列为)?待判(?:断)?|须核解破|月破.{0,8}(?:解除|解开)|解除月破", visible))
        needed = []
        if not re.search(r"待判|待定|尚未确定|暂不定性|性质待核|日冲.{0,8}未决", context):
            needed.append(("性质" if term == "日冲" else "日冲性质") + "待判断")
        for reason in lines[pos]["pending"]:
            if "月破" in reason:
                if re.search(r"解破|月破.{0,8}(?:解除|解开)|解除月破", context):
                    continue
                reason = "须核解破" if "月破" in evidence[pos] else "月破，须核解破"
            elif reason in context or ("有气与受制" in reason and re.search("有气.{0,4}受制", context)):
                continue
            needed.append(reason)
        if needed:
            edits.append((end, "（" + "，".join(needed) + "）"))
    for end, note in reversed(edits):
        text = text[:end] + note + text[end:]
    return text


def _asserts_day_clash(before, match, after):
    """Require a verdict or an immediately attached line label, not just a nearby subject."""
    if _conditional_clash(before):
        return False
    # Negation belongs to its predicate, including intervening modifiers.
    if _CLASH_NEGATED_PREDICATE.search(before):
        return False
    clause = re.split("[，,]", before)[-1] + match[0] + re.split("[，,]", after)[0]
    if _CLASH_CAUTION.search(clause) or before.endswith(("无", "难言")):
        return False
    if re.search(r"究竟|还是|接近|更像|倾向|偏向|似乎|可能性", clause):
        return False
    if match["prefix"] or match["action"] or match[0].endswith(("成立", "坐实")):
        return True
    # A list item can carry a verdict. Avoid inheriting labels across rules.
    left = re.sub(r"[*_\s]", "", before)
    if left.endswith("按"):
        return bool(re.search(rf"(?:{_CLASH_POSITION.pattern}|{_BRANCH_ELEMENT}|[世应]爻)[，,]?(?:就|应|可)?按$", left))
    return bool(re.search(rf"(?:{_CLASH_POSITION.pattern}|{_BRANCH_ELEMENT}|月破|[世应]爻|官鬼|父母|妻财|兄弟|子孙|用神)"
                          r"(?:[，,、：:]|又|再|兼|也|还|仍|已|逢|且|同样|同时|本身|临|有)*$", left)
                or re.search(r"(?:[，,、：:]|兼|逢|又|再|仍|亦|也|且|已)$", left)
                or re.match(r"^、.{1,22}(?:都还在|并见|仍在)", after))


def checked_day_clashes(text, lines):
    """Correct affirmative claims only, leaving quotations and unrelated lines intact."""
    if not lines:
        return text
    visible = _LINE_QUOTES.sub(lambda m: " " * len(m[0]), text)
    edits = []
    for sentence in re.finditer(r"[^。！？?；;\n]+[？?]?", visible):
        body = sentence[0]
        if body.endswith(("？", "?")) or _CLASH_EXAMPLE.search(body):
            continue
        for match in _CLASH_VERDICT.finditer(body):
            before, after = body[:match.start()], body[match.end():]
            if not _asserts_day_clash(before, match, after):
                continue
            line = _pending_clash(lines, before, after)
            if not line:
                continue
            reasons = "、".join(line.get("pending") or [])
            if "月破" in before:
                reasons = reasons.removeprefix("月破，")
            detail = "性质待判断" + ("，" + reasons if reasons else "")
            if match["action"]:
                detail += f"，能否{match['action']}仍待核"
            # Replace both sides of a contrast together.
            alternative = re.match(r"[，,]?\s*(?:而|并)?(?:不是|非|不属于|不算)(?:日破|暗动)", after)
            if alternative and not match["action"]:
                end = sentence.start() + match.end() + alternative.end()
                edits.append((sentence.start() + match.start(), end,
                              _COPY["checked_day_clashes"].format(detail)))
                continue
            if match["prefix"] in ("冲成", "冲为", "冲而"):
                replacement = f"冲（{'' if before.endswith('日') else '日冲'}{detail}）"
            elif before.endswith(("方向", "结论", "判断", "性质", "结果", "状态")):
                replacement = f"仍待核实（日冲{detail}）"
            else:
                lead = "、" if before.endswith("月破") else ""
                if before.endswith(("爻", "木", "火", "土", "金", "水")):
                    lead = "受"
                replacement = f"{lead}日冲（{detail}）"
            edits.append((sentence.start() + match.start(), sentence.start() + match.end(), replacement))
    for start, end, replacement in reversed(edits):
        text = text[:start] + replacement + text[end:]
    return _complete_day_clashes(text, lines)


def _line_name(line):
    return (line.get("branch") or "") + (line.get("element") or "")


def _role_routes(groups):
    for group in groups:
        for line in group.get("lines") or []:
            if not isinstance(line, dict):
                continue
            paths = line.get("paths") or []
            for path in paths:
                if isinstance(path, dict):
                    yield group, line, path
            # A relational-only line has no active paths. Index its directions
            # solely to reject a claim of actual effect, never to grant one.
            if not paths and line.get("status") == "relational_only":
                for verb, target in {"仇神": [("生", "忌神"), ("克", "元神")],
                                     "元神": [("生", "用神")], "忌神": [("克", "用神")]}.get(line.get("role"), ()):
                    yield group, line, dict(relation=verb, target=target, status="relational_only")


def _role_candidates(routes, before, verb, target):
    """Bind both ends. A shared source can have different verdicts for different uses."""
    candidates = []
    named_target = re.search(_BRANCH_ELEMENT, target)
    label = re.sub(_BRANCH_ELEMENT, "", target).removesuffix("爻")
    for group, line, path in routes:
        if path.get("relation") != verb or path.get("target") not in ("用神", "元神", "忌神"):
            continue
        names = {path["target"], path["target"][0]}
        if path["target"] == "用神":
            role = group.get("role")
            names.add(_ROLE_NAMES.get(role, role))
            if "妻财" in names:
                names.add("财")
        if named_target and not any(
                _line_name(l) == named_target[0] and (
                    l.get("position") == group.get("position") if path["target"] == "用神"
                    else g is group and l.get("role") == path["target"])
                for g, l, _ in routes):
            continue
        if not label or label in names:
            candidates.append((group, line, path))
    # Prefer the nearest named actor. A month/day reference is not the source line.
    context = re.sub(rf"(?:月建|日辰|月令|日建)(?:[甲乙丙丁戊己庚辛壬癸])?{_BRANCH_ELEMENT}", "", before)
    # An earlier target cannot supply the next source.
    context = _ROLE_ACTION.sub("", context)
    for part in reversed(re.split("[，,：:、]", context)):
        sources = list(_ROLE_SOURCE.finditer(part))
        if not sources:
            continue
        for source in sources:
            if source["pos"]:
                pos = _ROLE_POS[source["pos"][-1]]
                candidates = [c for c in candidates if c[1].get("position") == pos]
            elif source["name"]:
                candidates = [c for c in candidates if _line_name(c[1]) == source["name"]]
            else:
                candidates = [c for c in candidates if c[1].get("role") == source["role"]]
        return candidates
    return []


def _unique_route(candidates):
    keys = {(g.get("scope"), g.get("role"), g.get("position"), g.get("conditional"),
             l.get("position"), l.get("role"), p.get("target"), p.get("status")) for g, l, p in candidates}
    return candidates[0] if len(keys) == 1 else None


def _role_limit(route, verb, target):
    """The status belongs to this edge, not every action of the same actor."""
    _, line, path = route
    status = path.get("status")
    if status in _UNRESOLVED or status == "conditional":
        conditions = [s for s in ("化墓", "入墓", "回头克", "合绊或冲开") if s in (line.get("note") or "")]
        reason = "，须结合" + "、".join(conditions) + "判断" if conditions else ""
        return _COPY["role_limit"].format(verb, target, reason)
    if status == "blocked":
        return f"{verb}{target}的路径受阻"
    if status == "missing_target":
        return _COPY["role_limit_2"].format(path['target'], verb, target)
    if status == "relational_only":
        return _COPY["role_limit_3"].format(verb, target)
    if status == "inactive":
        return f"当前无力{verb}{target}"
    if status == "redirected_continuous_generation":
        return _COPY["role_limit_4"]
    return None


# A self-authored summary may be in quotes. Check both adjacent edges in
# the same analysis, without changing the handling of quotations elsewhere.
_CHAIN_HEAD = rf"(?:仇神(?:{_BRANCH_ELEMENT})?|{_BRANCH_ELEMENT})"
_CHAIN_MIDDLE = rf"(?:[忌元]神?(?:{_BRANCH_ELEMENT})?|{_BRANCH_ELEMENT})"
_ROLE_CHAIN = re.compile(
    rf"(?P<first>{_CHAIN_HEAD})(?P<v1>[生克])(?P<t1>{_CHAIN_MIDDLE})"
    rf"\s*(?:[，,、→]|->|再|又|继而)\s*"
    rf"(?P<second>{_CHAIN_MIDDLE})(?P<v2>[生克])(?P<t2>{_ROLE_TARGET})")
_QUOTED_EFFECT = re.compile(
    rf'[“「"](?P<source>(?:[元忌仇]神)?{_BRANCH_ELEMENT}|[元忌仇]神)'
    rf'(?P<verb>生扶?|克制?)(?P<target>{_ROLE_TARGET})[”」"]')
_ROLE_CAUSE = re.compile(r"(?:[，,]\s*)?(?:从而|进而|直接)?(?:导致|造成|致使|使得|"
                         r"(?:回款|尾款|资金|财路|付款|款项)(?:因此|由此))[^，,。；！？\n]{1,36}(?=[，,]|$)")
_ROLE_RESERVATION = re.compile(r"受限|不通|方向|风险|只是|仅有|不成立|待核|未决|能否|有待|"
                               r"未必|不确定|未确定|不等于|未能|尚未|无力|不代表|不能|不足以|没有|未见|需核|取决于")
_ROLE_ATTRIBUTION = re.compile(r"古籍|古书|书中|原文|原话|引用|摘录|转述|你说|你问|你提到|用户|举例|假设|如果|假如|若|《")
_FINAL_RESTRAINT = re.compile(
    rf"(?P<actor>(?:忌神)?{_BRANCH_ELEMENT})(?:已(?:经)?|因此)?(?:完全无力|彻底无力|被制死)"
    rf"|回头克(?P<restrained>{_BRANCH_ELEMENT})[^。！？；\n]{{0,24}}?[，,](?P<result>(?:阻力|忌神)被(?:自己的?)?变爻(?:收住|制死|完全制住))")


def _chain_limit(match, routes):
    first = _role_candidates(routes, match["first"], match["v1"], match["t1"])
    second = _role_candidates(routes, match["second"], match["v2"], match["t2"])
    pairs = [(a, b) for a in first for b in second if a[0] is b[0] and a[2]["target"] == b[1]["role"]]
    # A role without a path in a different scope cannot identify this chain.
    actual = [(a, b) for a, b in pairs if a[1].get("paths") and b[1].get("paths")]
    if actual:
        pairs = actual
    a = _unique_route([x for x, _ in pairs])
    b = _unique_route([y for _, y in pairs])
    if not a or not b or all(x[2].get("status") == "effective" for x in (a, b)):
        return None
    steps = []
    for route in (a, b):
        _, line, path = route
        verb, target = path["relation"], path["target"]
        limit = _role_limit(route, verb, target)
        if limit:
            steps.append(line["role"] + limit)
        elif path.get("status") == "effective":
            steps.append(line["role"] + verb + target + "成立")
        else:
            return None
    return "，".join(steps) + _COPY["chain_limit"]


def _checked_role_summary(sentence, routes):
    """A verdict outside quotation marks can assert the whole quoted relation."""
    match = _ROLE_CHAIN.search(sentence) or _QUOTED_EFFECT.search(sentence)
    if not match or _ROLE_ATTRIBUTION.search(sentence) or _LINE_EXAMPLE.search(sentence):
        return sentence
    prefix, suffix = sentence[:match.start()], sentence[match.end():]
    if (_DENIAL.search(prefix) or _ROLE_RESERVATION.search(suffix)
            or re.search(r"可能|是否|[？?]|(?:吗|么)$", sentence)):
        return sentence
    verdict = re.match(r'[”」"]?(?:[，,])?(?:(?:这条|该)?(?:作用)?链(?:条)?|这条路|这段关系)?'
                       r'(?:已经|已|直接|因此|确实)?(?:卡住|拖住|堵住|挡住|导致|造成|生效|成立|坐实|发挥作用|已成|起效)', suffix)
    if not verdict:
        return sentence
    if match.re is _ROLE_CHAIN:
        replacement = _chain_limit(match, routes)
    else:
        route = _unique_route(_role_candidates(routes, match["source"], match["verb"][0], match["target"]))
        limit = route and _role_limit(route, match["verb"], match["target"])
        replacement = limit and match["source"] + limit
    if not replacement:
        return sentence
    start = max(prefix.rfind(p) for p in "，,：:") + 1
    tail = re.search("[，,].*", suffix[verdict.end():])
    return prefix[:start] + replacement + (tail[0] if tail else "")


def _checked_restraint(body, routes):
    """A pending 克用 verdict supports neither definite harm nor complete neutralization."""
    if _ROLE_ATTRIBUTION.search(body) or _DENIAL.search(body) or _ROLE_CAUTION.search(body):
        return body

    def qualify(m):
        name = m["actor"] or m["restrained"]
        route = _unique_route(_role_candidates(routes, name, "克", "用神"))
        if not route or route[1]["role"] != "忌神" or route[2]["status"] not in _UNRESOLVED:
            return m[0]
        if m["result"]:
            return m[0].removesuffix(m["result"]) + _COPY["qualify"]
        return name + _COPY["qualify_2"]

    return _FINAL_RESTRAINT.sub(qualify, body)


def checked_role_effects(text, groups):
    """Keep each claim within the verdict on its actual source and target."""
    routes = list(_role_routes(groups or []))
    if not any(p.get("status") != "effective" for _, _, p in routes):
        return text

    def check_summary(m):
        body = _checked_role_summary(m[0], routes)
        if _LINE_QUOTES.search(body) or _LINE_EXAMPLE.search(body):
            return body
        return _checked_restraint(body, routes)

    text = re.sub(r"[^。！？?；;\n]+[？?]?", check_summary, text)
    visible = _LINE_QUOTES.sub(lambda m: " " * len(m[0]), text)
    edits = []
    for sentence in re.finditer(r"[^。！？?；;\n]+[？?]?", visible):
        body = sentence[0]
        if _LINE_EXAMPLE.search(body) or body.endswith(("？", "?")):
            continue
        for action in _ROLE_ACTION.finditer(body):
            before, after = body[:action.start()], body[action.end():]
            clause = re.split("[，,]", before)[-1] + re.split("[，,]", after)[0]
            if (_DENIAL.search(clause) or _ROLE_CAUTION.search(clause)
                    or before.endswith(("不", "未", "难", "无力", "不足"))):
                continue
            verb, target = action["verb"] or action["effect"], action["target"] or action["object"]
            # Potential capacity is compatible with a blocked real path.
            if (action["assert"] in ("能", "能够", "可以") and not action["result"]
                    and re.search(r"(?:本来|原本)(?:是)?$", before)):
                continue
            asserted = action["assert"] or action["result"] or action["effect"] or before.endswith(("旺动", "发动"))
            # A bare actor→target statement can also assert a result. Do not
            # treat a definition, a heading or a qualified risk as such.
            if not asserted and (not re.search(rf"(?:{_ROLE_SOURCE.pattern})$", before)
                                 or not re.match(r"^(?:$|[，,、]|导致|造成|从而)", after)
                                 or re.search(r"五行|关系|方向|仅论", before)):
                continue
            following = re.split("[，,]", after.lstrip("，,"))[0]
            if (_ROLE_RESERVATION.search(following) or re.match(r"(?:但|不过|然而).*(?:受阻|无根|受制|不通)", following)):
                continue
            route = _unique_route(_role_candidates(routes, before, verb[0], target))
            if not route or (not asserted and route[2].get("status") not in _UNRESOLVED):
                continue
            limit = _role_limit(route, verb, target)
            if not limit:
                continue
            lead = "，但" if before.endswith(("旺动", "发动")) else ""
            cause = _ROLE_CAUSE.match(after)
            end = action.end() + (cause.end() if cause else 0)
            correction = lead + limit + ("，只能提示风险" if cause else "")
            edits.append((sentence.start() + action.start(), sentence.start() + end, correction))
    for start, end, replacement in reversed(edits):
        text = text[:start] + replacement + text[end:]
    return text


def checked_line_names(text, values, question=""):
    """Correct line names only in assertions about this cast, preserving quotations."""
    if not values or len(values) != 6:
        return text
    question = question or ""
    if not _LINE.search(text) and "爻名" not in question:
        return text
    visible = _LINE_QUOTES.sub(lambda m: " " * len(m[0]), text)
    # A named comparison is ambiguous. Only the two uniform casts can be
    # identified here without importing a second hexagram calculator.
    uniform = (r"乾卦|乾为天" if all(v in (7, 9) for v in values) else
               r"坤卦|坤为地" if all(v in (6, 8) for v in values) else None)

    def other_plate(s):
        return _OTHER_PLATE.search(re.sub(uniform, "", s) if uniform else s)

    asked = set(_PLATE.findall(question or ""))
    asks_changed = bool(asked & _CHANGED)
    asks_both = asks_changed and bool(asked & {"主卦", "本卦", "原卦"})
    edits = []
    # Expand a single requested label only if its polarity matches.
    targets = set(re.findall(r"第([一二三四五六])爻", question))
    if (len(targets) == 1 and "爻名" in question and not asks_changed
            and not other_plate(question) and not re.search(r"不要|不用|无需|别写|不必|假如|假设", question)):
        number = targets.pop()
        pos = "一二三四五六".index(number)
        yang = values[pos] in (7, 9)
        label = (_YANG_NAMES if yang else _YIN_NAMES)[pos]
        sign = "[阳陽]" if yang else "[阴陰]"
        listing = rf"(?:^|[。；;\n])\s*(?:第?{number}爻单列[：:]\s*)?(第?{number}爻)[，,]\s*{sign}爻"
        found = list(re.finditer(listing, visible))
        if len(found) == 1 and _YIN_NAMES[pos] not in text and _YANG_NAMES[pos] not in text:
            edits.append((found[0].end(1), 0, f"（{label}）"))
    for sentence in re.finditer(r"[^。！？!?；;\n]+[。！？!?；;]?", visible):
        part = sentence[0]
        if part.endswith(("?", "？")) or _LINE_EXAMPLE.search(part) or other_plate(part):
            continue
        matches = list(_LINE.finditer(part))
        pair = _PAIR.search(part)
        if pair and (len(matches) != 2 or not re.search(r"分别|依次", part)):
            continue
        for index, match in enumerate(matches):
            left, right = part[:match.start()], part[match.end():]
            if re.search(r"农历|正月|月$|旧历|上个卦", left) or re.match(r"[年月日号天次个百千万\d]|之尊", right):
                continue
            name = match[0]
            # Require a single token across the two characters.
            if name.startswith("上") and (left.endswith(("加", "配", "算", "遇", "赶", "叠", "盘", "以", "图"))
                                        or re.match(r"冲|合|亲|神|宫|星|成|个|条|种|十", right)):
                continue
            pos = "初二三四五上".index(name[-1] if name[0] in "六九" else name[0])
            position = _POSITION.search(left)
            if position and (position[1] or position[2]) not in ("初一1", "二2", "三3", "四4", "五5", "上六6")[pos]:
                continue
            # A description of the changed cast can be followed by a fresh
            # statement about the original moving line, even in one sentence.
            clause = re.split(r"[，,：:]", left if index else left.rstrip(" *：:"))[-1]
            plates = [pair[index + 1]] if pair else _PLATE.findall(clause)
            transition = index and _TURN.fullmatch(left[matches[index - 1].end():])
            if transition:
                if matches[index - 1][0] not in (_YIN_NAMES[pos], _YANG_NAMES[pos]):
                    continue
                plates = ["变卦"]
            elif not plates and ("动爻" in clause or re.match(r"[\s*]*(?:为|是)?老[阴阳陰陽]", right)):
                plates = ["本卦"]
            elif not plates and _CHANGED.intersection(_PLATE.findall(left)):
                continue
            if not plates and (asks_both or other_plate(question or "")):
                continue
            direct = not left.strip(" *") and _LINE_QUESTION.search(question or "")
            if not (direct or position or plates or re.search(r"世爻|应爻|爻位|动爻|纳甲|父母|官鬼|妻财|兄弟|子孙", clause)
                    or re.match(r"[\s*（(]*(?:持世|为[世应]|[爻动变化]|[甲乙丙丁戊己庚辛壬癸]?[子丑寅卯辰巳午未申酉戌亥][金木水火土])", right)):
                continue
            value = values[pos]
            changed = plates[-1] in _CHANGED if plates else asks_changed
            if changed and not any(v in (6, 9) for v in values):
                continue
            # Moving yin (6) becomes yang, moving yang (9) becomes yin.
            yang = value in ((6, 7) if changed else (7, 9))
            label = (_YANG_NAMES if yang else _YIN_NAMES)[pos]
            if label != name:
                edits.append((sentence.start() + match.start(), 2, label))
            # Only an immediately attached polarity describes this same line.
            sign = _POLARITY.match(right)
            if sign:
                expected = ("陽" if yang else "陰") if sign[1] in "陰陽" else ("阳" if yang else "阴")
                if sign[1] != expected:
                    edits.append((sentence.start() + match.end() + sign.start(1), 1, expected))
    for start, length, name in sorted(edits, reverse=True):
        text = text[:start] + name + text[start + length:]
    return text


def asks_timing(question):
    return bool(_WHEN.search(question or "") or _release_advice(question or ""))


def contains_date(text):
    compact = re.sub(r"[\s*_\u200b]", "", unicodedata.normalize("NFKC", text))
    return bool(_DATE.search(compact) or _TIME.search(compact))


def _time_reference(text):
    return contains_date(text) or bool(_TIME_LINK.search(re.sub(r"[\s*_\u200b]", "", text)))


def _deadline_verdict(text):
    # An observation cutoff is not evidence of a negative outcome, either.
    return any(not re.search(r"不能|不可|不宜|不要|不应|不代表|并非|并不|不等于|无法|不$|没法",
                             text[max(0, m.start() - 12):m.start()])
               for m in _DEADLINE_VERDICT.finditer(text))


def _release_advice(text, *, rejected=False):
    """Rewrite only an appointment derived from a release. Keep adjacent caveats."""
    pieces = re.split(r"(?<=[，,。！？；])", text)
    changed = False
    for i, piece in enumerate(pieces):
        compact = re.sub(r"[\s*_\u200b“”「」]", "", piece)
        if _DENIAL.search(compact):
            continue
        observe = _OBSERVE.search(compact)
        if not (observe or _CONTACT.search(compact) or _ACTION.search(compact) or _RECHECK.search(compact)):
            continue
        # Keep the time modifier attached to its action.
        previous = re.sub(r"[\s*_\u200b“”「」]", "", pieces[i-1]) if i else ""
        linked = _RELEASE_END.search(previous) and not _DENIAL.search(previous)
        if linked:
            compact = previous + compact
            pieces[i-1] = ""
        stage = _STAGE_CUE.search(compact)
        if not (linked or stage or _TIME_CUE.search(compact) or (rejected and re.search("那时|此时|这(?:个|些)?时点", compact))):
            continue
        changed = True
        pieces[i] = ("可以留意对方的实际反馈，无需按候选日期等待。" if observe
                     else "可以直接向对方核实进展，跟进时间以实际约定为准。" if _CONTACT.search(compact)
                     else "可根据实际进展再复核。" if _RECHECK.search(compact)
                     else "具体行动时间应以实际约定或正式通知为准。")
        if i+1 < len(pieces) and piece.endswith(("，", ",")):
            # The next denial can have the removed condition as its implicit subject.
            release = re.search(_RELEASE, compact)
            subject = release[0] if release else "未经核实的时间" if stage else "条件解除"
            pieces[i+1] = re.sub(r"^(?:但|也|不过)?(?=不等于|不代表|不意味着|不能当作|不能拿来)", subject, pieces[i+1])
            pieces[i+1] = pieces[i+1].replace("不要把它当", f"不要把{subject}当")
    return "".join(pieces) if changed else None


def _claims_window(text):
    # A refusal may be followed by a separate claim about the chart after a colon.
    return any(_WINDOW_CLAIM.search(piece) and not re.search(r"没有|未|不能|无法|并非|假设|如果|即使", piece)
               for piece in re.split(r"[，,：:。！？；]", text))


def _checked_body(text, *, unbound, official, has_windows=False):
    """Keep independent analysis, never splice a date's consequences onto another paragraph."""
    kept = []
    rejected = False
    for paragraph in re.split(r"\n[ \t]*\n+|\n(?=#{1,6}\s)", text.strip()):
        if rejected and _DEPENDENT.match(paragraph.lstrip()):
            continue
        prefix = []
        for part in re.split(r"(?<=[。！？；])|(?<=\n)", paragraph):
            cast_fact = _CAST.match(part) and not _OUTCOME.search(part)
            if unbound and not cast_fact:
                clean = _release_advice(part, rejected=rejected)
                if clean:
                    part, rejected = clean, True
            if unbound and _UNVERIFIED_HINT.search(part) and not _DENIAL.search(part):
                rejected = True
                continue
            if unbound and not has_windows and _claims_window(part):
                rejected = True
                part = (_COPY["checked_body"] if part.endswith("；") and "推进" in part and "解除" in part
                        else _COPY["checked_body_2"])
            if unbound and _VERDICT.search(part) and not _DENIAL.search(part):
                part = _VERDICT.sub("仅凭这些情况还不能判定成败", part)
                rejected = True
            # Continue checking other dates after a denial.
            probe = re.sub(rf"({_RELEASE})当天", r"\1", part) if _DENIAL.search(part) else part
            if ((_time_reference(probe) and not cast_fact)
                    or _deadline_verdict(part)
                    or (unbound and _UNBOUND.search(part))
                    or (official and re.search("推迟|提前公布|延期", part))
                    or "应期核对" in part):
                rejected = True
                # Drop the dependent tail, including list items and instructions after
                # a semicolon. A preceding heading must not introduce the next section.
                while prefix and not (prefix[-1].rstrip().endswith(("。", "！", "？"))
                                      or _CAST.match(prefix[-1])):
                    prefix.pop()
                title = "".join(prefix).strip("* \n")
                if (_NUMBERED.match(title) and re.fullmatch(r"[^，。！？；\n]{1,13}。", title)):
                    prefix.clear()
                if not title and kept:
                    last = kept[-1].strip("* ")
                    if (_TIME_HEADING.fullmatch(last)
                            or (_NUMBERED.match(last) and re.fullmatch(r"[^。！？；\n]{1,16}", last))):
                        kept.pop()
                break
            prefix.append(part)
        clean = "".join(prefix).strip()
        if clean:
            kept.append(clean)
    if rejected:
        # A count or list introduction no longer describes the filtered paragraphs.
        kept = [p for p in kept if not _LIST_INTRO.fullmatch(p.strip("*# "))]
    body = "\n\n".join(kept)
    if rejected:
        # Removed paragraphs can leave an affirmative opener or a list starting at item two.
        body = re.sub(r"^(?:可以|好的|没问题|行)[。！]\s*|^原因在于[，,]", "", body)
        if _NUMBERED.findall(text) != _NUMBERED.findall(body):
            body = _NUMBERED.sub("", body)
    return body, rejected


def _current_timing_rows(rows):
    """Resolve retries in turn order, keeping each decision and its evidence together."""
    attempts = []
    scenes = {}
    for row in rows:
        effect = row.get("timing_effects")
        if not effect:
            continue
        key = (row.get("chart_id"), effect.get("chart_sha256"),
               effect.get("matter"), effect.get("event"))
        scene = effect.get("scene") or None
        attempts.append((key, scene, row))
        if scene and all(key):
            scenes.setdefault(key, set()).add(scene)

    # An initial attempt can lack a scene until focus_target is supplied.
    # Only resolve it when this exact chart and event have one unambiguous scene.
    latest = {}
    for key, scene, row in attempts:
        choices = scenes.get(key, ())
        if scene is None and len(choices) == 1:
            (scene,) = choices
        # A later denial also supersedes an earlier grant. Never pool windows.
        latest[key, scene] = row
    return list(latest.values())


def _sections(rows):
    lines = []
    for row in _current_timing_rows(rows):
        effect = row["timing_effects"]
        event = effect.get("event")
        label = _LABEL.get(effect.get("scene"), "所问事项")
        if (row.get("arguments", {}).get("parameters") or {}).get("focus_target") == "document":
            label = "通知文书"
        if isinstance(event, str) and re.fullmatch(r"[\w\u3400-\u9fff ]{1,48}", event) and not _time_reference(event):
            label = event
        windows = []
        result_seen = False
        selected = [g for g in effect.get("groups") or []
                    if g.get("selected") is True and g.get("scope") == "event"]
        chart_hash = ((row.get("result") or {}).get("actual_input") or {}).get("chart_sha256")
        if (effect.get("timing_authorized") is True and event and effect.get("matter")
                and effect.get("chart_sha256") and (not chart_hash or chart_hash == effect["chart_sha256"])
                and len(selected) == 1):
            group = selected[0]
            if group.get("line_id") and type(group.get("position")) is int and 1 <= group["position"] <= 6:
                for w in group.get("windows") or []:
                    stage = w.get("stage")
                    if stage == "可能结果":
                        if (effect.get("result_date_allowed") is not True
                                or w.get("result_date_allowed") is not True or w.get("recheck") != []):
                            continue
                    elif stage not in ("条件解除", "事项推进") or w.get("result_date_allowed") is not False:
                        continue
                    obs = effect.get("observation") or {}
                    try:
                        start, end = (datetime.fromisoformat(w[k]) for k in ("start", "end_exclusive"))
                        if not (start.tzinfo and datetime.fromisoformat(obs["startAt"]) <= start
                                < end <= datetime.fromisoformat(obs["endExclusive"])):
                            continue
                    except (KeyError, TypeError, ValueError):
                        continue
                    result_seen |= stage == "可能结果"
                    until = end - timedelta(microseconds=1)
                    period = f"{start:%Y年%m月%d日 %H:%M} 至 {until:%Y年%m月%d日 %H:%M}（{start:%z}）"
                    checks = "，仍需核实" + "、".join(w["recheck"]) if w.get("recheck") else ""
                    windows.append(f"- {group['position']}爻（{group['role']}，{group['layer']}）"
                                   f" · {stage} · {period}，{w['rule']}{checks}。")
        lines.append(f"**{label}**")
        if not effect.get("timing_authorized"):
            for group in row.get("candidate_comparisons") or []:
                if group.get("scope") == "event" and not group.get("selected_positions"):
                    positions = "、".join(f"{line['position']}爻" for line in group["lines"])
                    lines.append(_COPY["sections"].format(positions))
            for hidden in row.get("hidden_effects") or []:
                if hidden.get("scope") == "event":
                    lines.append(_COPY["sections_2"].format(hidden['position']))
        lines.extend(dict.fromkeys(windows))
        if not result_seen:
            reasons = "，".join(effect.get("reasons") or ["缺少可核实的事项结果窗口"])
            reasons = reasons.replace("正式应期分析未获授权", "原盘尚不具备推断应期的条件")
            lines.append(f"{reasons}，暂时无法确定结果日期。")
    return lines


def checked_reply(text, envelope, question, *, followup=False, prior_role_effects=None,
                        prior_day_clashes=None):
    rows = (envelope or {}).get("results") or []
    text = checked_role_effects(text, _role_groups(envelope) if envelope else prior_role_effects)
    text = checked_day_clashes(text, _day_clashes(envelope) if envelope else prior_day_clashes)
    text = _checked_timing(text, rows, question, followup)
    try:
        return checked_basis(text, rows, question)
    except (TypeError, ValueError, AttributeError, KeyError, IndexError):
        logger.warning("Liuyao reply basis unavailable for this chart")
        return text


def _checked_timing(text, rows, question, followup):
    official = any(((row.get("context") or {}).get("timing") or {}).get("schedule_type")
                   == "official_release" for row in rows)
    requested = official or asks_timing(question) or any(
        row.get("timing_effects") or "timing_candidates" in (row.get("arguments", {}).get("analyses") or [])
        for row in rows)
    if not requested and not any(
            _release_advice(s) or (followup and (_UNVERIFIED_HINT.search(s) or _claims_window(s) or _VERDICT.search(s)))
            or ((_time_reference(s) or _deadline_verdict(s)) and (followup or _OUTCOME.search(s)))
            for s in re.split(r"[。！？；\n]", text)):
        return text
    decisions = [row["timing_effects"] for row in _current_timing_rows(rows)]
    unbound = official or not decisions or any(d.get("result_date_allowed") is not True for d in decisions)
    windows = [] if official else _sections(rows)
    body, rejected = _checked_body(text, unbound=unbound, official=official,
                                   has_windows=len(decisions) == 1 and any(" · " in line for line in windows))
    if not requested and not rejected:
        return text
    if official:
        lines = ["公布时间以官方公布为准，不依据卦象推定日期。"]
    else:
        lines = windows or ["本轮没有核实到与所问事项及具体爻位相符的时间窗口，暂时无法确定结果日期。"]
    if not official and not rejected and any(" · " in line for line in lines):
        lines.append(_COPY["checked_timing"])
    if rejected and not official:
        stages = [stage for stage in ("条件解除", "事项推进", "可能结果")
                  if any(f" · {stage} · " in line for line in lines)]
        explanation = _COPY["checked_timing_2"]
        if followup and not decisions:
            explanation = _COPY["checked_timing_3"]
        if _deadline_verdict(text):
            explanation = _COPY["checked_timing_4"]
        if stages == ["可能结果"]:
            # There are no other stages to compare in this case.
            explanation = _COPY["checked_timing_5"]
        lines.insert(0, explanation)
    return "\n\n".join(filter(None, (body, "**应期核对**\n" + "\n".join(lines))))
