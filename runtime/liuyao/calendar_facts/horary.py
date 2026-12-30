"""Supplementary time spans consumed by the Liuyao engine."""
from datetime import datetime, timedelta, time

from .common import instant, wall_us, BRANCHES, CalendarError
from .clocks import inverse
from .project import day_hour_indices
from .terms import NAMES, lookup
from .resolve import clock_fields, context


def runtime_fields(system, resolved, facts):
    result = {}
    place = resolved["place"]
    ctx, _ = context(place)
    if system == "liuyao":
        base = datetime.fromisoformat(facts["day_base"]).date()
        result["day_windows"] = {}
        for ahead in range(1, 14):
            date = base + timedelta(days=ahead)
            start = wall_us(datetime.combine(date - timedelta(days=1), time(23)))
            end = wall_us(datetime.combine(date, time(23)))
            intervals = inverse(start, end, "standard", ctx)
            if intervals:
                result["day_windows"][date.isoformat()] = [
                    clock_fields(intervals[0][0], ctx)["civil"],
                    clock_fields(intervals[-1][1], ctx)["civil"]]
        crossing = facts["absolute"]["jie"]
        result["month_boundaries"] = []
        for _ in range(14):
            index = NAMES.index(crossing["name"]) // 2
            result["month_boundaries"].append([BRANCHES[(index+2) % 12], clock_fields(crossing["utc_us"], ctx)["civil"]])
            try:
                crossing = lookup(crossing["next_utc_us"], "jie")
            except CalendarError as exc:
                if exc.reason != "CALENDAR_OUT_OF_RANGE":
                    raise
                break
    return result


def horary_day_at(value, place, rollover):
    """Return the sexagenary base date of an absolute time at the casting place."""
    ctx, _ = context(place)
    standard = datetime.fromisoformat(clock_fields(instant(value), ctx)["standard"])
    day, _, _ = day_hour_indices(standard, rollover)
    return day.isoformat()
