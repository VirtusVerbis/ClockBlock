from __future__ import annotations

import asyncio
import logging

import colorama

from server.config import settings
from server.connection import ClientSession
from server.data import data_cache
from server.display_log import configure_display_logger

log = logging.getLogger(__name__)


async def _handle_client(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    *,
    connection_slots: asyncio.Semaphore,
) -> None:
    acquired = False
    try:
        await connection_slots.acquire()
        acquired = True
        session = ClientSession(reader, writer)
        await session.run()
    finally:
        if acquired:
            connection_slots.release()
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


async def run_server() -> None:
    colorama.init()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    configure_display_logger()
    await data_cache.start()
    connection_slots = asyncio.Semaphore(settings.max_connections)

    async def _client_cb(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await _handle_client(reader, writer, connection_slots=connection_slots)

    server = await asyncio.start_server(_client_cb, settings.host, settings.port)
    addrs = ", ".join(str(sock.getsockname()) for sock in server.sockets or [])
    log.info("clockblock backend listening on %s", addrs)
    log.info(
        "limits: max_connections=%d handshake_timeout=%.1fs idle_timeout=%.1fs max_unauth_frames=%d",
        settings.max_connections,
        settings.handshake_timeout,
        settings.idle_timeout,
        settings.max_unauth_frames,
    )
    async with server:
        await server.serve_forever()


def main() -> None:
    try:
        asyncio.run(run_server())
    except KeyboardInterrupt:
        log.info("shutting down")


if __name__ == "__main__":
    main()
