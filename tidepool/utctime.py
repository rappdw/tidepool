"""Strict ISO-8601 parsing and UTC formatting. Pure: no clock, no I/O."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Optional

_TIME = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})"
    r"(\.[0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})"
)


def parse_utc(text: str) -> Optional[datetime]:
    """Aware UTC datetime for a strict ISO-8601 time, or None if not one."""
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    m = _TIME.fullmatch(text)
    if m is None:
        return None
    y, mo, d, h, mi, s = (int(g) for g in m.group(1, 2, 3, 4, 5, 6))
    zone = m.group(8)
    try:
        if zone == "Z":
            tz = timezone.utc
        else:
            oh, om = int(zone[1:3]), int(zone[4:6])
            if oh > 23 or om > 59:
                return None
            delta = timedelta(hours=oh, minutes=om)
            tz = timezone(-delta if zone[0] == "-" else delta)
        return datetime(y, mo, d, h, mi, s, tzinfo=tz).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def format_utc(moment: datetime) -> str:
    """``YYYY-MM-DDTHH:MM:SSZ`` for an aware datetime; microseconds dropped."""
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("moment must be timezone-aware")
    u = moment.astimezone(timezone.utc)
    return "%04d-%02d-%02dT%02d:%02d:%02dZ" % (
        u.year, u.month, u.day, u.hour, u.minute, u.second,
    )


def normalize_utc(text: Optional[str]) -> Optional[str]:
    if text is None:
        return None
    moment = parse_utc(text)
    return None if moment is None else format_utc(moment)
