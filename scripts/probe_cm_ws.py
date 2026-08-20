#!/usr/bin/env python3
"""Probe Clark Moody dashboard WebSocket and dump mod/sta snapshot."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server.cm_client import DEFAULT_PAGE_URL, DEFAULT_WS_URL, fetch_cm_snapshot


def _iter_value_cells(modules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cells: list[dict[str, Any]] = []
    for module in modules:
        for row in module.get("rows") or []:
            for cell in row.get("cells") or []:
                if cell.get("type") == "label":
                    continue
                cells.append(cell)
    return cells


async def _probe(
    ws_url: str,
    page_url: str,
    *,
    timeout: float,
) -> dict[str, Any]:
    snapshot = await fetch_cm_snapshot(
        ws_url=ws_url,
        page_url=page_url,
        total_timeout=timeout,
        message_timeout=timeout,
    )
    return {
        "handshake": {"page_url": page_url},
        "mod": snapshot.modules,
        "sta": snapshot.values,
        "slug_defs": snapshot.slug_defs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ws-url", default=DEFAULT_WS_URL)
    parser.add_argument("--page-url", default=DEFAULT_PAGE_URL)
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ROOT / "tests" / "fixtures" / "cm_mod_snapshot.json",
    )
    parser.add_argument("--timeout", type=float, default=20.0)
    args = parser.parse_args()

    result = asyncio.run(_probe(args.ws_url, args.page_url, timeout=args.timeout))
    modules = result["mod"]
    sta = result["sta"]
    cells = _iter_value_cells(modules)
    matched = sum(1 for slug in sta if slug in result["slug_defs"])
    print(f"modules={len(modules)} sta_keys={len(sta)} defs={len(result['slug_defs'])} matched={matched}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
