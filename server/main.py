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
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter
) -> None:
    session = ClientSession(reader, writer)
    await session.run()


async def run_server() -> None:
    colorama.init()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    configure_display_logger()
    await data_cache.start()
    server = await asyncio.start_server(_handle_client, settings.host, settings.port)
    addrs = ", ".join(str(sock.getsockname()) for sock in server.sockets or [])
    log.info("clockblock backend listening on %s", addrs)
    async with server:
        await server.serve_forever()


def main() -> None:
    try:
        asyncio.run(run_server())
    except KeyboardInterrupt:
        log.info("shutting down")


if __name__ == "__main__":
    main()
