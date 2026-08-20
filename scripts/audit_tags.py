"""Audit all catalog tags and report working vs broken renderers."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server.catalog import all_known_tags, load_catalog
from server.data import data_cache
from server.display_log import (
    TagStatus,
    classify_result,
    format_compact_display,
    format_panels,
    groups_for_tag,
)
from server.render import render_tag_value


def _group_entries(tag: str) -> list[dict[str, str]]:
    groups, group_tags, _ = load_catalog()
    group_labels = {short: label for short, label, _desc in groups}
    entries: list[dict[str, str]] = []
    for short_name, tags in group_tags.items():
        if tag in tags:
            entries.append({"short": short_name, "label": group_labels.get(short_name, short_name)})
    return entries


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ROOT / "data" / "tag_audit.json",
    )
    parser.add_argument("--group", help="Only include tags from this group short name")
    parser.add_argument("--status", help="Only include tags with this status")
    args = parser.parse_args()

    import asyncio

    asyncio.run(data_cache.refresh())

    snap = data_cache.snapshot
    tags = sorted(all_known_tags())
    if args.group:
        _, group_tags, _ = load_catalog()
        allowed = set(group_tags.get(args.group, []))
        tags = [tag for tag in tags if tag in allowed]

    rows: list[dict] = []
    summary: Counter[str] = Counter()
    for tag in tags:
        value = render_tag_value(tag, snap)
        status = classify_result(tag, value, snap=snap)
        summary[status.value] += 1
        if args.status and status.value != args.status:
            continue
        contents = value.get("contents") or []
        rows.append(
            {
                "tag": tag,
                "groups": _group_entries(tag),
                "group": groups_for_tag(tag),
                "status": status.value,
                "is_error": bool(value.get("is_error")),
                "panels": contents,
                "display": format_compact_display(contents),
                "panels_fmt": format_panels(contents),
                "number": value.get("number"),
                "label": value.get("label"),
            }
        )

    print("Tag audit summary")
    print("-----------------")
    for status_name in (
        TagStatus.OK.value,
        TagStatus.PLACEHOLDER.value,
        TagStatus.SAMPLED.value,
        TagStatus.MISSING_DATA.value,
        TagStatus.UNIMPLEMENTED.value,
        TagStatus.UNKNOWN.value,
        TagStatus.ERROR.value,
    ):
        count = summary.get(status_name, 0)
        if count:
            print(f"{status_name:16} {count}")

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": dict(summary),
        "tags": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nWrote {args.output} ({len(rows)} tags)")


if __name__ == "__main__":
    main()
