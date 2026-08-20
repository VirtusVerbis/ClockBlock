from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any

from server.auth import generate_challenge, verify_client_signature
from server.catalog import load_catalog, search_tags
from server.config import settings
from server.data import data_cache
from server.display_log import log_display_value
from server.protocol import read_frame, write_frame
from server.render import render_tag_value
from server.tag_html import render_tag_html

log = logging.getLogger(__name__)


class ClientSession:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader = reader
        self.writer = writer
        self.peer = writer.get_extra_info("peername")
        self.challenge = generate_challenge()
        self.authenticated = False
        self.client_uuid: str | None = None
        self.timezone = "UTC"
        self.swap_sep = False
        self.hours24 = False
        self._pending: dict[int, asyncio.Future[dict[str, Any]]] = {}

    async def run(self) -> None:
        peer = self.peer
        log.info("client connected from %s", peer)
        try:
            await write_frame(
                self.writer,
                {
                    "min_version": list(settings.min_version),
                    "challenge": self.challenge,
                },
            )
            while True:
                msg = await read_frame(self.reader)
                await self._handle_message(msg)
        except asyncio.IncompleteReadError:
            log.info("client disconnected %s", peer)
        except Exception:
            log.exception("session error for %s", peer)
        finally:
            self.writer.close()
            try:
                await self.writer.wait_closed()
            except Exception:
                pass

    async def _handle_message(self, msg: dict[str, Any]) -> None:
        cmd = msg.get("cmd")
        if cmd == "client":
            await self._handle_client_auth(msg.get("arg") or {})
            return

        if not self.authenticated:
            log.warning("unauthenticated message from %s: %s", self.peer, cmd)
            return

        reqid = msg.get("reqid")
        if cmd == "timezone":
            if isinstance(msg.get("arg"), str):
                self.timezone = msg["arg"]
            return
        if cmd == "swap_sep":
            self.swap_sep = bool(msg.get("arg"))
            return
        if cmd == "hours24":
            self.hours24 = bool(msg.get("arg"))
            return
        if cmd == "get_groups":
            await self._send_group_catalog()
            return
        if cmd == "get_group":
            await self._reply_get_group(msg.get("arg"), reqid)
            return
        if cmd == "get_value":
            await self._reply_get_value(msg.get("arg"), reqid)
            return
        if cmd == "get_html":
            await self._reply_get_html(msg.get("arg"), reqid)
            return
        if cmd in ("search", "find"):
            await self._reply_search(msg.get("arg"), reqid)
            return
        if cmd == "ping":
            if reqid is not None:
                await write_frame(self.writer, {"reqid": reqid, "pong": True})
            return

        log.warning("ignored cmd=%s reqid=%s arg=%r", cmd, reqid, msg.get("arg"))

    async def _handle_client_auth(self, arg: dict[str, Any]) -> None:
        uuid = arg.get("uuid")
        sig = arg.get("sig")
        version = arg.get("version")
        if not isinstance(uuid, str) or not isinstance(sig, (bytes, bytearray)):
            log.warning("invalid client auth payload from %s", self.peer)
            self.writer.close()
            return
        if not verify_client_signature(uuid, self.challenge, bytes(sig)):
            log.warning("auth failed for uuid=%s from %s", uuid, self.peer)
            self.writer.close()
            return
        self.authenticated = True
        self.client_uuid = uuid
        log.info("authenticated client uuid=%s version=%s from %s", uuid, version, self.peer)

    async def _send_group_catalog(self) -> None:
        groups, _, common_tags = load_catalog()
        now = datetime.now()
        peer_ip = self.peer[0] if self.peer else "0.0.0.0"
        await write_frame(
            self.writer,
            {
                "reqid": 0,
                "set_time": [
                    now.year,
                    now.month,
                    now.day,
                    now.hour,
                    now.minute,
                    now.second,
                    now.weekday(),
                    now.microsecond,
                ],
                "common_tags": common_tags,
                "your_ip": peer_ip,
            },
        )
        await write_frame(self.writer, {"reqid": 0, "all_groups": groups})

    async def _reply_get_group(self, group_name: Any, reqid: Any) -> None:
        if reqid is None:
            return
        _, group_tags, _ = load_catalog()
        tags = group_tags.get(str(group_name), [])
        await write_frame(self.writer, {"reqid": reqid, "group_info": tags})

    async def _reply_search(self, query: Any, reqid: Any) -> None:
        if reqid is None:
            return
        tags = search_tags(query)
        await write_frame(self.writer, {"reqid": reqid, "group_info": tags})

    async def _reply_get_html(self, tag: Any, reqid: Any) -> None:
        if reqid is None:
            return
        tag_name = str(tag)
        value = render_tag_value(tag_name, data_cache.snapshot, tz_name=self.timezone)
        await write_frame(
            self.writer,
            {"reqid": reqid, "tag_html": render_tag_html(tag_name, value)},
        )

    async def _reply_get_value(self, tag: Any, reqid: Any) -> None:
        if reqid is None:
            return
        tag_name = str(tag)
        value = render_tag_value(tag_name, data_cache.snapshot, tz_name=self.timezone)
        if settings.display_log:
            log_display_value(
                client_uuid=self.client_uuid,
                tag=tag_name,
                value=value,
                snap=data_cache.snapshot,
            )
        await write_frame(self.writer, {"reqid": reqid, "tag_value": value})
