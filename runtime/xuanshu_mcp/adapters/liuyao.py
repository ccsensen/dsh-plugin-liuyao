"""I Ching / Liuyao adapter."""

from __future__ import annotations
from .. import calendar_input as host_time

import random
import secrets
from datetime import datetime as DateTime, timedelta
import sxtwl
from typing import Any, Literal

from ..calendar_boundaries import boundary_policy, correct_solar_pillars
from ..engine_loader import import_engine, package_version
from ..errors import CalculationError, EngineUnavailableError, InvalidInputError
from ..liuyao_advanced_relations import build_advanced_relations
from ..liuyao_analysis import add_fact_layer
from ..liuyao_basic_relations import build_basic_relations
from ..liuyao_change import build_change_correspondence
from ..liuyao_chart_contract import core_scope_contract
from ..liuyao_judgment import add_duanyu_layer
from ..liuyao_layout import LAYOUT_RULESET, normalize_layout
from ..liuyao_plate import build_static_plate
from ..models import ResultEnvelope
from ..timeutils import DEFAULT_TIMEZONE, parse_datetime
from .common import captured_call, envelope, question_warning, selected_summary

LiuyaoMode = Literal["random", "datetime", "manual"]
LiuyaoResponseScope = Literal["full_compat_v1", "core_only_v1"]

CORE_GUA_FIELDS = (
    "卦",
    "天干",
    "地支",
    "五行",
    "世應爻",
    "六親用神",
    "納甲",
    "卦宫",
    "下卦",
    "上卦",
    "宫序",
    "六亲基准宫",
    "六神",
    "伏神列表",
    "伏神说明",
)
CORE_SCOPE_CONTRACT = core_scope_contract()


def _engine() -> Any:
    module, _ = import_engine("ichingshifa.ichingshifa", "liuyao")
    return module.Iching()


def _validate_lines(lines: list[int] | None) -> str:
    if lines is None or len(lines) != 6 or any(value not in {6, 7, 8, 9} for value in lines):
        raise InvalidInputError("manual 模式需要从初爻到上爻的 6 个值，每个值只能是 6/7/8/9")
    return "".join(str(value) for value in lines)


def _manual_chart(engine: Any, args: tuple[int, ...], lines: list[int] | None) -> object:
    gua = _validate_lines(lines)
    if hasattr(engine, "qigua_manual"):
        return engine.qigua_manual(*args, gua)

    # ichingshifa 3.1.9 has all primitives needed for manual casting but does
    # not expose the convenience method included in the newer source tree.
    ganzhi = engine.gangzhi(*args)
    changed = gua.replace("6", "7").replace("9", "8")
    return {
        "日期": f"{ganzhi[0]}年{ganzhi[1]}月{ganzhi[2]}日{ganzhi[3]}時",
        "大衍筮法": engine.mget_bookgua_details(gua),
        **engine.decode_two_gua(gua, changed, ganzhi[2]),
    }


def _random_chart(engine: Any, seed: int) -> object:
    state = random.getstate()
    try:
        random.seed(seed)
        return engine.bookgua_details()
    finally:
        random.setstate(state)


def _complete_random_chart(engine: Any, args: tuple[int, ...], seed: int) -> object:
    """Attach the reproducible stalk result to the same full chart schema as manual mode."""

    details = _random_chart(engine, seed)
    if not isinstance(details, (list, tuple)) or not details:
        raise CalculationError("大衍筮法没有返回有效卦爻")
    gua = str(details[0])
    if len(gua) != 6 or any(value not in "6789" for value in gua):
        raise CalculationError("大衍筮法返回了无效卦爻", detail=gua)
    ganzhi = engine.gangzhi(*args)
    changed = gua.replace("6", "7").replace("9", "8")
    return {
        "日期": f"{ganzhi[0]}年{ganzhi[1]}月{ganzhi[2]}日{ganzhi[3]}時",
        "大衍筮法": details,
        **engine.decode_two_gua(gua, changed, ganzhi[2]),
    }


