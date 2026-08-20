"""Quick checks for tag_html panel rendering."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server.tag_html import _panel_cell, render_tag_html


def main() -> None:
    btc = _panel_cell("/BTC/USD")
    assert "BTC" in btc and "<hr>" in btc and "USD" in btc

    sell = _panel_cell("/SELL")
    assert "SELL" in sell and "<br>" in sell and "&nbsp;" in sell

    dollar = _panel_cell("$")
    assert "be-single-char" in dollar and "$" in dollar

    value = {
        "label": "Static: Sell",
        "tl_text": None,
        "contents": ["/SELL", "U", "S", "D", " ", "/BUY", "=bitcoin"],
        "is_error": False,
        "omit_line": False,
    }
    html_out = render_tag_html("static.sell.USD", value)
    assert "be-preview" in html_out
    assert "Static: Sell" in html_out
    assert "SELL" in html_out

    err = render_tag_html(
        "not.a.real.tag",
        {
            "label": "not.a.real.tag (unknown)",
            "tl_text": "not.a.real.tag (unknown)",
            "contents": ["-"] * 7,
            "is_error": True,
        },
    )
    assert err.count("be-single-char") == 7
    print("tag_html unit checks passed")


if __name__ == "__main__":
    main()
