from __future__ import annotations

from typing import Any


MAX_UUID_LEN = 128
MAX_TAG_LEN = 256
MAX_TIMEZONE_LEN = 64
MAX_GROUP_LEN = 64
MAX_SEARCH_LEN = 128
MIN_SEARCH_LEN = 3  # matches README


def bounded_str(value: Any, *, max_len: int) -> str | None:
    if not isinstance(value, str):
        return None
    if len(value) > max_len:
        return None
    return value


def is_valid_timezone(name: str) -> bool:
    try:
        from zoneinfo import ZoneInfo

        ZoneInfo(name)
        return True
    except Exception:
        return False
