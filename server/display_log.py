from __future__ import annotations

import logging
import sys
from enum import StrEnum
from typing import Any

from server.catalog import load_catalog
from server.config import settings
from server.data import MarketSnapshot
from server.render import IMPLEMENTED_TAGS, PLACEHOLDER_TAGS, is_implemented_tag

log = logging.getLogger("server.display")

_ORANGE = "\033[38;2;247;147;26m"
_RED = "\033[31m"
_WHITE = "\033[37m"
_GREY = "\033[90m"
_RESET = "\033[0m"


class TagStatus(StrEnum):
    OK = "OK"
    PLACEHOLDER = "PLACEHOLDER"
    SAMPLED = "SAMPLED"
    MISSING_DATA = "MISSING_DATA"
    UNIMPLEMENTED = "UNIMPLEMENTED"
    UNKNOWN = "UNKNOWN"
    ERROR = "ERROR"


def _use_color() -> bool:
    return settings.color_log and sys.stderr.isatty()


def groups_for_tag(tag: str) -> str:
    groups, group_tags, _ = load_catalog()
    group_labels = {short: label for short, label, _desc in groups}
    matches: list[str] = []
    for short_name, tags in group_tags.items():
        if tag in tags:
            label = group_labels.get(short_name, short_name)
            matches.append(f"{short_name}/{label}")
    return matches[0] if matches else "unknown/Unknown"


def format_panels(contents: list[str] | None) -> str:
    if not contents:
        return "[]"
    return "".join(f"[{panel}]" for panel in contents)


def format_compact_display(contents: list[str] | None) -> str:
    if not contents:
        return ""
    parts: list[str] = []
    for panel in contents:
        text = panel.strip()
        if not text:
            continue
        if text.startswith("/"):
            text = text[1:]
        parts.append(text)
    return "".join(parts)


def classify_result(tag: str, value: dict[str, Any], snap: MarketSnapshot | None = None) -> TagStatus:
    from server.catalog import all_known_tags

    if not value.get("is_error"):
        if tag in PLACEHOLDER_TAGS:
            return TagStatus.PLACEHOLDER
        br_text = value.get("br_text")
        if br_text and "placeholder" in str(br_text).lower():
            return TagStatus.PLACEHOLDER
        if snap is not None and is_implemented_tag(tag, snap):
            return TagStatus.OK
        if tag not in IMPLEMENTED_TAGS:
            return TagStatus.SAMPLED
        return TagStatus.OK

    if tag not in all_known_tags():
        return TagStatus.UNKNOWN
    if snap is not None and is_implemented_tag(tag, snap):
        return TagStatus.MISSING_DATA
    if tag in IMPLEMENTED_TAGS:
        return TagStatus.MISSING_DATA
    return TagStatus.UNIMPLEMENTED


def _fmt_field(label: str, value: Any, colored: bool) -> str:
    text = str(value)
    if colored:
        return f"{_WHITE}{label}{_RESET}{_GREY}{text}{_RESET}"
    return f"{label}{text}"


def _sanitize_log_value(text: Any, *, max_len: int = 200) -> str:
    value = str(text).replace("\r", " ").replace("\n", " ")
    if len(value) > max_len:
        return value[: max_len - 3] + "..."
    return value


def format_log_line(
    *,
    client_uuid: str | None,
    tag: str,
    value: dict[str, Any],
    status: TagStatus,
) -> str:
    colored = _use_color()
    contents = value.get("contents") or []
    panels = format_panels(contents)
    group = _sanitize_log_value(groups_for_tag(tag))
    uuid = _sanitize_log_value(client_uuid or "unknown")
    number = value.get("number")
    number_text = "null" if number is None else str(number)
    label = _sanitize_log_value(value.get("label") or tag)
    label_text = f'"{label}"'
    tag_text = _sanitize_log_value(tag)

    if status in (TagStatus.OK, TagStatus.PLACEHOLDER, TagStatus.SAMPLED):
        prefix_body = format_compact_display(contents)
        prefix = f"[{prefix_body}]"
        if colored:
            prefix = f"{_ORANGE}{prefix}{_RESET}"
    else:
        prefix = "ERROR"
        if colored:
            prefix = f"{_RED}{prefix}{_RESET}"

    fields = [
        _fmt_field("uuid=", uuid, colored),
        _fmt_field("tag=", tag_text, colored),
        _fmt_field("group=", group, colored),
        _fmt_field("status=", status.value, colored),
        _fmt_field("panels=", panels, colored),
        _fmt_field("number=", number_text, colored),
        _fmt_field("label=", label_text, colored),
    ]
    return f"{prefix} {' '.join(fields)}"


def log_display_value(
    *,
    client_uuid: str | None,
    tag: str,
    value: dict[str, Any],
    snap: MarketSnapshot | None = None,
) -> None:
    status = classify_result(tag, value, snap=snap)
    log.info("%s", format_log_line(client_uuid=client_uuid, tag=tag, value=value, status=status))


def configure_display_logger() -> None:
    if log.handlers:
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
