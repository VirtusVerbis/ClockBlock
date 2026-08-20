from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from server.limits import MAX_SEARCH_LEN, MIN_SEARCH_LEN, bounded_str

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
    ["static", "Static", "Static displays and signs"],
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
    "static": [
        "static.bitcoin",
        "static.all-bs",
        "static.honey-bs",
        "static.b-best",
    ],
}

_SNAPSHOT_PATH = Path(__file__).resolve().parent.parent / "data" / "catalog_snapshot.json"

_CatalogTuple = tuple[list[list[str]], dict[str, list[str]], list[str]]
_cache_mtime: float | None = None
_cache_catalog: _CatalogTuple | None = None
_cache_known_tags: set[str] | None = None


def _resolve_common_tags(group_tags: dict[str, list[str]], common_tags: Any) -> list[str]:
    if isinstance(common_tags, list) and common_tags:
        return list(common_tags)
    common_group = group_tags.get("common") or []
    if common_group:
        return list(common_group)
    return list(COMMON_TAGS)


def _build_known_tags(group_tags: dict[str, list[str]], common_tags: list[str]) -> set[str]:
    tags = set(common_tags)
    for items in group_tags.values():
        tags.update(items)
    return tags


def _load_catalog_from_disk() -> _CatalogTuple:
    if not _SNAPSHOT_PATH.exists():
        return DEFAULT_GROUPS, DEFAULT_GROUP_TAGS, COMMON_TAGS
    data = json.loads(_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    groups = data.get("all_groups", DEFAULT_GROUPS)
    group_tags = data.get("group_tags", DEFAULT_GROUP_TAGS)
    common_tags = _resolve_common_tags(group_tags, data.get("common_tags"))
    return groups, group_tags, common_tags


def load_catalog() -> _CatalogTuple:
    global _cache_mtime, _cache_catalog, _cache_known_tags

    try:
        mtime = _SNAPSHOT_PATH.stat().st_mtime if _SNAPSHOT_PATH.exists() else None
    except OSError:
        mtime = None

    if _cache_catalog is not None and mtime == _cache_mtime:
        return _cache_catalog

    catalog = _load_catalog_from_disk()
    _cache_mtime = mtime
    _cache_catalog = catalog
    _cache_known_tags = _build_known_tags(catalog[1], catalog[2])
    return catalog


def all_known_tags() -> set[str]:
    global _cache_known_tags
    load_catalog()
    assert _cache_known_tags is not None
    return set(_cache_known_tags)


def search_tags(query: Any) -> list[str]:
    text = bounded_str(query, max_len=MAX_SEARCH_LEN)
    if text is None:
        return []
    text = text.strip()
    if len(text) < MIN_SEARCH_LEN:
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
