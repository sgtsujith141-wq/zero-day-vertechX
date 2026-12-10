"""Clocks for the time service.

Operational code uses SystemClock: the time service's OWN host clock. Callers can
never supply the time. ControlledClock is test-only and is reachable only by
constructing the app in-process via create_app(clock=...); no env var, CLI flag
or HTTP route selects it.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Protocol


class Clock(Protocol):
    def now(self) -> float: ...


class SystemClock:
    def now(self) -> float:
        return time.time()


class ControlledClock:  # TEST ONLY
    def __init__(self, start: float):
        self._t = float(start)

    def now(self) -> float:
        return self._t

    def set(self, t: float) -> None:
        self._t = float(t)

    def advance(self, seconds: float) -> None:
        self._t += seconds


def parse_utc(ts: str) -> float:
    if not ts.endswith("Z"):
        raise ValueError("timestamp must be UTC with Z suffix")
    return datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()


def fmt_utc(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
