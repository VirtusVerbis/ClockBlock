from __future__ import annotations

import time
import unittest

from server.cm_circuit import CmCircuitBreaker, CmCircuitConfig, CircuitState
from server.cm_client import CmSnapshot
from server.cm_format import build_cm_tag_values, format_tag_value_from_sample, normalize_label
from server.static_samples import get_fallback_tag_value


class CmCircuitTests(unittest.TestCase):
    def test_trips_after_threshold(self) -> None:
        breaker = CmCircuitBreaker(
            config=CmCircuitConfig(failure_threshold=3, cooldown_seconds=60, min_interval_seconds=0)
        )
        now = 1_000.0
        self.assertTrue(breaker.allow_request(now))
        for _ in range(3):
            breaker.record_attempt(now)
            breaker.record_failure(now)
        self.assertEqual(breaker.state, CircuitState.OPEN)
        self.assertFalse(breaker.allow_request(now + 1))

    def test_success_resets_failures(self) -> None:
        breaker = CmCircuitBreaker(config=CmCircuitConfig(failure_threshold=3, min_interval_seconds=0))
        breaker.record_failure()
        breaker.record_failure()
        breaker.record_success()
        self.assertEqual(breaker.consecutive_failures, 0)
        self.assertEqual(breaker.state, CircuitState.CLOSED)

    def test_rate_cap_blocks_attempts(self) -> None:
        breaker = CmCircuitBreaker(
            config=CmCircuitConfig(max_attempts_per_hour=2, min_interval_seconds=0)
        )
        now = 2_000.0
        breaker.record_attempt(now)
        breaker.record_attempt(now + 1)
        self.assertFalse(breaker.allow_request(now + 2))

    def test_half_open_after_cooldown(self) -> None:
        breaker = CmCircuitBreaker(
            config=CmCircuitConfig(failure_threshold=1, cooldown_seconds=30, min_interval_seconds=0)
        )
        now = 3_000.0
        breaker.record_attempt(now)
        breaker.record_failure(now)
        self.assertFalse(breaker.allow_request(now + 10))
        self.assertTrue(breaker.allow_request(now + 31))


class CmFormatTests(unittest.TestCase):
    def test_normalize_label(self) -> None:
        self.assertEqual(normalize_label("  Market   price of Bitcoin "), "market price of bitcoin")

    def test_price_format(self) -> None:
        sample = get_fallback_tag_value("cm.markets.price")
        assert sample is not None
        result = format_tag_value_from_sample("cm.markets.price", sample, 69580.0)
        self.assertEqual(result["contents"][0], "/BTC/USD")
        self.assertEqual(result["number"], 69580.0)

    def test_sats_format(self) -> None:
        sample = get_fallback_tag_value("cm.markets.sats_per_dollar")
        assert sample is not None
        result = format_tag_value_from_sample("cm.markets.sats_per_dollar", sample, 1437.0)
        self.assertEqual(result["contents"][0], "/SATS/1USD")
        self.assertEqual(result["number"], 1437.0)

    def test_build_from_fixture(self) -> None:
        snapshot = CmSnapshot(
            modules=[],
            values={
                "p": 69580.0,
                "h": 963260.0,
                "nbmf": 3.0,
            },
            slug_defs={
                "p": "Market price of Bitcoin",
                "h": "Number of blocks in the blockchain",
                "nbmf": "Median fee rate predicted for next block",
            },
            slug_types={
                "p": "price",
                "h": "integer",
                "nbmf": "integer",
            },
        )
        values, matched = build_cm_tag_values(snapshot)
        self.assertGreaterEqual(matched, 3)
        self.assertIn("cm.markets.price", values)
        self.assertIn("cm.blockchain.block_height", values)
        self.assertIn("cm.nextblock.median_fee", values)
        self.assertIn("cm.markets.sats_per_dollar", values)

    def test_merge_keeps_previous_tags(self) -> None:
        previous = {
            "cm.whirlpool.unspent_value": {
                "tag": "cm.whirlpool.unspent_value",
                "label": "old",
                "contents": [" "] * 7,
                "tl_text": "old",
                "br_text": None,
                "number": 1.0,
                "string": None,
                "pair": None,
                "is_error": False,
                "omit_line": False,
            }
        }
        snapshot = CmSnapshot(
            modules=[],
            values={"p": 100.0},
            slug_defs={"p": "Market price of Bitcoin"},
            slug_types={"p": "price"},
        )
        values, _ = build_cm_tag_values(snapshot, previous=previous)
        self.assertIn("cm.whirlpool.unspent_value", values)
        self.assertIn("cm.markets.price", values)


if __name__ == "__main__":
    unittest.main()
