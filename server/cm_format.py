from __future__ import annotations

import math
import re
import time
from copy import deepcopy
from typing import Any

from server.cm_client import CmSnapshot
from server.static_samples import get_fallback_tag_value

_SUFFIX_SCALES: dict[str, float] = {
    "/MIL": 1_000_000.0,
    "/BIL": 1_000_000_000.0,
    "/TRL": 1_000_000_000_000.0,
}


def normalize_label(text: str) -> str:
    return " ".join(text.strip().lower().split())


def _load_cm_label_index() -> dict[str, tuple[str, dict[str, Any]]]:
    from server.static_samples import cm_fallback_samples

    index: dict[str, tuple[str, dict[str, Any]]] = {}
    for tag, sample in cm_fallback_samples().items():
        label = sample.get("tl_text") or sample.get("label")
        if isinstance(label, str) and label.strip():
            index[normalize_label(label)] = (tag, sample)
    return index


_LABEL_INDEX = _load_cm_label_index()


def _right_justify_digits(value: float | int, width: int) -> list[str]:
    if isinstance(value, float) and not math.isfinite(value):
        return ["-"] * width
    if float(value).is_integer():
        text = str(int(round(value)))
    else:
        text = f"{value:.2f}".rstrip("0").rstrip(".")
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


def _scaled_display_value(value: float, suffix: str) -> float:
    scale = _SUFFIX_SCALES.get(suffix)
    if scale:
        return value / scale
    return value


def _digit_slot_indices(contents: list[str]) -> list[int]:
    indices: list[int] = []
    for idx, panel in enumerate(contents):
        if panel == " " or panel == "." or panel.isdigit() or re.fullmatch(r"\d+\.", panel):
            indices.append(idx)
    return indices


def _fill_digit_slots(contents: list[str], value: float) -> list[str]:
    panels = list(contents)
    suffix = panels[-1] if panels and panels[-1].startswith("/") else ""
    display_value = _scaled_display_value(value, suffix)

    # detect decimal panel pattern like "16." in sample
    decimal_idx = next((i for i, p in enumerate(panels) if re.fullmatch(r"\d+\.", p)), None)
    if decimal_idx is not None:
        whole = int(display_value)
        frac = display_value - whole
        frac_digit = int(round(frac * 10))
        panels[decimal_idx] = f"{whole}."
        if decimal_idx + 1 < len(panels):
            panels[decimal_idx + 1] = str(frac_digit)
        return panels

    slots = _digit_slot_indices(panels)
    if not slots:
        return panels
    width = len(slots)
    digits = _right_justify_digits(display_value, width)
    for slot, digit in zip(slots, digits):
        panels[slot] = digit
    return panels


