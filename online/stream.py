"""D3 replayed as an ordered event stream, with the instant the export does not have.

Three properties of this data shape everything downstream, and each one is a finding rather than a
convenience:

1. **The export has no entity key.** Thirty-one columns: `Time`, twenty-eight PCA components, `Amount`,
   `Class`. There is no card, no merchant, no device. So per-card velocity — the first feature anyone
   would ask for on a 40 ms surface — is not computable here at all. What is left is portfolio-level
   velocity, which is a real feature and a weaker one.
2. **`Time` is integer seconds**, and 284,807 transactions share 172,792 of them, so ~30% of events
   collide with another event on the same timestamp. An as-of store keyed on
   `(subject, name, instant)` cannot hold two observations of one feature at one instant; the second
   overwrites the first. The ordering inside a second is reconstructed deterministically from row
   order, and that reconstruction is declared here rather than discovered later.
3. **The base answers as-of `<=`.** A decision taken at instant t therefore sees any observation
   written at t. The velocity pass writes each aggregate with an *effective* instant of t + 1 µs, one
   microsecond after the event that produced it, so the decision at t reads what was true before t and
   a replay at t reads exactly the same thing. Without that offset the decision leaks its own
   transaction into its own features, and replay then disagrees with production while looking correct.
"""
from __future__ import annotations

from array import array
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

__all__ = ["Transactions", "load", "instants_for", "ATTRIBUTES"]

BASE_TIME = datetime(2013, 9, 1, tzinfo=timezone.utc)
TICK = timedelta(microseconds=2)      # unique, monotonic, and smaller than any real gap
EFFECTIVE_LAG = timedelta(microseconds=1)

ATTRIBUTES = ("Time",) + tuple(f"V{i}" for i in range(1, 29)) + ("Amount", "Class")


@dataclass
class Transactions:
    """Column-oriented transactions. 284,807 rows as objects would cost more than the data."""

    seconds: array           # from the export, integer seconds
    amount: array
    fraud: array
    components: list[array]  # V1..V28, aligned with the rows
    rows: int = 0

    def __len__(self) -> int:
        return self.rows

    def vector(self, row: int) -> tuple[float, ...]:
        return tuple(component[row] for component in self.components)


def load(path: str | Path, limit: int | None = None) -> Transactions:
    """Parse the OpenML ARFF file. `@data` is the boundary; the rest is declarations."""
    seconds = array("d")
    amount = array("d")
    fraud = array("i")
    components = [array("d") for _ in range(28)]
    rows = 0
    seen_data = False
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not seen_data:
                if line.startswith("@data"):
                    seen_data = True
                continue
            stripped = line.strip()
            if not stripped:
                continue
            fields = stripped.split(",")
            if len(fields) != 31:
                raise ValueError(f"row {rows} has {len(fields)} fields, expected 31")
            seconds.append(float(fields[0]))
            for index in range(28):
                components[index].append(float(fields[1 + index]))
            amount.append(float(fields[29]))
            fraud.append(1 if fields[30].strip().strip("'\"") == "1" else 0)
            rows += 1
            if limit is not None and rows >= limit:
                break
    if not seen_data:
        raise ValueError(f"{path} has no @data section")
    return Transactions(seconds=seconds, amount=amount, fraud=fraud, components=components, rows=rows)


def instants_for(transactions: Transactions) -> list[datetime]:
    """One strictly increasing instant per row.

    `Time` is whole seconds, so the sub-second order is reconstructed from row order — D3's rows are in
    file order, which the dataset documentation states is chronological. A duplicate instant is a hard
    error rather than something to sort out later, because a store keyed on the instant would silently
    keep the last write.
    """
    out: list[datetime] = []
    previous: datetime | None = None
    for row in range(transactions.rows):
        instant = BASE_TIME + timedelta(seconds=float(transactions.seconds[row])) + TICK * row
        if previous is not None and instant <= previous:
            raise ValueError(f"row {row} does not advance the clock: {instant} <= {previous}")
        out.append(instant)
        previous = instant
    return out
