"""Portfolio velocity, computed incrementally and written one microsecond into the future.

The feature class here is the "near-line" one: derived from the stream itself, maintained as counters,
and answered by a point lookup rather than a scan. Two windows (60 s and 300 s) over count and amount,
which is the cheapest thing that still behaves like a velocity feature.

The write is deliberately late by a microsecond. The base answers `as-of <= instant`, so an
observation written *at* the instant of the transaction that produced it is visible to the decision
taken at that same instant — the transaction would leak into its own feature, and replay would then
disagree with production while both looked right. Writing it effective at t + 1 µs means:

  * the decision at t reads the aggregate through t-1,
  * the next decision at t' > t reads the aggregate through t,
  * a replay at t reads exactly what the online path read.

`observe()` therefore returns nothing and takes the instants explicitly: the caller owns the clock, and
this module owns the arithmetic.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime

from rcf.features import FeatureStore

__all__ = ["NAMES", "WINDOWS", "Velocity", "features_from", "MISSING_FILL"]

# name -> window in seconds
WINDOWS = {"count_1m": 60, "amount_1m": 60, "count_5m": 300, "amount_5m": 300}
NAMES = tuple(WINDOWS)

# What a degraded path substitutes when the store cannot answer. Zero is a lie with a known direction:
# it says "no unusual velocity", which under-scores risk rather than over-scoring it, and the funnel
# compensates by raising its threshold and marking the decision degraded.
MISSING_FILL = 0.0


class Velocity:
    """Maintains the two windows and writes their aggregates into the store as observations."""

    def __init__(self, store: FeatureStore, subject: str) -> None:
        self._store = store
        self._subject = subject
        self._window_1m: deque[tuple[float, float]] = deque()
        self._window_5m: deque[tuple[float, float]] = deque()
        self._sum_1m = 0.0
        self._sum_5m = 0.0

    def _evict(self, seconds: float) -> None:
        while self._window_1m and self._window_1m[0][0] < seconds - 60:
            _, value = self._window_1m.popleft()
            self._sum_1m -= value
        while self._window_5m and self._window_5m[0][0] < seconds - 300:
            _, value = self._window_5m.popleft()
            self._sum_5m -= value

    def observe(self, seconds: float, amount: float, effective: datetime) -> dict[str, float]:
        """Fold one transaction in and publish the resulting aggregates as of `effective`."""
        self._window_1m.append((seconds, amount))
        self._window_5m.append((seconds, amount))
        self._sum_1m += amount
        self._sum_5m += amount
        self._evict(seconds)
        values = {
            "count_1m": float(len(self._window_1m)),
            "amount_1m": round(self._sum_1m, 4),
            "count_5m": float(len(self._window_5m)),
            "amount_5m": round(self._sum_5m, 4),
        }
        for name, value in values.items():
            self._store.put(self._subject, name, effective, value)
        return values

    def warm(self, seconds: float, amount: float) -> None:
        """Advance the windows without publishing, for the period before decisions start."""
        self._window_1m.append((seconds, amount))
        self._window_5m.append((seconds, amount))
        self._sum_1m += amount
        self._sum_5m += amount
        self._evict(seconds)


def features_from(snapshot: dict) -> dict[str, float]:
    """Replace the store's missing sentinel with the declared fill.

    Collected here rather than inline so the declared direction of the lie is one function with one
    docstring, not four `or 0.0` expressions that each look harmless.
    """
    from rcf.features import MISSING

    return {name: (MISSING_FILL if snapshot.get(name) is MISSING else float(snapshot[name]))
            for name in NAMES}