def _format_countdown(contents: list[str], target_ts: float) -> list[str]:
    remaining = max(0, int(target_ts - time.time()))
    days, rem = divmod(remaining, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    panels = list(contents)
    values = [days, hours, minutes, seconds]
    value_idx = 0
    for idx, panel in enumerate(panels):
        if panel.startswith("/") and panel.endswith("/GO"):
            continue
        if panel.startswith("/") and panel.count("/") >= 2:
            parts = panel.strip("/").split("/")
            if len(parts) == 2 and value_idx < len(values):
                panels[idx] = f"/{values[value_idx]}/{parts[1]}"
                value_idx += 1
    return panels


def _format_time_ago(contents: list[str], last_block_ts: float) -> list[str]:
    elapsed = max(0, int(time.time() - last_block_ts))
    minutes = max(1, elapsed // 60)
    panels = list(contents)
    minute_text = str(minutes)
    if len(minute_text) > 2:
        minute_text = minute_text[-2:]
    digits = list(minute_text.rjust(2))
    digit_slots = [i for i, p in enumerate(panels) if p == " " or p.isdigit()][:2]
    for slot, digit in zip(digit_slots, digits):
        panels[slot] = digit
    return panels


def _format_btc_decimal(contents: list[str], value: float) -> list[str]:
    panels = list(contents)
    whole = int(value)
    frac = value - whole
    frac_text = f"{frac:.2f}".split(".")[1]
    frac_slots = [i for i, p in enumerate(panels) if p.startswith("/.")]
    whole_slots = [i for i, p in enumerate(panels) if p.isdigit() or p == " "]
    whole_text = str(whole)
    whole_digits = list(whole_text.rjust(sum(1 for i in whole_slots if panels[i] != " ")))
    wi = 0
    for idx in whole_slots:
        if panels[idx] == " " and wi < len(whole_digits):
            panels[idx] = whole_digits[wi]
            wi += 1
        elif panels[idx].isdigit() and wi < len(whole_digits):
            panels[idx] = whole_digits[wi]
            wi += 1
    if frac_slots:
        panels[frac_slots[0]] = f"/.{frac_text}"
    return panels


def format_tag_value_from_sample(
    tag: str,
    sample: dict[str, Any],
    value: float,
    *,
    cell_type: str | None = None,
) -> dict[str, Any]:
    result = deepcopy(sample)
    result["tag"] = tag
    result["is_error"] = False
    result["number"] = float(value) if math.isfinite(value) else None

    contents = list(sample.get("contents") or [])
    if tag == "cm.retarget.retarget_date":
        result["contents"] = _format_countdown(contents, value)
        result["number"] = None
        return result
    if tag == "cm.mempool.time_since_last_block":
        result["contents"] = _format_time_ago(contents, value)
        result["number"] = None
        return result

    if contents[:1] == ["/BTC/USD"]:
        result["contents"] = _price_contents(["BTC", "USD"], "$", value)
        return result
    if contents[:1] == ["/SATS/1USD"]:
        digits = _right_justify_digits(int(round(value)), 4)
        result["contents"] = ["/SATS/1USD", " ", " "] + digits
        return result
    if contents[:1] == ["/SAT/VB"]:
        digits = _right_justify_digits(value, 6)
        result["contents"] = ["/SAT/VB"] + digits
        return result
    if contents[:1] == ["/SATS/BYTE"]:
        digits = _right_justify_digits(value, 1)
        result["contents"] = ["/SATS/BYTE", " ", " ", " ", " ", " "] + digits
        return result
    if contents[:1] == ["/BTC"] and any(p.startswith("/.") for p in contents):
        result["contents"] = _format_btc_decimal(contents, value)
        return result

    result["contents"] = _fill_digit_slots(contents, value)
    return result


def _match_tag_for_def(defn: str) -> tuple[str, dict[str, Any]] | None:
    key = normalize_label(defn)
    hit = _LABEL_INDEX.get(key)
    if hit:
        return hit
    for label, entry in _LABEL_INDEX.items():
        if key in label or label in key:
            return entry
    return None


def build_cm_tag_values(
    snapshot: CmSnapshot,
    previous: dict[str, dict[str, Any]] | None = None,
) -> tuple[dict[str, dict[str, Any]], int]:
    merged: dict[str, dict[str, Any]] = dict(previous or {})
    matched = 0

    for slug, raw_value in snapshot.values.items():
        if not isinstance(raw_value, (int, float)):
            continue
        defn = snapshot.slug_defs.get(slug)
        if not defn:
            continue
        hit = _match_tag_for_def(defn)
        if hit is None:
            continue
        tag, sample = hit
        try:
            merged[tag] = format_tag_value_from_sample(
                tag,
                sample,
                float(raw_value),
                cell_type=snapshot.slug_types.get(slug),
            )
            matched += 1
        except (TypeError, ValueError, OverflowError):
            continue

    price = merged.get("cm.markets.price", {}).get("number")
    if isinstance(price, (int, float)) and price > 0:
        sats_sample = get_fallback_tag_value("cm.markets.sats_per_dollar")
        if sats_sample:
            merged["cm.markets.sats_per_dollar"] = format_tag_value_from_sample(
                "cm.markets.sats_per_dollar",
                sats_sample,
                round(100_000_000 / price),
            )
        mil_sample = get_fallback_tag_value("cm.markets.price_mil")
        if mil_sample:
            merged["cm.markets.price_mil"] = format_tag_value_from_sample(
                "cm.markets.price_mil",
                mil_sample,
                price / 1_000_000.0,
            )

    return merged, matched
