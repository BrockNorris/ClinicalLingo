"""Retry with backoff and circuit breakers for the two external dependencies
(the web tool and the local Ollama server).

Retry is for transient faults only (timeouts, dropped connections, HTTP 429/5xx): the same
call may succeed a moment later. Everything else (4xx, bad input, parse errors) is not
retried, because repeating it cannot help.

A circuit breaker counts consecutive failures of one dependency. After `fail_max` it opens
and callers skip the dependency for `reset_s` seconds instead of waiting on it again; then
calls are allowed again (half-open) and the next recorded outcome closes the breaker or re-opens
it with a fresh timer. Half-open does not limit itself to a single caller; the UI server already
runs one model call at a time, so in practice one trial call decides.
Breakers are per process, so they matter for the long-lived UI server; a one-shot CLI run
starts with every breaker closed.
"""
from __future__ import annotations

import logging
import random
import threading
import time
from typing import Callable, TypeVar

import requests

log = logging.getLogger("clinicallingo.reliability")
T = TypeVar("T")

RETRY_ATTEMPTS = 3        # total tries
RETRY_BASE_S = 0.5        # waits 0.5 s, 1 s (plus up to 25% jitter)
BREAKER_FAIL_MAX = 3
BREAKER_RESET_S = 60.0


def is_transient(exc: BaseException) -> bool:
    if isinstance(exc, (requests.Timeout, requests.ConnectionError, TimeoutError)):
        return True
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    return False


def retry(fn: Callable[[], T], attempts: int = RETRY_ATTEMPTS, base_s: float = RETRY_BASE_S,
          transient: Callable[[BaseException], bool] = is_transient,
          sleep: Callable[[float], None] | None = None, what: str = "call") -> T:
    for i in range(attempts):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - classified just below
            if i == attempts - 1 or not transient(e):
                raise
            wait = base_s * (2 ** i) * (1 + random.random() * 0.25)
            log.warning("%s failed (%s: %s); retry %d/%d in %.1fs", what, type(e).__name__, e, i + 1, attempts - 1, wait)
            (sleep or time.sleep)(wait)
    raise AssertionError("unreachable")


class CircuitBreaker:
    def __init__(self, name: str, fail_max: int = BREAKER_FAIL_MAX, reset_s: float = BREAKER_RESET_S,
                 clock: Callable[[], float] = time.monotonic):
        self.name, self.fail_max, self.reset_s = name, fail_max, reset_s
        self._clock = clock
        self._lock = threading.Lock()
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def state(self) -> str:
        with self._lock:
            if self._opened_at is None:
                return "closed"
            return "half_open" if self._clock() - self._opened_at >= self.reset_s else "open"

    def allow(self) -> bool:
        """False while open. In half-open callers may try; the next record_* call decides what happens next."""
        return self.state != "open"

    def record_success(self) -> None:
        with self._lock:
            self._failures, self._opened_at = 0, None

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self.fail_max:
                if self._opened_at is None:
                    log.warning("circuit breaker '%s' opened after %d consecutive failures", self.name, self._failures)
                self._opened_at = self._clock()

    def snapshot(self) -> dict:
        return {"name": self.name, "state": self.state, "failures": self._failures}


_breakers: dict[str, CircuitBreaker] = {}
_registry_lock = threading.Lock()


def breaker(name: str) -> CircuitBreaker:
    """Process-wide breaker by name ("web_tool", "ollama")."""
    with _registry_lock:
        if name not in _breakers:
            _breakers[name] = CircuitBreaker(name)
        return _breakers[name]
