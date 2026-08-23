from __future__ import annotations

from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


KST_FIXED_OFFSET = timezone(timedelta(hours=9), name="KST")


def timezone_or_kst(timezone_name: str = "Asia/Seoul") -> tzinfo:
    candidates = [timezone_name, "Asia/Seoul"]
    for candidate in candidates:
        if not candidate:
            continue
        try:
            return ZoneInfo(candidate)
        except (ZoneInfoNotFoundError, ValueError):
            continue
    return KST_FIXED_OFFSET


def now_kst(timezone_name: str = "Asia/Seoul") -> datetime:
    return datetime.now(timezone_or_kst(timezone_name))
