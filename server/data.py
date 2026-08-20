from __future__ import annotations

import asyncio
import json
import logging
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)


@dataclass
class MarketSnapshot:
    btc_usd: float | None = None
    block_height: int | None = None
    sats_per_usd: int | None = None
    median_fee_sat_vb: float | None = None
    updated_at: float = field(default_factory=time.time)
    errors: list[str] = field(default_factory=list)


class DataCache:
    def __init__(self) -> None:
        self._snapshot = MarketSnapshot()
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None

    @property
    def snapshot(self) -> MarketSnapshot:
        return self._snapshot

    async def start(self, interval_seconds: int = 120) -> None:
        if self._task is not None:
            return
        await self.refresh()
        self._task = asyncio.create_task(self._loop(interval_seconds))

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None

    async def _loop(self, interval_seconds: int) -> None:
        while True:
            await asyncio.sleep(interval_seconds)
            await self.refresh()

    async def refresh(self) -> None:
        async with self._lock:
            snap = MarketSnapshot()
            loop = asyncio.get_running_loop()
            await asyncio.gather(
                loop.run_in_executor(None, self._fetch_price, snap),
                loop.run_in_executor(None, self._fetch_block_height, snap),
                loop.run_in_executor(None, self._fetch_mempool, snap),
            )
            if snap.btc_usd and snap.btc_usd > 0:
                snap.sats_per_usd = int(round(100_000_000 / snap.btc_usd))
            snap.updated_at = time.time()
            self._snapshot = snap
            if snap.errors:
                log.warning("data refresh partial errors: %s", "; ".join(snap.errors))

    def _http_json(self, url: str, timeout: float = 10.0) -> Any:
        req = urllib.request.Request(url, headers={"User-Agent": "clockblock/0.1"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _fetch_price(self, snap: MarketSnapshot) -> None:
        try:
            data = self._http_json(
                "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd"
            )
            snap.btc_usd = float(data["bitcoin"]["usd"])
        except (urllib.error.URLError, KeyError, TypeError, ValueError) as exc:
            snap.errors.append(f"price: {exc}")

    def _fetch_block_height(self, snap: MarketSnapshot) -> None:
        try:
            data = self._http_json("https://mempool.space/api/blocks/tip/height")
            if isinstance(data, int):
                snap.block_height = data
            else:
                snap.block_height = int(data)
        except (urllib.error.URLError, TypeError, ValueError) as exc:
            snap.errors.append(f"block_height: {exc}")

    def _fetch_mempool(self, snap: MarketSnapshot) -> None:
        try:
            data = self._http_json("https://mempool.space/api/v1/fees/recommended")
            snap.median_fee_sat_vb = float(data.get("halfHourFee", data.get("hourFee", 1)))
        except (urllib.error.URLError, KeyError, TypeError, ValueError) as exc:
            snap.errors.append(f"mempool: {exc}")


data_cache = DataCache()
