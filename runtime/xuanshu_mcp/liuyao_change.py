"""Deterministic primary-to-changed line correspondence for Liuyao."""

from __future__ import annotations

from typing import Any

CHANGE_SCHEMA = "liuyao_change_correspondence_v1"
CHANGE_RULESET = "liuyao_moving_flip_primary_palace_relatives_v1"


class ChangeCorrespondenceError(ValueError):
    """Raised when a normalized chart cannot form a complete change projection."""


def _six_values(gua: dict[str, Any], field: str) -> list[Any]:
    values = gua.get(field)
    if not isinstance(values, list) or len(values) != 6:
        raise ChangeCorrespondenceError(f"change correspondence requires six values for {field}")
    return values


def _line_fact(gua: dict[str, Any], index: int) -> dict[str, object]:
    return {
        "纳甲": _six_values(gua, "納甲")[index],
        "天干": _six_values(gua, "天干")[index],
        "地支": _six_values(gua, "地支")[index],
        "五行": _six_values(gua, "五行")[index],
        "六亲": _six_values(gua, "六親用神")[index],
    }


def build_change_correspondence(
    primary: dict[str, Any], changed: dict[str, Any], raw_lines: list[int]
) -> dict[str, object]:
    """Build a bottom-to-top, six-row primary/changed correspondence.

    The changed relative is read from the normalized changed chart, whose
    relative basis is deliberately the primary hexagram's palace.
    """

    if len(raw_lines) != 6 or any(value not in {6, 7, 8, 9} for value in raw_lines):
        raise ChangeCorrespondenceError("change correspondence requires six 6/7/8/9 values")
    for gua in (primary, changed):
        for field in ("納甲", "天干", "地支", "五行", "六親用神"):
            _six_values(gua, field)
        for field in ("卦", "卦宫", "宫序", "六亲基准宫"):
            if not gua.get(field):
                raise ChangeCorrespondenceError(f"change correspondence requires {field}")
    if primary["六亲基准宫"] != primary["卦宫"]:
        raise ChangeCorrespondenceError("primary relative basis must be the primary palace")
    if changed["六亲基准宫"] != primary["卦宫"]:
        raise ChangeCorrespondenceError("changed relatives must keep the primary palace basis")

    primary_bits = [1 if value in {7, 9} else 0 for value in raw_lines]
    moving = [value in {6, 9} for value in raw_lines]
    changed_bits = [
        bit ^ int(is_moving)
        for bit, is_moving in zip(primary_bits, moving, strict=True)
    ]
    mask = sum(1 << index for index, value in enumerate(moving) if value)
    transition = {
        6: "old_yin_to_yang",
        7: "stable_yang",
        8: "stable_yin",
        9: "old_yang_to_yin",
    }
    rows: list[dict[str, object]] = []
    for index, value in enumerate(raw_lines):
        rows.append(
            {
                "爻位": index + 1,
                "爻值": value,
                "发动": moving[index],
                "变化类型": transition[value],
                "本卦阴阳位": primary_bits[index],
                "之卦阴阳位": changed_bits[index],
                "本卦": _line_fact(primary, index),
                "之卦": _line_fact(changed, index),
            }
        )
    return {
        "schema_version": CHANGE_SCHEMA,
        "rule_version": CHANGE_RULESET,
        "爻序": "bottom_to_top",
        "动爻掩码": mask,
        "动爻位置": [index + 1 for index, value in enumerate(moving) if value],
        "本卦": {
            "卦": primary["卦"],
            "卦画编码": "".join(str(value) for value in primary_bits),
            "卦宫": primary["卦宫"],
            "宫序": primary["宫序"],
        },
        "之卦": {
            "卦": changed["卦"],
            "卦画编码": "".join(str(value) for value in changed_bits),
            "卦宫": changed["卦宫"],
            "宫序": changed["宫序"],
            "六亲基准宫": changed["六亲基准宫"],
        },
        "爻": rows,
        "说明": "之卦每爻与本卦同爻位对应；只有6/9发动爻翻转阴阳，之卦六亲始终以本卦宫五行为基准。",
    }
