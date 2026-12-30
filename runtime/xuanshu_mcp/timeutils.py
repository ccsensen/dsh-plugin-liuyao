"""Timezone-aware parsing shared by every adapter."""

from __future__ import annotations

from datetime import datetime
from datetime import timezone as datetime_timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .errors import InvalidInputError

DEFAULT_TIMEZONE = "Asia/Shanghai"


def parse_datetime(value: str | None, timezone: str = DEFAULT_TIMEZONE) -> datetime:
    """Parse an ISO timestamp and return it in the requested IANA timezone."""

    try:
        zone = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise InvalidInputError(f"未知 IANA 时区：{timezone}") from exc

    if value is None or not value.strip():
        return datetime.now(zone).replace(second=0, microsecond=0)

    normalized = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise InvalidInputError("datetime 必须是 ISO 8601 格式") from exc

    if parsed.tzinfo is None:
        # Attaching ZoneInfo alone accepts gaps and silently chooses fold=0.
        # Round-trip both folds through UTC to detect missing/repeated civil time.
        candidates = []
        for fold in (0, 1):
            candidate = parsed.replace(tzinfo=zone, fold=fold)
            restored = candidate.astimezone(datetime_timezone.utc).astimezone(zone)
            if restored.replace(tzinfo=None) == parsed:
                candidates.append(candidate)
        if not candidates:
            raise InvalidInputError("该时区不存在此当地时间，请提供有效时间或带偏移量的 ISO 时间")
        if len({candidate.utcoffset() for candidate in candidates}) > 1:
            raise InvalidInputError("该当地时间存在歧义，请提供带 UTC 偏移量的 ISO 时间")
        return candidates[0]
    return parsed.astimezone(zone)
