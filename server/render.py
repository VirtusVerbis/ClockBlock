from __future__ import annotations

import math
from copy import deepcopy
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from server.catalog import all_known_tags
from server.config import settings
from server.data import MarketSnapshot
from server.static_samples import get_fallback_tag_value, get_static_tag_value, static_tag_ids

NON_CM_IMPLEMENTED_TAGS: frozenset[str] = frozenset(
    {
        "coinbase.BTC-USD.spot",
        "memes.moscow_time",
        "datetime.world.a",
    }
) | static_tag_ids()

IMPLEMENTED_TAGS: frozenset[str] = NON_CM_IMPLEMENTED_TAGS | frozenset(
    {
        "cm.markets.price",
        "cm.blockchain.block_height",
        "cm.markets.sats_per_dollar",
        "cm.nextblock.median_fee",
    }
)

PLACEHOLDER_TAGS: frozenset[str] = frozenset({"halvening.expected"})


def cm_live_tags(snap: MarketSnapshot) -> frozenset[str]:
    if settings.cm.enabled and snap.cm_tag_values:
        return frozenset(tag for tag in snap.cm_tag_values if tag.startswith("cm."))
    return frozenset()


def is_implemented_tag(tag: str, snap: MarketSnapshot) -> bool:
    if tag in PLACEHOLDER_TAGS:
        return True
    if tag in cm_live_tags(snap):
        return True
    if settings.cm.enabled:
        return tag in NON_CM_IMPLEMENTED_TAGS
    return tag in IMPLEMENTED_TAGS


def _error_tag_value(tag: str, label: str | None = None) -> dict[str, Any]:
    return {
        "tag": tag,
        "label": label or f"{tag} (missing)",
        "contents": ["-"] * 7,
        "tl_text": label or tag,
        "br_text": None,
        "number": None,
        "string": None,
        "pair": None,
        "is_error": True,
        "omit_line": False,
    }


def _right_justify_digits(value: float | int, width: int = 6) -> list[str]:
    if isinstance(value, float) and not math.isfinite(value):
        return ["-"] * width
    text = str(int(round(value))) if float(value).is_integer() else f"{value:.2f}"
    if "." in text:
        whole, frac = text.split(".", 1)
        chars = list(whole.rjust(width - len(frac) - 1)) + ["."] + list(frac)
    else:
        chars = list(text.rjust(width))
    if len(chars) > width:
        chars = chars[-width:]
    while len(chars) < width:
        chars.insert(0, " ")
    return chars[-width:]


def _price_contents(pair: list[str], symbol: str, price: float) -> list[str]:
    digits = list(str(int(round(price))))
    if len(digits) > 5:
        digits = digits[-5:]
    while len(digits) < 5:
        digits.insert(0, " ")
    return [f"/{pair[0]}/{pair[1]}", symbol, *digits]


