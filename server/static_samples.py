from __future__ import annotations

import json
import logging
from copy import deepcopy
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

_SAMPLES_PATH = Path(__file__).resolve().parent.parent / "data" / "tag_samples.json"
_STATIC_SAMPLES: dict[str, dict[str, Any]] = {}


def _normalize_tag_value(tag: str, raw: dict[str, Any]) -> dict[str, Any]:
    contents = list(raw.get("contents") or [])
    if len(contents) < 7:
        contents.extend([" "] * (7 - len(contents)))
    elif len(contents) > 7:
        contents = contents[:7]

    omit_line = raw.get("omit_line")
    if omit_line is None:
        omit_line = False

    return {
        "tag": tag,
        "label": raw.get("label"),
        "contents": contents,
        "tl_text": raw.get("tl_text"),
        "br_text": raw.get("br_text"),
        "number": raw.get("number"),
        "string": raw.get("string"),
        "pair": raw.get("pair"),
        "is_error": bool(raw.get("is_error")),
        "omit_line": bool(omit_line),
    }


def _load_static_samples() -> dict[str, dict[str, Any]]:
    if not _SAMPLES_PATH.exists():
        log.warning("static tag samples not found at %s", _SAMPLES_PATH)
        return {}

    try:
        data = json.loads(_SAMPLES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("failed to load static tag samples from %s: %s", _SAMPLES_PATH, exc)
        return {}

    samples: dict[str, dict[str, Any]] = {}
    for tag, entry in (data.get("tags") or {}).items():
        if entry.get("inferred_kind") != "static":
            continue
        raw = entry.get("tag_value")
        if not isinstance(raw, dict) or raw.get("is_error"):
            continue
        samples[tag] = _normalize_tag_value(tag, raw)

    log.info("loaded %d static tag samples from %s", len(samples), _SAMPLES_PATH)
    return samples


_STATIC_SAMPLES = _load_static_samples()


def static_tag_ids() -> frozenset[str]:
    return frozenset(_STATIC_SAMPLES)


def get_static_tag_value(tag: str) -> dict[str, Any] | None:
    sample = _STATIC_SAMPLES.get(tag)
    if sample is None:
        return None
    return deepcopy(sample)
