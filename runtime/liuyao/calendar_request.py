from datetime import datetime, timezone
from .calendar_facts import CalendarError, project
from .calendar_facts.horary import horary_day_at, runtime_fields
from .cast_clock import resolve_cast_clock

def snapshot(system, arguments, build):
    resolved, _, source = resolve_cast_clock(
        arguments.get("datetime"), arguments.get("timezone"), arguments.get("offset"),
        arguments.get("fold"), datetime.now(timezone.utc))
    projection = project(resolved, system)
    result = {"resolved": resolved, "projection": projection, "build": build}
    if source != "explicit_timezone":
        result["clock_source"] = source
    result.update(runtime_fields(system, resolved, projection["facts"]))
    return result

def validate_inquiry_day(archived, parameters):
    """The full Liuyao inquiry may supply a different instant from the archived cast."""
    context = parameters
    for key in ("timing_candidates", "use_context"):
        context = context.get(key) if isinstance(context, dict) else None
    if not isinstance(context, dict) or isinstance(context.get("professional"), dict):
        return
    value = context
    for key in ("inquiry", "timing", "question_proposed_at"):
        value = value.get(key) if isinstance(value, dict) else None
    try:
        proposed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return  # The provider validates the full inquiry schema.
    if proposed.utcoffset() is None:
        return
    projection = archived["projection"]
    actual = horary_day_at(proposed, archived["resolved"]["place"], projection["policy"]["day_rollover"])
    expected = projection["facts"]["day_base"]
    if actual != expected:
        raise CalendarError("INQUIRY_DAY_MISMATCH", chart_day=expected, inquiry_day=actual)
