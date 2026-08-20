from __future__ import annotations

import asyncio
import struct
from typing import Any

import cbor2

MAGIC = 0xBC
MAX_MSG_RX = 262144
MAX_CBOR_DEPTH = 32


def pack_frame(msg: dict[str, Any]) -> bytes:
    body = cbor2.dumps(msg)
    if len(body) > MAX_MSG_RX:
        raise ValueError(f"frame too large: {len(body)} bytes")
    header = struct.pack(">I", (MAGIC << 24) | len(body))
    return header + body


def unpack_header(header: bytes) -> int:
    if len(header) != 4:
        raise ValueError("header must be 4 bytes")
    if header[0] != MAGIC:
        raise ValueError(f"bad magic byte: 0x{header[0]:02x}")
    length = struct.unpack(">I", header)[0] & 0xFFFFFF
    if length <= 0 or length > MAX_MSG_RX:
        raise ValueError(f"invalid frame length: {length}")
    return length


def decode_cbor_map(payload: bytes) -> dict[str, Any]:
    try:
        msg = cbor2.loads(payload, max_depth=MAX_CBOR_DEPTH)
    except (RecursionError, ValueError, cbor2.CBORDecodeError) as exc:
        raise ValueError("invalid CBOR") from exc
    if not isinstance(msg, dict):
        raise ValueError("CBOR payload must be a map")
    return msg


async def read_frame(reader, *, timeout: float | None = None) -> dict[str, Any]:
    async def _readexactly(n: int) -> bytes:
        if timeout is None:
            return await reader.readexactly(n)
        return await asyncio.wait_for(reader.readexactly(n), timeout=timeout)

    header = await _readexactly(4)
    length = unpack_header(header)
    payload = await _readexactly(length)
    return decode_cbor_map(payload)


async def write_frame(writer, msg: dict[str, Any]) -> None:
    writer.write(pack_frame(msg))
    await writer.drain()
