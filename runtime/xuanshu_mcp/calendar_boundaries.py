"""Solar year/month boundaries, independent of the day rollover convention.

The HKO tables supply civil minutes, not divination rules. This policy uses
Lichun for the solar year and the twelve jie for the month, with five-tiger
month stems. Day/hour/minute pillars remain the caller's upstream convention.
"""

from __future__ import annotations
from . import calendar_input as host_time

from datetime import datetime, timedelta
from functools import lru_cache

import sxtwl  # type: ignore[import-untyped]

from .solar_term_reference import HKO_SOLAR_TERM_MINUTES, SOLAR_TERM_NAMES

HKO_RULESET = "hko_2024_2028_lichun_jie_month_v1"
CALCULATED_RULESET = "sxtwl_1900_2100_lichun_jie_month_v1"
RULESET = HKO_RULESET
SUPPORTED_YEAR_RANGE = (1900, 2100)
GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
SXTWL_TERM_NAMES = (
    "冬至",
    "小寒",
    "大寒",
    "立春",
    "雨水",
    "驚蟄",
    "春分",
    "清明",
    "穀雨",
    "立夏",
    "小滿",
    "芒種",
    "夏至",
    "小暑",
    "大暑",
    "立秋",
    "處暑",
    "白露",
    "秋分",
    "寒露",
    "霜降",
    "立冬",
    "小雪",
    "大雪",
)


def boundary_policy(dt: datetime) -> str:
    if host_time.snapshot():
        return host_time.PROTOCOL
    if dt.utcoffset() != timedelta(hours=8):
        return "upstream_calendar"
    if dt.year in HKO_SOLAR_TERM_MINUTES:
        return HKO_RULESET
    if SUPPORTED_YEAR_RANGE[0] <= dt.year <= SUPPORTED_YEAR_RANGE[1]:
        return CALCULATED_RULESET
    return "upstream_calendar"


@lru_cache(maxsize=5)
def _terms(year: int) -> tuple[datetime, ...]:
    if year not in HKO_SOLAR_TERM_MINUTES:
        return _calculated_terms(year)
    return tuple(
        datetime.strptime(f"{year}-{value}", "%Y-%m-%d %H:%M")
        for value in HKO_SOLAR_TERM_MINUTES[year]
    )


def _sxtwl_datetime(item: object) -> datetime:
    value = sxtwl.JD2DD(item.jd)  # type: ignore[attr-defined]
    second_value = float(value.s)
    base = datetime(
        int(value.Y),
        int(value.M),
        int(value.D),
        int(value.h),
        int(value.m),
        int(second_value),
        round((second_value % 1) * 1_000_000),
    )
    # The public adapter accepts civil-minute engine inputs. Round calculated
    # instants to that same resolution; HKO years retain their published minute.
    return (base + timedelta(seconds=30)).replace(second=0, microsecond=0)


@lru_cache(maxsize=201)
def _calculated_terms(year: int) -> tuple[datetime, ...]:
    if not SUPPORTED_YEAR_RANGE[0] <= year <= SUPPORTED_YEAR_RANGE[1]:
        raise ValueError(f"year outside supported range: {year}")
    by_name: dict[str, datetime] = {}
    for item in (*sxtwl.getJieQiByYear(year - 1), *sxtwl.getJieQiByYear(year)):
        stamp = _sxtwl_datetime(item)
        if stamp.year == year:
            by_name[SXTWL_TERM_NAMES[int(item.jqIndex)]] = stamp
    missing = [name for name in SOLAR_TERM_NAMES if name not in by_name]
    if missing:
        raise ValueError(f"missing solar terms for {year}: {', '.join(missing)}")
    return tuple(by_name[name] for name in SOLAR_TERM_NAMES)


def solar_term(dt: datetime) -> str | None:
    if boundary_policy(dt) == "upstream_calendar":
        return None
    local = dt.replace(tzinfo=None)
    index = max((i for i, stamp in enumerate(_terms(dt.year)) if stamp <= local), default=-1)
    # January before Xiaohan still belongs to the previous winter solstice.
    return SOLAR_TERM_NAMES[index]


def correct_solar_pillars(dt: datetime, pillars: list[str]) -> list[str]:
    """Return a copy with only solar year and month adjusted within table scope."""

    result = list(pillars)
    if boundary_policy(dt) == "upstream_calendar":
        return result
    local = dt.replace(tzinfo=None)
    terms = _terms(dt.year)
    solar_year = dt.year if local >= terms[2] else dt.year - 1
    year_index = (solar_year - 4) % 60
    jie_index = max((i for i in range(0, 24, 2) if terms[i] <= local), default=-2)
    month_branch = (jie_index // 2 + 1) % 12
    month_offset = (month_branch - 2) % 12
    month_stem = (2 * (year_index % 5) + 2 + month_offset) % 10
    result[0] = GAN[year_index % 10] + ZHI[year_index % 12]
    result[1] = GAN[month_stem] + ZHI[month_branch]
    return result
