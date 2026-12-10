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
    print("客户 customer-7 的 delinq_90d，在不同申请时刻的答案：")
    for as_of in questions:
        print(f"  {as_of.date()}  ->  {show(offline.get('customer-7', 'delinq_90d', as_of))}")

    print("\n同一个问题，问第二遍（模拟第二天再来查同一笔历史申请）：")
    for as_of in questions:
        print(f"  {as_of.date()}  ->  {show(offline.get('customer-7', 'delinq_90d', as_of))}")

    print("\nsegment 的值是 None，从未观测的字段是 MISSING，两者可区分：")
    print("  segment        ->", show(offline.get("customer-7", "segment", T0)))
    print("  never_observed ->", show(offline.get("customer-7", "never_observed", T0)))

    online = InMemoryFeatureStore.from_store(offline, ["customer-7"], ["delinq_90d", "segment"])
    report = consistency_check(
        offline, online, subjects=["customer-7"], names=["delinq_90d", "segment"], as_ofs=questions
    )
    print("\n在线与离线的一致性检查：", report)

    print("\n现在故意做一个漂移的在线副本（漏了一条观测）：")
    skewed = InMemoryFeatureStore()
    skewed.put("customer-7", "delinq_90d", T0, 0)
    broken = consistency_check(
        offline, skewed, subjects=["customer-7"], names=["delinq_90d"], as_ofs=questions
    )
    print(broken)
    return 0 if report.ok and not broken.ok else 1


if __name__ == "__main__":
    sys.exit(main())
