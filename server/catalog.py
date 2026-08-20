from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Group catalog: [short_name, label, description]
DEFAULT_GROUPS: list[list[str]] = [
    ["common", "Common", "Most commonly used"],
    ["cm", "Coinkite Metrics", "Blockchain and market data"],
    ["datetime", "Date/Time", "Time and date related"],
    ["memes", "Memes", "Fun displays"],
    ["coinbase", "Coinbase", "Coinbase exchange data"],
    ["bitstamp", "Bitstamp", "Bitstamp exchange data"],
    ["binance", "Binance", "Binance exchange data"],
    ["treas", "Treasuries", "Public company BTC holdings"],
    ["halvening", "Halvening", "Bitcoin halving countdown"],
]

COMMON_TAGS: list[str] = [
    "cm.markets.price",
    "cm.markets.sats_per_dollar",
    "memes.moscow_time",
    "cm.blockchain.block_height",
    "coinbase.BTC-USD.spot",
    "datetime.world.a",
    "halvening.expected",
]

# Tags per group short name. Expand via scripts/crawl_catalog.py.
DEFAULT_GROUP_TAGS: dict[str, list[str]] = {
    "common": [
        "cm.markets.price",
        "cm.markets.sats_per_dollar",
        "cm.blockchain.block_height",
        "memes.moscow_time",
        "coinbase.BTC-USD.spot",
    ],
    "cm": [
        "cm.markets.price",
        "cm.markets.price_mil",
        "cm.markets.sats_per_dollar",
        "cm.markets.market_capitalization",
        "cm.blockchain.block_height",
        "cm.mempool.vsize",
        "cm.nextblock.median_fee",
    ],
    "datetime": [
        "datetime.world.a",
        "datetime.world.b",
    ],
    "memes": [
        "memes.moscow_time",
    ],
    "coinbase": [
        "coinbase.BTC-USD.spot",
    ],
    "bitstamp": [
        "bitstamp.BTC-USD.vwap",
        "bitstamp.BTC-USD.last",
    ],
    "binance": [
        "binance.BTCUSDT.bid",
        "binance.BTCUSDT.ask",
    ],
    "treas": [
        "treas.pub.Strategy.hodl",
    ],
    "halvening": [
        "halvening.expected",
    ],
}

_SNAPSHOT_PATH = Path(__file__).resolve().parent.parent / "data" / "catalog_snapshot.json"


def _resolve_common_tags(group_tags: dict[str, list[str]], common_tags: Any) -> list[str]:
    if isinstance(common_tags, list) and common_tags:
        return list(common_tags)
    common_group = group_tags.get("common") or []
    if common_group:
        return list(common_group)
    return list(COMMON_TAGS)


def load_catalog() -> tuple[list[list[str]], dict[str, list[str]], list[str]]:
    if not _SNAPSHOT_PATH.exists():
        return DEFAULT_GROUPS, DEFAULT_GROUP_TAGS, COMMON_TAGS
    data = json.loads(_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    groups = data.get("all_groups", DEFAULT_GROUPS)
    group_tags = data.get("group_tags", DEFAULT_GROUP_TAGS)
    common_tags = _resolve_common_tags(group_tags, data.get("common_tags"))
    return groups, group_tags, common_tags


def all_known_tags() -> set[str]:
    _, group_tags, common_tags = load_catalog()
    tags = set(common_tags)
    for items in group_tags.values():
        tags.update(items)
    return tags


def search_tags(query: Any) -> list[str]:
    text = str(query or "").strip()
    if not text:
        return []

    from server.static_samples import sample_label_for_tag

    tokens = text.split()
    include = [token.lower() for token in tokens if not token.startswith("-")]
    exclude = [token[1:].lower() for token in tokens if token.startswith("-") and len(token) > 1]

    matches: list[str] = []
    for tag in sorted(all_known_tags()):
        haystack = f"{tag} {sample_label_for_tag(tag)}".lower()
        if include and not all(token in haystack for token in include):
            continue
        if any(token in haystack for token in exclude):
            continue
        matches.append(tag)
    return matches
