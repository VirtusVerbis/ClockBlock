from __future__ import annotations

import os
from dataclasses import dataclass


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    host: str = "0.0.0.0"
    port: int = 21021
    min_version: tuple[int, int, int] = (0, 1, 1)
    log_level: str = "INFO"
    display_log: bool = True
    color_log: bool = True

    # Firmware-baked client auth key (same on every device). Used to verify handshakes.
    backend_auth_key_hex: str = (
        "29b4c14c063d99fe9843eeae7619d2e78906062881c7bbea1befaa866d8ee234"
    )

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            host=os.getenv("BLOCKCLOCK_HOST", "0.0.0.0"),
            port=int(os.getenv("BLOCKCLOCK_PORT", "21021")),
            log_level=os.getenv("BLOCKCLOCK_LOG_LEVEL", "INFO"),
            display_log=_env_bool("BLOCKCLOCK_DISPLAY_LOG", True),
            color_log=_env_bool("BLOCKCLOCK_COLOR_LOG", True),
        )


settings = Settings.from_env()
