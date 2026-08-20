from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlparse

DEFAULT_MAX_BYTES = 512_000  # 512 KB
_CHUNK_SIZE = 16_384


def read_limited(resp: Any, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = resp.read(_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ValueError("response too large")
        chunks.append(chunk)
    return b"".join(chunks)


def _require_http_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"unsupported URL scheme: {url!r}")


def fetch_text(url: str, *, timeout: float, max_bytes: int = DEFAULT_MAX_BYTES) -> str:
    _require_http_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": "clockblock/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return read_limited(resp, max_bytes).decode("utf-8", errors="replace")


def fetch_json(url: str, *, timeout: float, max_bytes: int = DEFAULT_MAX_BYTES) -> Any:
    text = fetch_text(url, timeout=timeout, max_bytes=max_bytes)
    return json.loads(text)
