from __future__ import annotations

import io
import unittest
from unittest import mock

from server.http_utils import fetch_text, read_limited


class HttpUtilsTests(unittest.TestCase):
    def test_read_limited_accepts_under_cap(self) -> None:
        resp = io.BytesIO(b"hello world")
        self.assertEqual(read_limited(resp, 100), b"hello world")

    def test_read_limited_stops_at_cap(self) -> None:
        resp = io.BytesIO(b"x" * 50)
        with self.assertRaises(ValueError) as ctx:
            read_limited(resp, 16)
        self.assertEqual(str(ctx.exception), "response too large")

    def test_fetch_text_rejects_non_http(self) -> None:
        with self.assertRaises(ValueError):
            fetch_text("file:///etc/passwd", timeout=1.0)

    def test_fetch_text_uses_read_limited(self) -> None:
        fake_resp = mock.MagicMock()
        fake_resp.read.side_effect = [b"ok", b""]
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.__exit__.return_value = False
        with mock.patch("server.http_utils.urllib.request.urlopen", return_value=fake_resp):
            text = fetch_text("https://example.com/", timeout=1.0)
        self.assertEqual(text, "ok")


if __name__ == "__main__":
    unittest.main()