def _calculate(
    mode: LiuyaoMode,
    args: tuple[int, ...],
    lines: list[int] | None,
    seed: int,
    dt: DateTime,
) -> object:
    engine = _engine()
    original_gangzhi = engine.gangzhi

    def corrected_gangzhi(year: int, month: int, day: int, hour: int, minute: int) -> list[str]:
        if host_time.snapshot():
            return host_time.pillars()
        instant = DateTime(year, month, day, hour, minute, tzinfo=dt.tzinfo)
        pillars = correct_solar_pillars(instant, original_gangzhi(year, month, day, hour, minute))
        if boundary_policy(instant) != "upstream_calendar":
            # The upstream ephem Date tuple can round an exact civil hour down
            # (2100-01-05 17:00 -> 16:59:59.999999). Use the pinned calendar
            # directly, preserving the declared 23:00 zi-chu day rollover.
            civil_day = instant + timedelta(days=1) if hour == 23 else instant
            lunar_day = sxtwl.fromSolar(civil_day.year, civil_day.month, civil_day.day)
            day_gz = lunar_day.getDayGZ()
            hour_gz = lunar_day.getHourGZ(0 if hour == 23 else hour)
            gan, zhi = "甲乙丙丁戊己庚辛壬癸", "子丑寅卯辰巳午未申酉戌亥"
            pillars[2] = gan[day_gz.tg] + zhi[day_gz.dz]
            pillars[3] = gan[hour_gz.tg] + zhi[hour_gz.dz]
        return pillars

    # This is a fresh per-call instance: all three modes (including the
    # year-dependent time-casting algorithm) consume the corrected pillars.
    engine.gangzhi = corrected_gangzhi
    if mode == "manual":
        return _manual_chart(engine, args, lines)
    if mode == "datetime":
        return engine.qigua_time(*args)
    return _complete_random_chart(engine, args, seed)


def _core_chart(chart: object, instant: DateTime) -> dict[str, object]:
    """Project only the independently audited manual layout fields."""

    if not isinstance(chart, dict):
        raise CalculationError("六爻核心投影需要字典盘面")
    details = chart.get("大衍筮法")
    primary = chart.get("本卦")
    changed = chart.get("之卦")
    if (
        not isinstance(details, (list, tuple))
        or not details
        or not isinstance(primary, dict)
        or not isinstance(changed, dict)
    ):
        raise CalculationError("六爻核心投影缺少爻值或本卦/之卦")
    raw_lines = str(details[0])
    if len(raw_lines) != 6 or any(value not in "6789" for value in raw_lines):
        raise CalculationError("六爻核心投影收到无效爻值", detail=raw_lines)

    def gua_projection(gua: dict[str, Any]) -> dict[str, Any]:
        missing = [field for field in CORE_GUA_FIELDS if field not in gua]
        if missing:
            raise CalculationError("六爻核心投影缺少装卦字段", detail=", ".join(missing))
        return {field: gua[field] for field in CORE_GUA_FIELDS}

    primary_projection = gua_projection(primary)
    changed_projection = gua_projection(changed)
    raw_line_values = [int(value) for value in raw_lines]
    mutual = chart.get("互卦")
    if not isinstance(mutual, dict):
        raise CalculationError("六爻核心投影缺少互卦观察视图")
    date_text = chart.get("日期")
    if not isinstance(date_text, str):
        raise CalculationError("六爻核心投影缺少干支日期")
    basic_relations = build_basic_relations(
        primary_projection,
        changed_projection,
        raw_line_values,
        date_text,
        instant,
    )
    return {
        "日期": chart.get("日期"),
        "爻值": raw_line_values,
        "动爻": [index + 1 for index, value in enumerate(raw_lines) if value in "69"],
        "本卦": primary_projection,
        "之卦": changed_projection,
        "互卦": mutual,
        "静态卦盘": build_static_plate(primary_projection, raw_line_values),
        "动变对应": build_change_correspondence(
            primary_projection, changed_projection, raw_line_values
        ),
        "基础关系事实": basic_relations,
        "高级关系事实": build_advanced_relations(
            primary_projection, changed_projection, raw_line_values, basic_relations
        ),
        "能力契约": CORE_SCOPE_CONTRACT,
    }


