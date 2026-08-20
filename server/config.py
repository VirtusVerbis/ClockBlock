from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from urllib.parse import urlparse

from server.cm_circuit import CmCircuitConfig

log = logging.getLogger(__name__)

_DEFAULT_CM_WS_URL = "wss://bitcoin.clarkmoody.com/dashboard/ws"
_DEFAULT_CM_PAGE_URL = "https://bitcoin.clarkmoody.com/dashboard/"


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    return int(value)


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    return float(value)


def _validated_url(name: str, value: str | None, *, scheme: str, default: str) -> str:
    candidate = (value or default).strip()
    parsed = urlparse(candidate)
    if parsed.scheme != scheme or not parsed.netloc:
        log.warning(
            "invalid %s=%r (expected %s://...); using default",
            name,
            candidate,
            scheme,
        )
        return default
    return candidate


@dataclass(frozen=True)
class CmSettings:
    enabled: bool = True
    ws_url: str = _DEFAULT_CM_WS_URL
    page_url: str = _DEFAULT_CM_PAGE_URL
    refresh_seconds: int = 120
    connect_timeout: float = 5.0
    message_timeout: float = 10.0
    total_timeout: float = 15.0
    page_timeout: float = 5.0
    retries: int = 1
    retry_backoff_seconds: float = 2.0
    circuit: CmCircuitConfig = field(default_factory=CmCircuitConfig)


@dataclass(frozen=True)
class Settings:
    host: str = "0.0.0.0"
    port: int = 21021
    min_version: tuple[int, int, int] = (0, 1, 1)
    log_level: str = "INFO"
    display_log: bool = True
    color_log: bool = True
    max_connections: int = 16
    handshake_timeout: float = 30.0
    idle_timeout: float = 120.0
    max_unauth_frames: int = 3
    cm: CmSettings = field(default_factory=CmSettings)

    # Firmware-baked client auth key (same on every device). Used to verify handshakes.
    backend_auth_key_hex: str = (
        "29b4c14c063d99fe9843eeae7619d2e78906062881c7bbea1befaa866d8ee234"
    )

    @classmethod
    def from_env(cls) -> "Settings":
        cm = CmSettings(
            enabled=_env_bool("BLOCKCLOCK_CM_ENABLED", True),
            ws_url=_validated_url(
                "BLOCKCLOCK_CM_WS_URL",
                os.getenv("BLOCKCLOCK_CM_WS_URL"),
                scheme="wss",
                default=_DEFAULT_CM_WS_URL,
            ),
            page_url=_validated_url(
                "BLOCKCLOCK_CM_PAGE_URL",
                os.getenv("BLOCKCLOCK_CM_PAGE_URL"),
                scheme="https",
                default=_DEFAULT_CM_PAGE_URL,
            ),
            refresh_seconds=_env_int("BLOCKCLOCK_CM_REFRESH_SECONDS", 120),
            connect_timeout=_env_float("BLOCKCLOCK_CM_CONNECT_TIMEOUT", 5.0),
            message_timeout=_env_float("BLOCKCLOCK_CM_MESSAGE_TIMEOUT", 10.0),
            total_timeout=_env_float("BLOCKCLOCK_CM_TIMEOUT", 15.0),
            page_timeout=_env_float("BLOCKCLOCK_CM_PAGE_TIMEOUT", 5.0),
            retries=_env_int("BLOCKCLOCK_CM_RETRIES", 1),
            retry_backoff_seconds=_env_float("BLOCKCLOCK_CM_RETRY_BACKOFF_SECONDS", 2.0),
            circuit=CmCircuitConfig(
                failure_threshold=_env_int("BLOCKCLOCK_CM_CIRCUIT_FAILURE_THRESHOLD", 3),
                cooldown_seconds=_env_float("BLOCKCLOCK_CM_CIRCUIT_COOLDOWN_SECONDS", 900.0),
                max_cooldown_seconds=_env_float(
                    "BLOCKCLOCK_CM_CIRCUIT_MAX_COOLDOWN_SECONDS", 14400.0
                ),
                max_attempts_per_hour=_env_int("BLOCKCLOCK_CM_MAX_ATTEMPTS_PER_HOUR", 30),
                min_interval_seconds=_env_float("BLOCKCLOCK_CM_MIN_INTERVAL_SECONDS", 60.0),
            ),
        )
        return cls(
            host=os.getenv("BLOCKCLOCK_HOST", "0.0.0.0"),
            port=int(os.getenv("BLOCKCLOCK_PORT", "21021")),
            log_level=os.getenv("BLOCKCLOCK_LOG_LEVEL", "INFO"),
            display_log=_env_bool("BLOCKCLOCK_DISPLAY_LOG", True),
            color_log=_env_bool("BLOCKCLOCK_COLOR_LOG", True),
            max_connections=_env_int("BLOCKCLOCK_MAX_CONNECTIONS", 16),
            handshake_timeout=_env_float("BLOCKCLOCK_HANDSHAKE_TIMEOUT", 30.0),
            idle_timeout=_env_float("BLOCKCLOCK_IDLE_TIMEOUT", 120.0),
            max_unauth_frames=_env_int("BLOCKCLOCK_MAX_UNAUTH_FRAMES", 3),
            cm=cm,
        )


settings = Settings.from_env()
