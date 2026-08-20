from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cbor2

from server import catalog
from server.limits import MAX_SEARCH_LEN, MIN_SEARCH_LEN, bounded_str
from server.protocol import MAX_CBOR_DEPTH, MAX_MSG_RX, decode_cbor_map, pack_frame, unpack_header


class ProtocolTests(unittest.TestCase):
    def test_unpack_header_rejects_bad_magic(self) -> None:
        header = struct.pack(">I", (0x00 << 24) | 10)
        with self.assertRaises(ValueError):
            unpack_header(header)

    def test_unpack_header_rejects_oversize(self) -> None:
        header = struct.pack(">I", (0xBC << 24) | (MAX_MSG_RX + 1))
        with self.assertRaises(ValueError):
            unpack_header(header)

    def test_unpack_header_accepts_valid(self) -> None:
        header = struct.pack(">I", (0xBC << 24) | 42)
        self.assertEqual(unpack_header(header), 42)

    def test_decode_rejects_nested_cbor(self) -> None:
        nested = [1]
        for _ in range(MAX_CBOR_DEPTH + 5):
            nested = [nested]
        payload = cbor2.dumps(nested)
        with self.assertRaises(ValueError) as ctx:
            decode_cbor_map(payload)
        self.assertEqual(str(ctx.exception), "invalid CBOR")

    def test_decode_accepts_shallow_map(self) -> None:
        payload = cbor2.dumps({"cmd": "ping", "reqid": 1})
        msg = decode_cbor_map(payload)
        self.assertEqual(msg["cmd"], "ping")

    def test_pack_frame_roundtrip_header(self) -> None:
        frame = pack_frame({"cmd": "ping"})
        length = unpack_header(frame[:4])
        self.assertEqual(length, len(frame) - 4)


class LimitsTests(unittest.TestCase):
    def test_bounded_str_rejects_non_str(self) -> None:
        self.assertIsNone(bounded_str(123, max_len=10))

    def test_bounded_str_rejects_too_long(self) -> None:
        self.assertIsNone(bounded_str("x" * 11, max_len=10))

    def test_bounded_str_accepts(self) -> None:
        self.assertEqual(bounded_str("abc", max_len=10), "abc")


class SearchTagsTests(unittest.TestCase):
    def test_search_requires_min_length(self) -> None:
        self.assertEqual(catalog.search_tags("ab"), [])
        self.assertEqual(catalog.search_tags("a"), [])

    def test_search_rejects_too_long(self) -> None:
        self.assertEqual(catalog.search_tags("x" * (MAX_SEARCH_LEN + 1)), [])

    def test_search_finds_price(self) -> None:
        matches = catalog.search_tags("price")
        self.assertTrue(any("price" in tag.lower() for tag in matches))
        self.assertGreaterEqual(len("price"), MIN_SEARCH_LEN)


class CatalogCacheTests(unittest.TestCase):
    def test_cache_reuses_loaded_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog_snapshot.json"
            path.write_text(
                '{"all_groups":[["g","G","d"]],"group_tags":{"g":["t.one"]},"common_tags":["t.one"]}',
                encoding="utf-8",
            )
            catalog._cache_mtime = None
            catalog._cache_catalog = None
            catalog._cache_known_tags = None
            with mock.patch.object(catalog, "_SNAPSHOT_PATH", path):
                first = catalog.load_catalog()
                with mock.patch.object(catalog, "_load_catalog_from_disk") as loader:
                    second = catalog.load_catalog()
                    loader.assert_not_called()
                self.assertEqual(first, second)
                self.assertIn("t.one", catalog.all_known_tags())


if __name__ == "__main__":
    unittest.main()
