from __future__ import annotations

import struct
from typing import Any

import cbor2

MAGIC = 0xBC
MAX_MSG_RX = 262144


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


async def read_frame(reader) -> dict[str, Any]:
    header = await reader.readexactly(4)
    length = unpack_header(header)
    payload = await reader.readexactly(length)
    msg = cbor2.loads(payload)
    if not isinstance(msg, dict):
        raise ValueError("CBOR payload must be a map")
    return msg


async def write_frame(writer, msg: dict[str, Any]) -> None:
    writer.write(pack_frame(msg))
    await writer.drain()
