"""Minimal client to test the local clockblock backend."""

from __future__ import annotations

import hashlib
import json
import socket
import struct
import sys
import time

import cbor2
from ecdsa import SECP256k1, SigningKey

BACKEND_AUTH_KEY = bytes.fromhex(
    "29b4c14c063d99fe9843eeae7619d2e78906062881c7bbea1befaa866d8ee234"
)


def read_frame(sock: socket.socket) -> dict:
    hdr = sock.recv(4)
    length = struct.unpack(">I", hdr)[0] & 0xFFFFFF
    payload = b""
    while len(payload) < length:
        payload += sock.recv(length - len(payload))
    return cbor2.loads(payload)


def send_frame(sock: socket.socket, msg: dict) -> None:
    body = cbor2.dumps(msg)
    sock.sendall(struct.pack(">I", 0xBC000000 | len(body)) + body)


def sign_challenge(uuid_str: str, challenge: bytes) -> bytes:
    digest = hashlib.sha256(
        hashlib.sha256(uuid_str.encode() + b"\n" + challenge).digest()
    ).digest()
    sk = SigningKey.from_string(BACKEND_AUTH_KEY, curve=SECP256k1)
    return sk.sign_digest(
        digest,
        sigencode=lambda r, s, order: r.to_bytes(32, "big") + s.to_bytes(32, "big"),
    )


def main() -> None:
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 21021

    sock = socket.create_connection((host, port), timeout=10)
    challenge = read_frame(sock)["challenge"]
    uuid = "clockblock-test-client"
    send_frame(
        sock,
        {
            "cmd": "client",
            "arg": {"uuid": uuid, "sig": sign_challenge(uuid, challenge), "version": "1.2.3"},
        },
    )
    send_frame(sock, {"cmd": "get_groups"})
    send_frame(sock, {"cmd": "get_value", "arg": "cm.markets.price", "reqid": 42})

    end = time.time() + 5
    while time.time() < end:
        sock.settimeout(1)
        try:
            msg = read_frame(sock)
            if "tag_value" in msg:
                print(json.dumps(msg["tag_value"], indent=2))
            elif "all_groups" in msg:
                print(f"groups: {len(msg['all_groups'])}")
        except TimeoutError:
            pass
    sock.close()


if __name__ == "__main__":
    main()
