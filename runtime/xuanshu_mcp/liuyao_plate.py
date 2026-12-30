"""Human-readable, static-line projection for a normalized Liuyao chart."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, NamedTuple

LINE_NAMES = ("初爻", "二爻", "三爻", "四爻", "五爻", "上爻")


class PlateProjectionError(ValueError):
    """Raised when stable layout facts cannot form a readable plate."""


def build_static_plate(primary: dict[str, Any], raw_lines: list[int]) -> dict[str, object]:
    fields = ("納甲", "天干", "地支", "五行", "六親用神", "世應爻", "六神")
    if len(raw_lines) != 6 or any(value not in {6, 7, 8, 9} for value in raw_lines):
        raise PlateProjectionError("readable plate requires six 6/7/8/9 line values")
    for field in fields:
        values = primary.get(field)
        if not isinstance(values, list) or len(values) != 6:
            raise PlateProjectionError(f"readable plate requires six values for {field}")

    hidden_by_position: dict[int, list[dict[str, Any]]] = {position: [] for position in range(1, 7)}
    hidden = primary.get("伏神列表")
    if not isinstance(hidden, list):
        raise PlateProjectionError("readable plate requires a hidden-spirit candidate list")
    for item in hidden:
        if not isinstance(item, dict) or item.get("爻位") not in hidden_by_position:
            raise PlateProjectionError("hidden-spirit candidate has an invalid line position")
        hidden_by_position[int(item["爻位"])].append(item)

    rows: list[dict[str, object]] = []
    for index, value in enumerate(raw_lines):
        marker = primary["世應爻"][index]
        rows.append(
            {
                "爻位": index + 1,
                "爻名": LINE_NAMES[index],
                "阴阳": "陽" if value in {7, 9} else "陰",
                "爻画": "━━━━━━" if value in {7, 9} else "━━　━━",
                "爻值": value,
                "发动": value in {6, 9},
                "六神": primary["六神"][index],
                "纳甲": primary["納甲"][index],
                "天干": primary["天干"][index],
                "地支": primary["地支"][index],
                "五行": primary["五行"][index],
                "六亲": primary["六親用神"][index],
                "世应角色": marker if marker in {"世", "應"} else "普通",
                "伏神候选": hidden_by_position[index + 1],
            }
        )
    return {
        "schema_version": "liuyao_static_plate_v1",
        "存储顺序": "初爻到上爻",
        "推荐显示顺序": "上爻到初爻",
        "显示索引": [6, 5, 4, 3, 2, 1],
        "说明": "爻数组保持初至上；界面可按显示索引倒序渲染，但不得改变爻位或重算事实。",
        "爻": rows,
    }


class FrozenPlateError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class FrozenLine(NamedTuple):
    position: int
    primary: Mapping[str, Any]
    change: Mapping[str, Any]
    environment: Mapping[str, Any]


def read_frozen_lines(chart: Mapping[str, Any]) -> list[FrozenLine]:
    """Join the three authoritative line records by position without recalculating."""
    static = chart.get("静态卦盘")
    change = chart.get("动变对应")
    basic = chart.get("基础关系事实")
    if (
        not isinstance(static, Mapping)
        or not isinstance(change, Mapping)
        or not isinstance(basic, Mapping)
    ):
        raise FrozenPlateError("CHART_CONTRACT_MISMATCH", "冻结卦缺少静态、动变或日月事实")
    static_lines = static.get("爻")
    change_lines = change.get("爻")
    basic_lines = basic.get("爻")
    if (
        not isinstance(static_lines, list)
        or not isinstance(change_lines, list)
        or not isinstance(basic_lines, list)
        or len(static_lines) != 6
        or len(change_lines) != 6
        or len(basic_lines) != 6
    ):
        raise FrozenPlateError("CHART_CONTRACT_MISMATCH", "冻结卦必须完整包含六爻")
    rows: list[FrozenLine] = []
    for position in range(1, 7):
        base = static_lines[position - 1]
        changed = change_lines[position - 1]
        environment = basic_lines[position - 1]
        if not all(isinstance(item, Mapping) for item in (base, changed, environment)):
            raise FrozenPlateError("CHART_CONTRACT_MISMATCH", "冻结卦爻记录类型无效")
        if {base.get("爻位"), changed.get("爻位"), environment.get("爻位")} != {position}:
            raise FrozenPlateError("LINE_ORDER_MISMATCH", "冻结卦爻位与初至上顺序不一致")
        rows.append(FrozenLine(position, base, changed, environment))
    return rows
