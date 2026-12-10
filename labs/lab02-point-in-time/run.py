#!/usr/bin/env python3
"""Ask the same as-of question three times, and compare the two implementations."""
from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from rcf.events import parse_time  # noqa: E402
from rcf.features import (  # noqa: E402
    MISSING,
    InMemoryFeatureStore,
    SqliteFeatureStore,
    consistency_check,
)

T0 = parse_time("2026-03-01T00:00:00Z")


def show(value) -> str:
    return "MISSING" if value is MISSING else repr(value)


def main() -> int:
    offline = SqliteFeatureStore(":memory:")
    offline.put("customer-7", "delinq_90d", T0, 0)
    offline.put("customer-7", "delinq_90d", T0 + timedelta(days=30), 2)
    offline.put("customer-7", "segment", T0, None)

    questions = [T0 - timedelta(days=1), T0, T0 + timedelta(days=15), T0 + timedelta(days=30)]
    print("customer-7, delinq_90d, answered at different application instants:")
    for as_of in questions:
        print(f"  {as_of.date()}  ->  {show(offline.get('customer-7', 'delinq_90d', as_of))}")

    print("\nThe same questions again, as if asked the next day about the same applications:")
    for as_of in questions:
        print(f"  {as_of.date()}  ->  {show(offline.get('customer-7', 'delinq_90d', as_of))}")

    print("\nsegment holds None; a field never observed is MISSING. The two stay distinguishable:")
    print("  segment        ->", show(offline.get("customer-7", "segment", T0)))
    print("  never_observed ->", show(offline.get("customer-7", "never_observed", T0)))

    online = InMemoryFeatureStore.from_store(offline, ["customer-7"], ["delinq_90d", "segment"])
    report = consistency_check(
        offline, online, subjects=["customer-7"], names=["delinq_90d", "segment"], as_ofs=questions
    )
    print("\nOnline versus offline:", report)

    print("\nNow a deliberately skewed online copy, missing one observation:")
    skewed = InMemoryFeatureStore()
    skewed.put("customer-7", "delinq_90d", T0, 0)
    broken = consistency_check(
        offline, skewed, subjects=["customer-7"], names=["delinq_90d"], as_ofs=questions
    )
    print(broken)
    return 0 if report.ok and not broken.ok else 1


if __name__ == "__main__":
    sys.exit(main())
