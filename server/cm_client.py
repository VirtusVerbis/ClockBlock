from __future__ import annotations

import asyncio
import json
import logging
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

log = logging.getLogger(__name__)

DEFAULT_WS_URL = "wss://bitcoin.clarkmoody.com/dashboard/ws"
DEFAULT_PAGE_URL = "https://bitcoin.clarkmoody.com/dashboard/"


@dataclass(frozen=True)
class CmSnapshot:
    modules: list[dict[str, Any]]
    values: dict[str, Any]
    slug_defs: dict[str, str]
    slug_types: dict[str, str]


class CmClientError(Exception):
    pass


def _fetch_page(url: str, timeout: float) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "clockblock/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _extract_handshake(html: str) -> tuple[str | None, str | None]:
    c_match = re.search(r'"c"\s*:\s*"([a-f0-9]+)"', html)
    s_match = re.search(r'"s"\s*:\s*"([a-f0-9]+)"', html)
    return (
        c_match.group(1) if c_match else None,
        s_match.group(1) if s_match else None,
    )


def _build_slug_maps(modules: list[dict[str, Any]]) -> tuple[dict[str, str], dict[str, str]]:
    defs: dict[str, str] = {}
    types: dict[str, str] = {}
    for module in modules:
        for row in module.get("rows") or []:
            for cell in row.get("cells") or []:
                if cell.get("type") == "label":
                    continue
                slug = cell.get("slug")
                if not isinstance(slug, str):
                    continue
                if cell.get("def"):
                    defs[slug] = str(cell["def"])
                if cell.get("type"):
                    types[slug] = str(cell["type"])
    return defs, types


def _apply_upd_values(values: dict[str, Any], payload: dict[str, Any]) -> None:
    for key, val in payload.items():
        if not isinstance(key, str):
            continue
        if key.startswith("r:"):
            slug = key[2:]
            values[slug] = val


async def fetch_cm_snapshot(
    *,
    ws_url: str = DEFAULT_WS_URL,
    page_url: str = DEFAULT_PAGE_URL,
    connect_timeout: float = 5.0,
    message_timeout: float = 10.0,
    total_timeout: float = 15.0,
    page_timeout: float = 5.0,
    use_page_handshake: bool = True,
    wait_for_upd_batches: int = 1,
) -> CmSnapshot:
    import websockets

    async def _run() -> CmSnapshot:
        c_token: str | None = None
        s_token: str | None = None
        if use_page_handshake:
            try:
                html = await asyncio.get_running_loop().run_in_executor(
                    None, _fetch_page, page_url, page_timeout
                )
                c_token, s_token = _extract_handshake(html)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                log.debug("CM page handshake skipped: %s", exc)

        modules: list[dict[str, Any]] = []
        values: dict[str, Any] = {}
        got_mod = False
        got_sta = False
        upd_batches = 0

        async with websockets.connect(ws_url, open_timeout=connect_timeout) as ws:
            if c_token and s_token:
                await ws.send(
                    json.dumps({"op": "c", "ch": "", "pl": {"c": c_token, "s": s_token}})
                )
            for channel in ("mod", "sta", "upd"):
                await ws.send(json.dumps({"op": "sub", "ch": channel}))

            deadline = asyncio.get_running_loop().time() + message_timeout
            while asyncio.get_running_loop().time() < deadline:
                remaining = deadline - asyncio.get_running_loop().time()
                raw = await asyncio.wait_for(ws.recv(), timeout=max(0.1, remaining))
                data = json.loads(raw)
                op = data.get("op")
                ch = data.get("ch")
                payload = data.get("pl")

                if op == "dat" and ch == "mod" and isinstance(payload, list):
                    modules = payload
                    got_mod = True
                elif op == "dat" and ch == "sta" and isinstance(payload, dict):
                    values.update(payload)
                    got_sta = True
                elif op == "dat" and ch == "upd" and isinstance(payload, dict):
                    _apply_upd_values(values, payload)
                    upd_batches += 1

                if got_mod and got_sta and upd_batches >= wait_for_upd_batches:
                    break

        if not got_mod or not got_sta:
            raise CmClientError("timed out waiting for mod/sta snapshot")

        slug_defs, slug_types = _build_slug_maps(modules)
        return CmSnapshot(
            modules=modules,
            values=values,
            slug_defs=slug_defs,
            slug_types=slug_types,
        )

    try:
        return await asyncio.wait_for(_run(), timeout=total_timeout)
    except TimeoutError as exc:
        raise CmClientError("CM snapshot timed out") from exc
    except Exception as exc:
        if isinstance(exc, CmClientError):
            raise
        raise CmClientError(str(exc)) from exc