def render_tag_value(tag: str, snap: MarketSnapshot, tz_name: str = "UTC") -> dict[str, Any]:
    if tag not in all_known_tags():
        return _error_tag_value(tag, f"{tag} (unknown)")

    static_value = get_static_tag_value(tag)
    if static_value is not None:
        return static_value

    if settings.cm.enabled and tag.startswith("cm."):
        cached = snap.cm_tag_values.get(tag)
        if cached:
            return deepcopy(cached)
        fallback = get_fallback_tag_value(tag)
        if fallback is not None:
            return fallback
        return _error_tag_value(tag)

    if tag == "cm.markets.price":
        if snap.btc_usd is None:
            return _error_tag_value(tag, "Market price of Bitcoin")
        return {
            "tag": tag,
            "label": "Market price of Bitcoin",
            "contents": _price_contents(["BTC", "USD"], "$", snap.btc_usd),
            "tl_text": "Market price of Bitcoin",
            "br_text": None,
            "number": float(snap.btc_usd),
            "string": None,
            "pair": ["BTC", "USD"],
            "is_error": False,
            "omit_line": False,
        }

    if tag == "coinbase.BTC-USD.spot":
        if snap.btc_usd is None:
            return _error_tag_value(tag, "Coinbase BTC-USD Spot")
        return {
            "tag": tag,
            "label": "Coinbase BTC-USD Spot",
            "contents": _price_contents(["BTC", "USD"], "$", snap.btc_usd),
            "tl_text": "Coinbase BTC-USD Spot",
            "br_text": None,
            "number": float(snap.btc_usd),
            "string": None,
            "pair": ["BTC", "USD"],
            "is_error": False,
            "omit_line": False,
        }

    if tag == "cm.blockchain.block_height":
        if snap.block_height is None:
            return _error_tag_value(tag, "Number of blocks in the blockchain")
        digits = _right_justify_digits(snap.block_height, 6)
        return {
            "tag": tag,
            "label": "Number of blocks in the blockchain",
            "contents": [" "] + digits,
            "tl_text": "Number of blocks in the blockchain",
            "br_text": None,
            "number": float(snap.block_height),
            "string": None,
            "pair": None,
            "is_error": False,
            "omit_line": False,
        }

    if tag == "cm.markets.sats_per_dollar":
        if snap.sats_per_usd is None:
            return _error_tag_value(tag, "Value of one US Dollar, expressed in Satoshis")
        digits = _right_justify_digits(snap.sats_per_usd, 4)
        return {
            "tag": tag,
            "label": "Value of one US Dollar, expressed in Satoshis",
            "contents": ["/SATS/1USD", " ", " "] + digits,
            "tl_text": "Value of one US Dollar, expressed in Satoshis",
            "br_text": None,
            "number": float(snap.sats_per_usd),
            "string": None,
            "pair": ["SATS", "1USD"],
            "is_error": False,
            "omit_line": False,
        }

    if tag == "cm.nextblock.median_fee":
        fee = snap.median_fee_sat_vb
        if fee is None:
            return _error_tag_value(tag, "Median fee rate predicted for next block")
        digits = _right_justify_digits(fee, 6)
        return {
            "tag": tag,
            "label": "Median fee rate predicted for next block",
            "contents": ["/SAT/VB"] + digits,
            "tl_text": "Median fee rate predicted for next block",
            "br_text": None,
            "number": float(fee),
            "string": None,
            "pair": ["SAT", "VB"],
            "is_error": False,
            "omit_line": False,
        }

    if tag == "memes.moscow_time":
        now = datetime.now(ZoneInfo("Europe/Moscow"))
        hhmm = f"{now.hour:02d}{now.minute:02d}"
        digits = list(hhmm.rjust(4))
        return {
            "tag": tag,
            "label": "Moscow Time",
            "contents": ["/MSCW/TIME", " ", " "] + digits,
            "tl_text": "Moscow Time",
            "br_text": None,
            "number": None,
            "string": None,
            "pair": None,
            "is_error": False,
            "omit_line": False,
        }

    if tag == "datetime.world.a":
        zones = [
            ("HERE", tz_name),
            ("UTC", "UTC"),
            ("JST", "Asia/Tokyo"),
            ("CST", "America/Chicago"),
            ("MSK", "Europe/Moscow"),
            ("CEST", "Europe/Berlin"),
            ("BST", "Europe/London"),
        ]
        panels: list[str] = []
        for label, zone in zones:
            try:
                dt = datetime.now(ZoneInfo(zone))
                hour = dt.hour % 12 or 12
                suffix = "pm" if dt.hour >= 12 else "am"
                panels.append(f"/{hour}{suffix}/{label}")
            except Exception:
                panels.append(f"/--/{label}")
        while len(panels) < 7:
            panels.append("/--/----")
        return {
            "tag": tag,
            "label": "World Time (Group A)",
            "contents": panels[:7],
            "tl_text": "World Time (Group A)",
            "br_text": None,
            "number": None,
            "string": None,
            "pair": None,
            "is_error": False,
            "omit_line": False,
        }

    if tag == "halvening.expected":
        return {
            "tag": tag,
            "label": "Upcoming Halvening Expected",
            "contents": [
                "/?/YRS",
                "/?/MTH",
                "/?/WKS",
                "/?/DAYS",
                "/?/HRS",
                "/?/MIN",
                "/TO/GO",
            ],
            "tl_text": "Upcoming Halvening Expected",
            "br_text": "clockblock placeholder",
            "number": None,
            "string": None,
            "pair": None,
            "is_error": False,
            "omit_line": False,
        }

    fallback = get_fallback_tag_value(tag)
    if fallback is not None:
        return fallback

    return {
        "tag": tag,
        "label": tag,
        "contents": ["-"] * 7,
        "tl_text": tag,
        "br_text": None,
        "number": None,
        "string": None,
        "pair": None,
        "is_error": False,
        "omit_line": False,
    }
