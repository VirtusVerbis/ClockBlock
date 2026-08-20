"""TCP/CBOR client for the Coinkite Block Clock pull backend."""

from __future__ import annotations

import hashlib
import random
import socket
import struct
import time
from typing import Any

import cbor2
from ecdsa import SECP256k1, SigningKey

BACKEND_AUTH_KEY = bytes.fromhex(
    "29b4c14c063d99fe9843eeae7619d2e78906062881c7bbea1befaa866d8ee234"
)
DEFAULT_HOST = "na.blockclockmini.com"
DEFAULT_PORT = 21021


class CoinkiteConnectionError(ConnectionError):
    """Raised when the remote server closes or resets the connection."""

    def __init__(self, message: str, *, phase: str | None = None, item: str | None = None) -> None:
        super().__init__(message)
        self.phase = phase
        self.item = item


class CoinkiteTimeoutError(TimeoutError):
    """Raised when a request does not receive a matching reply in time."""

    def __init__(self, message: str, *, phase: str | None = None, item: str | None = None) -> None:
        super().__init__(message)
        self.phase = phase
        self.item = item


def sign_challenge(uuid_str: str, challenge: bytes) -> bytes:
    digest = hashlib.sha256(
        hashlib.sha256(uuid_str.encode() + b"\n" + challenge).digest()
    ).digest()
    sk = SigningKey.from_string(BACKEND_AUTH_KEY, curve=SECP256k1)
    return sk.sign_digest(
        digest,
        sigencode=lambda r, s, order: r.to_bytes(32, "big") + s.to_bytes(32, "big"),
    )


def json_safe(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    return value


class CoinkiteClient:
    def __init__(
        self,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        uuid: str = "clockblock-crawler",
        connect_timeout: float = 20.0,
    ) -> None:
        self.host = host
        self.port = port
        self.uuid = uuid
        self.connect_timeout = connect_timeout
        self.sock: socket.socket | None = None
        self._reqid = 1_000_000
        self._phase: str | None = None
        self._item: str | None = None

    @property
    def address(self) -> str:
        return f"{self.host}:{self.port}"

    def connect(self) -> None:
        self.sock = socket.create_connection((self.host, self.port), timeout=self.connect_timeout)
        challenge = self._read_frame()["challenge"]
        self._send(
            {
                "cmd": "client",
                "arg": {
                    "uuid": self.uuid,
                    "sig": sign_challenge(self.uuid, challenge),
                    "version": "1.2.3",
                },
            }
        )

    def close(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def _next_reqid(self) -> int:
        self._reqid += 1
        return self._reqid

    def _send(self, msg: dict[str, Any]) -> None:
        if self.sock is None:
            raise CoinkiteConnectionError("not connected", phase=self._phase, item=self._item)
        body = cbor2.dumps(msg)
        packet = struct.pack(">I", 0xBC000000 | len(body)) + body
        try:
            self.sock.sendall(packet)
        except OSError as exc:
            raise CoinkiteConnectionError(
                f"send failed: {exc}", phase=self._phase, item=self._item
            ) from exc

    def _read_frame(self) -> dict[str, Any]:
        if self.sock is None:
            raise CoinkiteConnectionError("not connected", phase=self._phase, item=self._item)
        try:
            hdr = self._recv_exactly(4)
        except socket.timeout:
            raise
        except CoinkiteConnectionError:
            raise
        except OSError as exc:
            raise CoinkiteConnectionError(
                f"recv failed: {exc}", phase=self._phase, item=self._item
            ) from exc
        if len(hdr) < 4:
            raise CoinkiteConnectionError(
                "connection closed by remote (empty recv)",
                phase=self._phase,
                item=self._item,
            )
        if hdr[0] != 0xBC:
            raise CoinkiteConnectionError(
                f"bad magic byte: 0x{hdr[0]:02x}", phase=self._phase, item=self._item
            )
        length = struct.unpack(">I", hdr)[0] & 0xFFFFFF
        payload = self._recv_exactly(length)
        msg = cbor2.loads(payload)
        if not isinstance(msg, dict):
            raise CoinkiteConnectionError(
                "CBOR payload must be a map", phase=self._phase, item=self._item
            )
        return msg

    def _recv_exactly(self, nbytes: int) -> bytes:
        if self.sock is None:
            raise CoinkiteConnectionError("not connected", phase=self._phase, item=self._item)
        chunks: list[bytes] = []
        remaining = nbytes
        while remaining > 0:
            try:
                chunk = self.sock.recv(remaining)
            except socket.timeout:
                raise
            except OSError as exc:
                raise CoinkiteConnectionError(
                    f"recv failed: {exc}", phase=self._phase, item=self._item
                ) from exc
            if not chunk:
                raise CoinkiteConnectionError(
                    "connection closed by remote (empty recv)",
                    phase=self._phase,
                    item=self._item,
                )
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def send_fire_and_forget(self, cmd: str, arg: Any = None) -> None:
        msg: dict[str, Any] = {"cmd": cmd}
        if arg is not None:
            msg["arg"] = arg
        self._send(msg)

    def send_await(
        self,
        cmd: str,
        arg: Any = None,
        *,
        timeout: float = 10.0,
        phase: str | None = None,
        item: str | None = None,
        match_key: str | None = None,
    ) -> dict[str, Any]:
        prev_phase, prev_item = self._phase, self._item
        if phase is not None:
            self._phase = phase
        if item is not None:
            self._item = item
        reqid = self._next_reqid()
        msg: dict[str, Any] = {"cmd": cmd, "reqid": reqid}
        if arg is not None:
            msg["arg"] = arg
        self._send(msg)
        deadline = time.time() + timeout
        try:
            while time.time() < deadline:
                remaining = max(0.1, deadline - time.time())
                if self.sock is not None:
                    self.sock.settimeout(remaining)
                try:
                    reply = self._read_frame()
                except socket.timeout:
                    continue
                if reply.get("reqid") == reqid:
                    return reply
                if match_key and match_key in reply and reply.get("reqid") in (reqid, 0, None):
                    return reply
            raise CoinkiteTimeoutError(
                f"timed out waiting for reply to {cmd!r}",
                phase=self._phase,
                item=self._item,
            )
        finally:
            self._phase, self._item = prev_phase, prev_item

    def wait_for_push(
        self,
        *,
        keys: set[str],
        timeout: float = 30.0,
        phase: str | None = None,
    ) -> dict[str, Any]:
        prev_phase = self._phase
        if phase is not None:
            self._phase = phase
        collected: dict[str, Any] = {}
        deadline = time.time() + timeout
        try:
            while time.time() < deadline and not keys.issubset(collected):
                remaining = max(0.1, deadline - time.time())
                if self.sock is not None:
                    self.sock.settimeout(remaining)
                try:
                    msg = self._read_frame()
                except socket.timeout:
                    continue
                for key in keys:
                    if key in msg:
                        collected[key] = msg[key]
            return collected
        finally:
            self._phase = prev_phase

    def __enter__(self) -> CoinkiteClient:
        self.connect()
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
