from __future__ import annotations

import asyncio
import json
import logging
import time
import urllib.error
import urllib.request
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from server.cm_circuit import CmCircuitBreaker
from server.cm_client import CmClientError, fetch_cm_snapshot
from server.cm_format import build_cm_tag_values
from server.config import settings

log = logging.getLogger(__name__)


@dataclass
class MarketSnapshot:
    btc_usd: float | None = None
    block_height: int | None = None
    sats_per_usd: int | None = None
    median_fee_sat_vb: float | None = None
    updated_at: float = field(default_factory=time.time)
    errors: list[str] = field(default_factory=list)
    cm_tag_values: dict[str, dict[str, Any]] = field(default_factory=dict)
    cm_fetched_at: float | None = None
    cm_source: str = "offline"
    cm_errors: list[str] = field(default_factory=list)
    cm_tag_count: int = 0
    cm_circuit_state: str = "closed"
    cm_circuit_open_until: float | None = None


class DataCache:
    def __init__(self) -> None:
        self._snapshot = MarketSnapshot()
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None
        self._cm_circuit = CmCircuitBreaker(config=settings.cm.circuit)

    @property
    def snapshot(self) -> MarketSnapshot:
        return self._snapshot

    async def start(self, interval_seconds: int | None = None) -> None:
        if self._task is not None:
            return
        await self.refresh()
        refresh_seconds = interval_seconds or settings.cm.refresh_seconds
        self._task = asyncio.create_task(self._loop(refresh_seconds))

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
            new_snap = deepcopy(self._snapshot)
            new_snap.errors = []
            new_snap.cm_errors = []

            if settings.cm.enabled:
                await self._refresh_cm(new_snap)
            else:
                await self._refresh_legacy_cm_fields(new_snap)

            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, self._fetch_coinbase_price, new_snap)
            new_snap.updated_at = time.time()
            self._snapshot = new_snap
            self._log_refresh_summary(new_snap)

    async def _refresh_cm(self, snap: MarketSnapshot) -> None:
        circuit = self._cm_circuit
        snap.cm_circuit_state = circuit.state.value
        snap.cm_circuit_open_until = circuit.open_until

        if not circuit.allow_request():
            snap.cm_source = "stale" if snap.cm_tag_values else "offline"
            snap.cm_tag_count = len(snap.cm_tag_values)
            snap.cm_errors.append(
                f"circuit_{circuit.state.value}"
                + (f" until {circuit.open_until}" if circuit.open_until else "")
            )
            log.info(
                "CM fetch skipped: circuit=%s until=%s tags=%d",
                circuit.state.value,
                circuit.open_until,
                snap.cm_tag_count,
            )
            return

        last_error: Exception | None = None
        attempts = settings.cm.retries + 1
        for attempt in range(attempts):
            circuit.record_attempt()
            try:
                snapshot = await fetch_cm_snapshot(
                    ws_url=settings.cm.ws_url,
                    page_url=settings.cm.page_url,
                    connect_timeout=settings.cm.connect_timeout,
                    message_timeout=settings.cm.message_timeout,
                    total_timeout=settings.cm.total_timeout,
                    page_timeout=settings.cm.page_timeout,
                )
                merged, matched = build_cm_tag_values(snapshot, snap.cm_tag_values)
                circuit.record_success()
                snap.cm_tag_values = merged
                snap.cm_fetched_at = time.time()
                snap.cm_source = "live"
                snap.cm_tag_count = len(merged)
                snap.cm_circuit_state = circuit.state.value
                snap.cm_circuit_open_until = circuit.open_until
                log.info("CM snapshot ok: matched=%d tags=%d", matched, snap.cm_tag_count)
                return
            except (CmClientError, OSError, TimeoutError) as exc:
                last_error = exc
                circuit.record_failure()
                snap.cm_errors.append(str(exc))
                if attempt + 1 < attempts:
                    await asyncio.sleep(settings.cm.retry_backoff_seconds)

        snap.cm_source = "stale" if snap.cm_tag_values else "offline"
        snap.cm_tag_count = len(snap.cm_tag_values)
        snap.cm_circuit_state = circuit.state.value
        snap.cm_circuit_open_until = circuit.open_until
        log.warning(
            "CM snapshot failed, keeping last-good (%d tags): %s",
            snap.cm_tag_count,
            last_error,
        )

    async def _refresh_legacy_cm_fields(self, snap: MarketSnapshot) -> None:
        loop = asyncio.get_running_loop()
        await asyncio.gather(
            loop.run_in_executor(None, self._fetch_price, snap),
            loop.run_in_executor(None, self._fetch_block_height, snap),
            loop.run_in_executor(None, self._fetch_mempool, snap),
        )
        if snap.btc_usd and snap.btc_usd > 0:
            snap.sats_per_usd = int(round(100_000_000 / snap.btc_usd))

    def _log_refresh_summary(self, snap: MarketSnapshot) -> None:
        if not settings.cm.enabled:
            if snap.errors:
                log.warning("data refresh partial errors: %s", "; ".join(snap.errors))
            return
        log.info(
            "CM refresh: source=%s circuit=%s matched=%d errors=%d last_success=%s",
            snap.cm_source,
            snap.cm_circuit_state,
            snap.cm_tag_count,
            len(snap.cm_errors),
            snap.cm_fetched_at,
        )

    def _http_json(self, url: str, timeout: float = 10.0) -> Any:
        req = urllib.request.Request(url, headers={"User-Agent": "clockblock/0.1"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _fetch_coinbase_price(self, snap: MarketSnapshot) -> None:
        if settings.cm.enabled:
            price_tag = snap.cm_tag_values.get("cm.markets.price")
            if price_tag and price_tag.get("number") is not None:
                snap.btc_usd = float(price_tag["number"])
                return
        try:
            data = self._http_json(
                "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd"
            )
            snap.btc_usd = float(data["bitcoin"]["usd"])
        except (urllib.error.URLError, KeyError, TypeError, ValueError) as exc:
            snap.errors.append(f"price: {exc}")

    def _fetch_price(self, snap: MarketSnapshot) -> None:
        self._fetch_coinbase_price(snap)

    def _fetch_block_height(self, snap: MarketSnapshot) -> None:
        try:
            data = self._http_json("https://mempool.space/api/blocks/tip/height")
            if isinstance(data, int):
                snap.block_height = int(data)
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
