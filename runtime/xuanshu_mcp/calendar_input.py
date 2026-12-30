"""Read the host's immutable calendar snapshot in the scoped MCP subprocess."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
import hashlib
import json

PROTOCOL = "calendar_facts.v2"
TABLE = "a368818fcaed4777f1ee311832b01616cd52bde04303595cc712f2bd4c18a41b"


_selected = ContextVar("selected_calendar", default=None)


def snapshot():
    return _selected.get()


@contextmanager
def at(value):
    token = _selected.set(validate(value))
    try:
        yield
    finally:
        _selected.reset(token)


def validate(value):
    for key in ("resolved", "projection"):
        obj = value[key]
        data = {k: v for k, v in obj.items() if k != "id"}
        encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        if hashlib.sha256(encoded).hexdigest() != obj["id"]:
            raise ValueError("invalid calendar snapshot identity")
    if value["projection"]["resolved_id"] != value["resolved"]["id"]:
        raise ValueError("calendar projection and civil input differ")
    versions = value["resolved"]["versions"]
    if versions["schema"] != PROTOCOL or versions["calendar"]["index_sha256"] != TABLE:
        raise ValueError("calendar protocol mismatch")
    return value


def facts():
    return snapshot()["projection"]["facts"]


def standard():
    value = facts()
    zone = timezone(timedelta(seconds=value["standard_offset_s"]))
    return datetime.fromisoformat(value["selected_wall"]).replace(tzinfo=zone)


def pillars():
    return [facts()[key + "_pillar"] for key in ("year", "month", "day", "hour")]


def traditional_term(name):
    return name.translate(str.maketrans("惊蛰谷满种处", "驚蟄穀滿種處"))


def bind(portable):
    value = snapshot()
    if value:
        portable["engine"]["build"] = value["build"]
        portable["actual_input"]["calendar_snapshot"] = value
        portable["actual_input"]["effective_datetime"] = value["resolved"]["civil"]
