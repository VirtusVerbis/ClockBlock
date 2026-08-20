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
        chunk = sock.recv(length - len(payload))
        if not chunk:
            raise ConnectionError("connection closed")
        payload += chunk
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


def send_await(sock: socket.socket, cmd: str, arg=None, *, reqid: int, timeout: float = 5.0) -> dict:
    msg: dict = {"cmd": cmd, "reqid": reqid}
    if arg is not None:
        msg["arg"] = arg
    send_frame(sock, msg)
    deadline = time.time() + timeout
    while time.time() < deadline:
        remaining = max(0.1, deadline - time.time())
        sock.settimeout(remaining)
        try:
            reply = read_frame(sock)
        except TimeoutError:
            continue
        if reply.get("reqid") == reqid:
            return reply
        if reply.get("reqid") == 0:
            continue
    raise TimeoutError(f"timed out waiting for {cmd} reqid={reqid}")


def collect_push(sock: socket.socket, keys: set[str], timeout: float = 5.0) -> dict:
    collected: dict = {}
    deadline = time.time() + timeout
    while time.time() < deadline and not keys.issubset(collected):
        remaining = max(0.1, deadline - time.time())
        sock.settimeout(remaining)
        try:
            reply = read_frame(sock)
        except TimeoutError:
            continue
        for key in keys:
            if key in reply:
                collected[key] = reply[key]
    return collected


def _check(name: str, ok: bool, detail: str = "") -> None:
    status = "PASS" if ok else "FAIL"
    extra = f" - {detail}" if detail else ""
    print(f"{status} {name}{extra}")
    if not ok:
        raise SystemExit(1)


def main() -> None:
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 21021

    sock = socket.create_connection((host, port), timeout=10)
    try:
        challenge = read_frame(sock)["challenge"]
        uuid = "clockblock-test-client"
        send_frame(
            sock,
            {
                "cmd": "client",
                "arg": {
                    "uuid": uuid,
                    "sig": sign_challenge(uuid, challenge),
                    "version": "1.2.3",
                },
            },
        )
        send_frame(sock, {"cmd": "get_groups"})
        pushed = collect_push(sock, {"all_groups", "common_tags"})
        groups = pushed.get("all_groups") or []
        common_tags = pushed.get("common_tags") or []
        _check("get_groups all_groups", bool(groups), f"count={len(groups)}")
        _check("get_groups common_tags", bool(common_tags), f"count={len(common_tags)}")

        static_reply = send_await(sock, "get_group", "static", reqid=101)
        static_tags = static_reply.get("group_info") or []
        _check("get_group static", bool(static_tags), f"count={len(static_tags)}")

        common_reply = send_await(sock, "get_group", "common", reqid=102)
        common_group = common_reply.get("group_info") or []
        _check("get_group common", bool(common_group), f"count={len(common_group)}")

        sampled = send_await(sock, "get_value", "datetime.world.b", reqid=201)
        sampled_value = sampled.get("tag_value") or {}
        _check(
            "get_value datetime.world.b addable",
            sampled_value.get("is_error") is False and bool(sampled_value.get("label")),
            f"is_error={sampled_value.get('is_error')} label={sampled_value.get('label')!r}",
        )
        print(json.dumps(sampled_value, indent=2))

        unknown = send_await(sock, "get_value", "not.a.real.tag", reqid=202)
        unknown_value = unknown.get("tag_value") or {}
        _check(
            "get_value unknown is_error",
            unknown_value.get("is_error") is True,
            f"is_error={unknown_value.get('is_error')}",
        )

        price_search = send_await(sock, "search", "price", reqid=301)
        price_tags = price_search.get("group_info") or []
        _check("search price", any("price" in tag.lower() for tag in price_tags), f"count={len(price_tags)}")

        exclude_search = send_await(sock, "search", "btc -XRP", reqid=302)
        exclude_tags = exclude_search.get("group_info") or []
        _check(
            "search btc -XRP",
            bool(exclude_tags) and not any("xrp" in tag.lower() for tag in exclude_tags),
            f"count={len(exclude_tags)}",
        )

        static_html = send_await(sock, "get_html", "static.sell.USD", reqid=401)
        static_tag_html = static_html.get("tag_html") or ""
        _check(
            "get_html static.sell.USD",
            "be-preview" in static_tag_html and "SELL" in static_tag_html,
            f"len={len(static_tag_html)}",
        )

        price_html = send_await(sock, "get_html", "cm.markets.price", reqid=402)
        price_tag_html = price_html.get("tag_html") or ""
        _check(
            "get_html cm.markets.price",
            "be-preview" in price_tag_html and "Market price of Bitcoin" in price_tag_html,
            f"len={len(price_tag_html)}",
        )

        unknown_html = send_await(sock, "get_html", "not.a.real.tag", reqid=403)
        unknown_tag_html = unknown_html.get("tag_html") or ""
        _check(
            "get_html unknown tag",
            bool(unknown_tag_html) and "be-preview" in unknown_tag_html,
            f"len={len(unknown_tag_html)}",
        )
    finally:
        sock.close()


if __name__ == "__main__":
    main()
