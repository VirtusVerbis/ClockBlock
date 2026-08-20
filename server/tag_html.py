from __future__ import annotations

import html
from typing import Any


def _escape(text: str) -> str:
    return html.escape(text, quote=True)


def _panel_cell(panel: str) -> str:
    text = panel if panel else " "
    if text.startswith("/"):
        parts = [part for part in text.split("/") if part]
        if len(parts) >= 2:
            over = _escape(parts[0])
            under = _escape(parts[1])
            return (
                '<td class="be-dig">\n'
                f'<div class="be-ou"><span class="be-over">{over}</span>\n'
                f"<hr><span class=\"be-under\">{under}</span>\n"
                "</td>"
            )
        if len(parts) == 1:
            over = _escape(parts[0])
            return (
                '<td class="be-dig">\n'
                f'<div class="be-ou"><span class="be-over">{over}</span>\n'
                '<br><span class="be-under">&nbsp;</span>\n'
                "</td>"
            )
    display = _escape(text) if text.strip() else " "
    return (
        '<td class="be-dig">\n'
        f'<span class="be-single-char">{display}</span>\n'
        "</td>"
    )


def render_tag_html(tag: str, value: dict[str, Any]) -> str:
    label = value.get("label")
    title = _escape(str(label)) if label else _escape(f"{tag} (missing)")

    tl_text = value.get("tl_text")
    if value.get("omit_line") or not tl_text:
        header = "&nbsp;"
    else:
        header = _escape(str(tl_text))

    contents = list(value.get("contents") or [])
    if len(contents) < 7:
        contents.extend(["-"] * (7 - len(contents)))
    elif len(contents) > 7:
        contents = contents[:7]

    if value.get("is_error"):
        contents = ["-"] * 7

    panels = "\n".join(_panel_cell(panel) for panel in contents)
    return (
        f'<table class="be-preview" title="{title}"><tbody><tr>\n'
        f'<td class="be-tl-text" colspan=7>{header}</td><tr>\n'
        f"{panels}\n"
        "</tbody></table>"
    )