def cast_liuyao(
    mode: LiuyaoMode = "random",
    datetime: str | None = None,
    timezone: str = DEFAULT_TIMEZONE,
    lines: list[int] | None = None,
    seed: int | None = None,
    question: str | None = None,
    yongshen: str | None = None,
    response_scope: LiuyaoResponseScope = "full_compat_v1",
) -> ResultEnvelope:
    """Cast a Liuyao chart by random stalks, datetime, or manual lines.

    full_compat_v1 保留现有事实/断语输出。core_only_v1 只接受已审计的
    manual 装卦和基础/高级关系事实，不计算用神、作用资格、作用顺序或候选应期。
    """

    if response_scope not in {"full_compat_v1", "core_only_v1"}:
        raise InvalidInputError(f"未知六爻响应范围：{response_scope}")
    if response_scope == "core_only_v1" and mode != "manual":
        raise InvalidInputError("core_only_v1 当前只支持 manual 模式")
    if response_scope == "core_only_v1" and yongshen is not None:
        raise InvalidInputError("core_only_v1 不接受 yongshen；用神与候选应期仍属实验能力")

    # The audited calendar contract is fixed UTC+8. Asia/Shanghai has a local
    # mean-time offset before 1901, so use the fixed-offset IANA zone for this
    # scope instead of silently excluding the lower boundary year.
    parsing_timezone = (
        "Etc/GMT-8"
        if response_scope == "core_only_v1" and timezone == DEFAULT_TIMEZONE
        else timezone
    )
    dt = host_time.standard() if host_time.snapshot() else parse_datetime(datetime, parsing_timezone)
    calendar_ruleset = boundary_policy(dt)
    if response_scope == "core_only_v1" and calendar_ruleset == "upstream_calendar":
        raise InvalidInputError("core_only_v1 当前只支持 1900—2100 年 UTC+8 时间")
    effective_seed = seed if seed is not None else secrets.randbits(63)
    args = (dt.year, dt.month, dt.day, dt.hour, dt.minute)
    try:
        chart, printed = captured_call(lambda: _calculate(mode, args, lines, effective_seed, dt))
        chart = normalize_layout(chart)
        if response_scope == "core_only_v1":
            chart = _core_chart(chart, dt)
        else:
            chart = add_fact_layer(chart)
            chart = add_duanyu_layer(chart, yongshen)
    except (EngineUnavailableError, InvalidInputError, ImportError, ModuleNotFoundError):
        raise
    except Exception as exc:
        raise CalculationError("六爻起卦失败", detail=str(exc)) from exc

    warnings = question_warning(question)
    if printed:
        warnings.append(f"已拦截旧引擎 stdout 输出 {len(printed)} 行。")
    if response_scope == "core_only_v1":
        warnings.append(
            "core_only_v1 返回已审计的手动装卦、基础关系及高级关系条件图；"
            "作用资格/顺序未决时显式unresolved，不返回吉凶判断。"
        )
        if not isinstance(chart, dict):
            raise CalculationError("六爻核心摘要需要字典盘面")
        primary_summary = chart.get("本卦")
        changed_summary = chart.get("之卦")
        if not isinstance(primary_summary, dict) or not isinstance(changed_summary, dict):
            raise CalculationError("六爻核心摘要缺少本卦/之卦")
        summary = {
            "日期": chart["日期"],
            "爻值": chart["爻值"],
            "动爻": chart["动爻"],
            "本卦": primary_summary["卦"],
            "之卦": changed_summary["卦"],
        }
    else:
        summary = selected_summary(chart, ("日期", "大衍筮法", "本卦", "之卦", "飛神", "用神"))
    options: dict[str, object] = {
        "mode": mode,
        "calendar_ruleset": calendar_ruleset,
        "ruleset": "liuyao_zengshan_buyi_facts_v4",
        "layout_ruleset": LAYOUT_RULESET,
        "response_scope": response_scope,
        "scope_contract": CORE_SCOPE_CONTRACT,
    }
    if yongshen:
        options["yongshen"] = yongshen
        options["duanyu_ruleset"] = "liuyao_zengshan_buyi_duanyu_v1"
    if mode == "manual":
        options["lines"] = lines
    if mode == "random":
        options["seed"] = effective_seed
    return envelope(
        system="liuyao",
        engine_name="ichingshifa",
        engine_version=package_version("ichingshifa"),
        effective_datetime=dt.isoformat(),
        timezone=timezone,
        method=mode,
        question=question,
        options=options,
        summary=summary,
        chart=chart,
        warnings=warnings,
        provenance={"upstream": "https://github.com/kentang2017/ichingshifa", "license": "MIT"},
    )
