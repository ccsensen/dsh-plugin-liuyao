"""Correct source-backed layout fields before facts/judgment consume upstream data.

See docs/liuyao-najia-audit.md. Tables here are runtime data, not test oracles.
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

PALACES = {
    "乾": "乾 姤 遯 否 觀 剝 晉 大有",
    "兌": "兌 困 萃 咸 蹇 謙 小過 歸妹",
    "離": "離 旅 鼎 未濟 蒙 渙 訟 同人",
    "震": "震 豫 解 恆 升 井 大過 隨",
    "巽": "巽 小畜 家人 益 無妄 噬嗑 頤 蠱",
    "坎": "坎 節 屯 既濟 革 豐 明夷 師",
    "艮": "艮 賁 大畜 損 睽 履 中孚 漸",
    "坤": "坤 復 臨 泰 大壯 夬 需 比",
}
PURE_NAJIA = {
    "乾": "甲子 甲寅 甲辰 壬午 壬申 壬戌",
    "兌": "丁巳 丁卯 丁丑 丁亥 丁酉 丁未",
    "離": "己卯 己丑 己亥 己酉 己未 己巳",
    "震": "庚子 庚寅 庚辰 庚午 庚申 庚戌",
    "巽": "辛丑 辛亥 辛酉 辛未 辛巳 辛卯",
    "坎": "戊寅 戊辰 戊午 戊申 戊戌 戊子",
    "艮": "丙辰 丙午 丙申 丙戌 丙子 丙寅",
    "坤": "乙未 乙巳 乙卯 癸丑 癸亥 癸酉",
}
PALACE_ELEMENT = dict(zip("乾兌離震巽坎艮坤", "金金火木木水土土", strict=True))
BRANCH_ELEMENT = dict(zip("子丑寅卯辰巳午未申酉戌亥", "水土木木土火火土金金土水", strict=True))
CYCLE = "木火土金水"
SHI = (6, 1, 2, 3, 4, 5, 4, 3)
STAGES = ("本宮卦", "一世卦", "二世卦", "三世卦", "四世卦", "五世卦", "遊魂卦", "歸魂卦")
TRIGRAM_BITS = dict(
    zip(
        "乾兌離震巽坎艮坤",
        ("111", "110", "101", "100", "011", "010", "001", "000"),
        strict=True,
    )
)
TRIGRAM_BY_BITS = {bits: name for name, bits in TRIGRAM_BITS.items()}
PALACE_FLIPS = ((), (1,), (1, 2), (1, 2, 3), (1, 2, 3, 4), (1, 2, 3, 4, 5), (1, 2, 3, 5), (5,))
SIX_SPIRIT_CYCLE = ("青龍", "朱雀", "勾陳", "螣蛇", "白虎", "玄武")
SIX_SPIRIT_START = {
    "甲": 0,
    "乙": 0,
    "丙": 1,
    "丁": 1,
    "戊": 2,
    "己": 3,
    "庚": 4,
    "辛": 4,
    "壬": 5,
    "癸": 5,
}
LAYOUT_RULESET = "liuyao_najia_primary_palace_v2"


def _palace(name: str) -> tuple[str, int]:
    name = {"遁": "遯", "恒": "恆"}.get(name, name)
    for palace, names in PALACES.items():
        if name in names.split():
            return palace, names.split().index(name)
    raise ValueError(f"无法识别六爻卦名：{name}")


def _relative(element: str, palace: str) -> str:
    # Same / I generate / I control / controls me / generates me.
    offset = (CYCLE.index(element) - CYCLE.index(PALACE_ELEMENT[palace])) % 5
    return "兄子妻官父"[offset]


def hexagram_bits(name: str) -> str:
    palace, stage = _palace(name)
    bits = TRIGRAM_BITS[palace] * 2
    return "".join(
        str(1 - int(value)) if index + 1 in PALACE_FLIPS[stage] else value
        for index, value in enumerate(bits)
    )


def six_spirits_for_day_stem(stem: str) -> list[str]:
    try:
        start = SIX_SPIRIT_START[stem]
    except KeyError as exc:
        raise ValueError(f"无法识别六神日干：{stem}") from exc
    return [SIX_SPIRIT_CYCLE[(start + index) % 6] for index in range(6)]


def _day_stem(date_label: object) -> str:
    match = re.search(r"月([甲乙丙丁戊己庚辛壬癸])[子丑寅卯辰巳午未申酉戌亥]日", str(date_label))
    if not match:
        raise ValueError(f"无法从日期读取日干：{date_label}")
    return match.group(1)


def _mutual_observation(primary_name: str) -> dict[str, object]:
    bits = hexagram_bits(primary_name)
    mutual_bits = bits[1:4] + bits[2:5]
    lower = TRIGRAM_BY_BITS[mutual_bits[:3]]
    upper = TRIGRAM_BY_BITS[mutual_bits[3:]]
    names_by_bits = {
        hexagram_bits(name): name for names in PALACES.values() for name in names.split()
    }
    return {
        "卦": names_by_bits[mutual_bits],
        "下卦": lower,
        "上卦": upper,
        "卦画": mutual_bits,
        "视图状态": "observation_only_v1",
        "参与六爻主法判断": False,
        "说明": "互卦仅作观察视图；未认证规则不得将其用于六爻主法，不套用梅花体用。",
    }


def normalize_layout(chart: object) -> object:
    if not isinstance(chart, dict):
        return chart
    primary, changed = chart.get("本卦"), chart.get("之卦")
    if not isinstance(primary, dict) or not isinstance(changed, dict):
        return chart
    old: dict[str, Any] = {
        key: {field: deepcopy(value.get(field)) for field in ("世應爻", "六親用神", "身爻", "伏神")}
        for key, value in (("本卦", primary), ("之卦", changed))
    }
    old["飛神"] = deepcopy(chart.get("飛神"))
    palace, _ = _palace(str(primary["卦"]))
    spirits = six_spirits_for_day_stem(_day_stem(chart.get("日期")))
    for gua in (primary, changed):
        own_palace, stage = _palace(str(gua["卦"]))
        shi = SHI[stage] - 1
        labels = list("初二三四五六")
        labels[shi], labels[(shi + 3) % 6] = "世", "應"
        gua["世應爻"] = labels
        gua["卦宫"] = own_palace
        bits = hexagram_bits(str(gua["卦"]))
        gua["下卦"] = TRIGRAM_BY_BITS[bits[:3]]
        gua["上卦"] = TRIGRAM_BY_BITS[bits[3:]]
        gua["宫序"] = STAGES[stage]
        gua["六亲基准宫"] = palace
        gua["六親用神"] = [_relative(x, palace) for x in gua["五行"]]
        gua["六神"] = list(spirits)
        # Keep upstream body position, but make its relative label consistent.
        body = str(gua.get("身爻") or "")
        for i, najia in enumerate(gua["納甲"]):
            if body[1:] == najia + gua["五行"][i]:
                gua["身爻"] = gua["六親用神"][i] + body[1:]
                break

    hidden: list[dict[str, Any]] = []
    for i, najia in enumerate(PURE_NAJIA[palace].split()):
        element = BRANCH_ELEMENT[najia[1]]
        relative = _relative(element, palace)
        if relative not in primary["六親用神"]:
            hidden.append(
                {
                    "爻位": i + 1,
                    "纳甲": najia,
                    "地支": najia[1],
                    "五行": element,
                    "六亲": relative,
                    "飞神": {
                        "纳甲": primary["納甲"][i],
                        "地支": primary["地支"][i],
                        "五行": primary["五行"][i],
                        "六亲": primary["六親用神"][i],
                    },
                }
            )
    primary["伏神列表"] = hidden
    primary["伏神说明"] = (
        "列出本卦缺失六亲在本宫首卦的全部候选；本字段本身不裁决日月代用、两现取舍或伏神有效性，"
        "这些由判断层另行处理。旧伏神/飛神字段仅投影首候选，完整结果读取伏神列表。"
    )
    primary["伏神"] = ""
    chart["飛神"] = ""
    if hidden:
        first = hidden[0]
        flying = first["飞神"]
        fly_label = flying["六亲"] + flying["纳甲"] + flying["五行"]
        primary["伏神"] = {
            "伏神所在爻": flying["六亲"],
            "伏神六親": first["六亲"],
            "伏神排爻數字": first["爻位"] - 1,
            "本卦伏神所在爻": fly_label,
            "伏神爻": first["六亲"] + first["纳甲"] + first["五行"],
        }
        chart["飛神"] = fly_label
    # Hidden candidates belong to the primary reading, not a second independent cast.
    changed["伏神"] = ""
    changed["伏神列表"] = []
    changed["伏神说明"] = "之卦仅展示动变；伏神候选读取本卦，不另以之卦宫取伏神。"
    chart["互卦"] = _mutual_observation(str(primary["卦"]))
    chart["基础校正"] = {
        "规则集": LAYOUT_RULESET,
        "上游基础字段": old,
        "说明": "世应按各自八宫序；本卦与之卦六亲均以本卦宫五行为准。身爻位置未独立认证。",
    }
    return chart
