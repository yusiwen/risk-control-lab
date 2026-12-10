"""As-of features: every feature is a function of (subject, as-of instant).

The contract is not "store features", it is "answer what this value was at a past instant,
and keep answering the same thing after the underlying data changes". Two implementations
exist on purpose:

  * `SqliteFeatureStore` — the offline path. Append-only observations, one row per
    observation, so a past answer is reproducible from the table alone.
  * `InMemoryFeatureStore` — the online path. Preloaded, one dictionary lookup per field,
    which is the only shape that fits a 40 ms budget.

They are two implementations of one definition, and `consistency_check` compares them on a
grid of instants. An online/offline skew is invisible until it has already cost a quarter,
so the comparison is part of the base rather than a later nice-to-have.

Values are stored as JSON, so `None`, `0`, `False` and `""` stay distinguishable — the
distinction between "the value is zero" and "we never observed this" is a feature, not a
nuisance, and collapsing it is how a default value becomes a silent policy change.
"""
from __future__ import annotations

import bisect
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Mapping, Protocol, Sequence

from .events import parse_time

__all__ = [
    "MISSING",
    "Missing",
    "FeatureStore",
    "SqliteFeatureStore",
    "InMemoryFeatureStore",
    "ConsistencyReport",
    "consistency_check",
]


class Missing:
    """Sentinel for "no observation at or before this instant". Distinct from None."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "<missing>"

    def __bool__(self) -> bool:
        return False


MISSING = Missing()


class FeatureStore(Protocol):
    def put(self, subject: str, name: str, observed_at: datetime | str, value: Any) -> None: ...
    def get(self, subject: str, name: str, as_of: datetime | str) -> Any: ...
    def snapshot(self, subject: str, names: Sequence[str], as_of: datetime | str) -> dict[str, Any]: ...


def _key(value: Any) -> str:
    return json.dumps(value, sort_keys=True)


class SqliteFeatureStore:
    """Append-only observations, answering as of an instant."""

    def __init__(self, path: str = ":memory:") -> None:
        self._db = sqlite3.connect(path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS observation ("
            " subject TEXT NOT NULL, name TEXT NOT NULL, observed_at TEXT NOT NULL,"
            " value TEXT NOT NULL, PRIMARY KEY (subject, name, observed_at))"
        )
        self._db.commit()

    def put(self, subject: str, name: str, observed_at: datetime | str, value: Any) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO observation VALUES (?,?,?,?)",
            (subject, name, parse_time(observed_at).isoformat(), _key(value)),
        )
        self._db.commit()

    def get(self, subject: str, name: str, as_of: datetime | str) -> Any:
        row = self._db.execute(
            "SELECT value FROM observation WHERE subject=? AND name=? AND observed_at<=?"
            " ORDER BY observed_at DESC LIMIT 1",
            (subject, name, parse_time(as_of).isoformat()),
        ).fetchone()
        return MISSING if row is None else json.loads(row[0])

    def snapshot(self, subject: str, names: Sequence[str], as_of: datetime | str) -> dict[str, Any]:
        return {name: self.get(subject, name, as_of) for name in names}

    def observations(self, subject: str, name: str) -> list[tuple[str, Any]]:
        rows = self._db.execute(
            "SELECT observed_at, value FROM observation WHERE subject=? AND name=? ORDER BY observed_at",
            (subject, name),
        ).fetchall()
        return [(t, json.loads(v)) for t, v in rows]


class InMemoryFeatureStore:
    """The online path: preloaded series, one bisect per field."""

    def __init__(self) -> None:
        self._series: dict[tuple[str, str], list[tuple[str, Any]]] = {}

    def put(self, subject: str, name: str, observed_at: datetime | str, value: Any) -> None:
        series = self._series.setdefault((subject, name), [])
        key = parse_time(observed_at).isoformat()
        index = bisect.bisect_left([t for t, _ in series], key)
        if index < len(series) and series[index][0] == key:
            series[index] = (key, value)
        else:
            series.insert(index, (key, value))

    def get(self, subject: str, name: str, as_of: datetime | str) -> Any:
        series = self._series.get((subject, name))
        if not series:
            return MISSING
        index = bisect.bisect_right([t for t, _ in series], parse_time(as_of).isoformat())
        return series[index - 1][1] if index else MISSING

    def snapshot(self, subject: str, names: Sequence[str], as_of: datetime | str) -> dict[str, Any]:
        return {name: self.get(subject, name, as_of) for name in names}

    @classmethod
    def from_store(cls, offline: SqliteFeatureStore, subjects: Iterable[str], names: Iterable[str]) -> "InMemoryFeatureStore":
        """Build the online copy from the offline table — the same source, one load."""
        online = cls()
        for subject in subjects:
            for name in names:
                for observed_at, value in offline.observations(subject, name):
                    online.put(subject, name, observed_at, value)
        return online


@dataclass(frozen=True)
class ConsistencyReport:
    comparisons: int
    mismatches: tuple[tuple[str, str, str, Any, Any], ...]

    @property
    def ok(self) -> bool:
        return not self.mismatches

    def __str__(self) -> str:
        if self.ok:
            return f"online and offline agree on {self.comparisons} as-of reads"
        lines = [f"{len(self.mismatches)} of {self.comparisons} as-of reads disagree"]
        for subject, name, as_of, offline, online in self.mismatches[:10]:
            lines.append(f"  {subject}/{name} @ {as_of}: offline={offline!r} online={online!r}")
        return "\n".join(lines)


def consistency_check(
    offline: FeatureStore,
    online: FeatureStore,
    *,
    subjects: Iterable[str],
    names: Sequence[str],
    as_ofs: Iterable[datetime | str],
) -> ConsistencyReport:
    """Compare both implementations on a grid; any disagreement is a defect in the base."""
    mismatches: list[tuple[str, str, str, Any, Any]] = []
    comparisons = 0
    for subject in subjects:
        for as_of in as_ofs:
            stamp = parse_time(as_of).isoformat()
            for name in names:
                comparisons += 1
                left, right = offline.get(subject, name, stamp), online.get(subject, name, stamp)
                if left is MISSING and right is MISSING:
                    continue
                if left != right or (left is MISSING) != (right is MISSING):
                    mismatches.append((subject, name, stamp, left, right))
    return ConsistencyReport(comparisons=comparisons, mismatches=tuple(mismatches))
