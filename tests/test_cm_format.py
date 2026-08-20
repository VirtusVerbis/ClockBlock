from __future__ import annotations

import time
import unittest

from server.cm_circuit import CmCircuitBreaker, CmCircuitConfig, CircuitState
from server.cm_client import CmSnapshot
from server.cm_format import build_cm_tag_values, format_tag_value_from_sample, normalize_label
from server.static_samples import cm_fallback_samples, get_fallback_tag_value

# Sample number field captured at a slightly different moment than panel contents.
SKIP_DRIFT_TAGS = frozenset({
    "cm.commodity_markets.bitcoin_vs_gold_market_cap",
    "cm.lightning.total_capacity",
    "cm.markets.market_capitalization",
    "cm.mining_economics.avg_fees_vs_reward",
    "cm.treasuries.held_in_corp_treasuries",
    "cm.tx_fees.fee_value",
    "cm.whirlpool.tx0_volume_30_days",
    "cm.whirlpool.unspent_capacity",
})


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

    def test_btc_decimal_format(self) -> None:
        cases = [
            ("cm.lightning.total_capacity", 3754.59876309, ["/BTC", " ", "3", "7", "5", "4", "/.60"]),
            ("cm.lightning.tor_capacity", 2835.23448578, ["/BTC", " ", "2", "8", "3", "5", "/.23"]),
            ("cm.nextblock.output", 7498.15279204, ["/BTC", " ", "7", "4", "9", "8", "/.15"]),
            ("cm.whirlpool.unspent_capacity", 5654.46518493, ["/BTC", " ", "5", "6", "5", "4", "/.47"]),
        ]
        for tag, value, expected in cases:
            sample = get_fallback_tag_value(tag)
            assert sample is not None
            result = format_tag_value_from_sample(tag, sample, value)
            self.assertEqual(result["contents"], expected, tag)

    def test_embedded_decimal_format(self) -> None:
        cases = [
            (
                "cm.commodity_markets.bitcoin_priced_in_gold",
                16.4,
                ["/OZ/1BTC", " ", " ", "1", "6.", "4", "/OZ"],
            ),
            (
                "cm.economics.daily_value_throughput",
                53_077_026_329.0,
                ["/USD", "5", "3.", "0", "7", "7", "/BIL"],
            ),
            (
                "cm.supply.money_supply",
                20_072_429.25979491,
                ["/BTC", "2", "0.", "0", "7", "2", "/MIL"],
            ),
            (
                "cm.retarget.estimated_difficulty_change",
                -0.7,
                [" ", " ", " ", " ", "-", "0.", "7"],
            ),
            (
                "cm.mining_economics.daily_phash_value",
                31.91,
                ["/USD", " ", " ", "3", "1.", "9", "1"],
            ),
        ]
        for tag, value, expected in cases:
            sample = get_fallback_tag_value(tag)
            assert sample is not None
            result = format_tag_value_from_sample(tag, sample, value)
            self.assertEqual(result["contents"], expected, tag)

    def test_scaled_integer_suffix(self) -> None:
        cases = [
            ("cm.blockchain.utxo_set_size", 165_832_273.0, [" ", " ", " ", "1", "6", "5", "/MIL"]),
            ("cm.mining.difficulty", 127_479_855_693_691.0, [" ", " ", " ", "1", "2", "7", "/TRL"]),
            ("cm.lightning.capacity_value", 259_918_523.0, ["/USD", " ", " ", "2", "5", "9", "/MIL"]),
        ]
        for tag, value, expected in cases:
            sample = get_fallback_tag_value(tag)
            assert sample is not None
            result = format_tag_value_from_sample(tag, sample, value)
            self.assertEqual(result["contents"], expected, tag)

    def test_integer_no_decimal_marker(self) -> None:
        cases = [
            ("cm.mining.hash_rate_2016_blocks", 905.9, ["/EH/SECS", " ", " ", " ", "9", "0", "5"]),
            ("cm.security.hash_rate_90_days", 921.7, ["/EH/SECS", " ", " ", " ", "9", "2", "1"]),
            (
                "cm.whirlpool.spent_cycle_output_30_days",
                729.54907257,
                ["/BTC", " ", " ", " ", "7", "2", "9"],
            ),
        ]
        for tag, value, expected in cases:
            sample = get_fallback_tag_value(tag)
            assert sample is not None
            result = format_tag_value_from_sample(tag, sample, value)
            self.assertEqual(result["contents"], expected, tag)

    def test_cm_sample_round_trip(self) -> None:
        for tag, sample in cm_fallback_samples().items():
            number = sample.get("number")
            if number is None or tag in SKIP_DRIFT_TAGS:
                continue
            result = format_tag_value_from_sample(tag, sample, float(number))
            self.assertEqual(
                result["contents"],
                sample["contents"],
                f"{tag}: {result['contents']} != {sample['contents']}",
            )


if __name__ == "__main__":
    unittest.main()
