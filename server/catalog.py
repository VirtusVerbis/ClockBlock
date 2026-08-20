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


def load_catalog() -> tuple[list[list[str]], dict[str, list[str]], list[str]]:
    if not _SNAPSHOT_PATH.exists():
        return DEFAULT_GROUPS, DEFAULT_GROUP_TAGS, COMMON_TAGS
    data = json.loads(_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    groups = data.get("all_groups", DEFAULT_GROUPS)
    group_tags = data.get("group_tags", DEFAULT_GROUP_TAGS)
    common_tags = data.get("common_tags", COMMON_TAGS)
    return groups, group_tags, common_tags


def all_known_tags() -> set[str]:
    _, group_tags, common_tags = load_catalog()
    tags = set(common_tags)
    for items in group_tags.values():
        tags.update(items)
    return tags
