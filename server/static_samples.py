from __future__ import annotations

import json
import logging
from copy import deepcopy
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

_SAMPLES_PATH = Path(__file__).resolve().parent.parent / "data" / "tag_samples.json"
_MISSING_SUFFIX = " (missing)"
_STATIC_SAMPLES: dict[str, dict[str, Any]] = {}
_ALL_SAMPLES: dict[str, dict[str, Any]] = {}
_SAMPLE_LABELS: dict[str, str] = {}


def _cleaned_label(raw: dict[str, Any], tag: str) -> str:
    for key in ("tl_text", "label"):
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            text = value.strip()
            if text.endswith(_MISSING_SUFFIX):
                text = text[: -len(_MISSING_SUFFIX)].strip()
            if text:
                return text
    return tag


def _normalize_tag_value(tag: str, raw: dict[str, Any], *, force_ok: bool = False) -> dict[str, Any]:
    contents = list(raw.get("contents") or [])
    if len(contents) < 7:
        contents.extend([" "] * (7 - len(contents)))
    elif len(contents) > 7:
        contents = contents[:7]

    omit_line = raw.get("omit_line")
    if omit_line is None:
        omit_line = False

    label = _cleaned_label(raw, tag) if force_ok else raw.get("label")
    tl_text = raw.get("tl_text")
    if force_ok:
        if not isinstance(tl_text, str) or not tl_text.strip() or tl_text.endswith(_MISSING_SUFFIX):
            tl_text = label

    br_text = raw.get("br_text")
    if force_ok and raw.get("is_error"):
        br_text = None

    return {
        "tag": tag,
        "label": label,
        "contents": contents,
        "tl_text": tl_text,
        "br_text": br_text,
        "number": raw.get("number"),
        "string": raw.get("string"),
        "pair": raw.get("pair"),
        "is_error": False if force_ok else bool(raw.get("is_error")),
        "omit_line": bool(omit_line),
    }


def _load_samples() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, str]]:
    if not _SAMPLES_PATH.exists():
        log.warning("tag samples not found at %s", _SAMPLES_PATH)
        return {}, {}, {}

    try:
        data = json.loads(_SAMPLES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("failed to load tag samples from %s: %s", _SAMPLES_PATH, exc)
        return {}, {}, {}

    all_samples: dict[str, dict[str, Any]] = {}
    static_samples: dict[str, dict[str, Any]] = {}
    labels: dict[str, str] = {}
    for tag, entry in (data.get("tags") or {}).items():
        raw = entry.get("tag_value")
        if not isinstance(raw, dict):
            continue
        labels[tag] = _cleaned_label(raw, tag)
        fallback = _normalize_tag_value(tag, raw, force_ok=True)
        all_samples[tag] = fallback
        if entry.get("inferred_kind") == "static" and not raw.get("is_error"):
            static_samples[tag] = _normalize_tag_value(tag, raw)

    log.info(
        "loaded %d tag samples (%d static) from %s",
        len(all_samples),
        len(static_samples),
        _SAMPLES_PATH,
    )
    return all_samples, static_samples, labels


_ALL_SAMPLES, _STATIC_SAMPLES, _SAMPLE_LABELS = _load_samples()


def static_tag_ids() -> frozenset[str]:
    return frozenset(_STATIC_SAMPLES)


def get_static_tag_value(tag: str) -> dict[str, Any] | None:
    sample = _STATIC_SAMPLES.get(tag)
    if sample is None:
        return None
    return deepcopy(sample)


def get_fallback_tag_value(tag: str) -> dict[str, Any] | None:
    sample = _ALL_SAMPLES.get(tag)
    if sample is None:
        return None
    return deepcopy(sample)


def cm_fallback_samples() -> dict[str, dict[str, Any]]:
    return {tag: sample for tag, sample in _ALL_SAMPLES.items() if tag.startswith("cm.")}


def sample_label_for_tag(tag: str) -> str:
    return _SAMPLE_LABELS.get(tag, tag)
