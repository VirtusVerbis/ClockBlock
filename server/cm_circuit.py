from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from enum import StrEnum


class CircuitState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class CmCircuitConfig:
    failure_threshold: int = 3
    cooldown_seconds: float = 900.0
    max_cooldown_seconds: float = 14400.0
    max_attempts_per_hour: int = 30
    min_interval_seconds: float = 60.0


@dataclass
class CmCircuitBreaker:
    config: CmCircuitConfig = field(default_factory=CmCircuitConfig)
    state: CircuitState = CircuitState.CLOSED
    consecutive_failures: int = 0
    open_until: float | None = None
    current_cooldown_seconds: float = 0.0
    last_attempt_at: float | None = None
    _attempt_times: deque[float] = field(default_factory=deque)

    def _prune_attempts(self, now: float) -> None:
        cutoff = now - 3600.0
        while self._attempt_times and self._attempt_times[0] < cutoff:
            self._attempt_times.popleft()

    def _rate_cap_reached(self, now: float) -> bool:
        self._prune_attempts(now)
        return len(self._attempt_times) >= self.config.max_attempts_per_hour

    def _min_interval_blocked(self, now: float) -> bool:
        if self.last_attempt_at is None:
            return False
        return (now - self.last_attempt_at) < self.config.min_interval_seconds

    def allow_request(self, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        if self.state == CircuitState.OPEN:
            if self.open_until is not None and now >= self.open_until:
                self.state = CircuitState.HALF_OPEN
            else:
                return False

        if self._rate_cap_reached(now):
            return False
        if self._min_interval_blocked(now):
            return False
        return True

    def record_attempt(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        self.last_attempt_at = now
        self._attempt_times.append(now)
        self._prune_attempts(now)

    def record_success(self) -> None:
        self.state = CircuitState.CLOSED
        self.consecutive_failures = 0
        self.open_until = None
        self.current_cooldown_seconds = 0.0

    def record_failure(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        self.consecutive_failures += 1

        if self.state == CircuitState.HALF_OPEN:
            self._open_circuit(now)
            return

        if self.consecutive_failures >= self.config.failure_threshold:
            self._open_circuit(now)

    def _open_circuit(self, now: float) -> None:
        if self.current_cooldown_seconds <= 0:
            self.current_cooldown_seconds = self.config.cooldown_seconds
        else:
            self.current_cooldown_seconds = min(
                self.current_cooldown_seconds * 2,
                self.config.max_cooldown_seconds,
            )
        self.state = CircuitState.OPEN
        self.open_until = now + self.current_cooldown_seconds

    def status(self) -> dict[str, float | str | None]:
        return {
            "state": self.state.value,
            "open_until": self.open_until,
            "consecutive_failures": float(self.consecutive_failures),
            "attempts_last_hour": float(len(self._attempt_times)),
        }
