"""A regression test for the defect the in-flight surface found.

`InMemoryFeatureStore.get` used to rebuild its list of timestamps on every call, so a lookup cost time
proportional to the series length instead of logarithmic in it. Nothing noticed for two surfaces: the
review surface reads series of a few hundred observations and the batch surface reads monthly, so the
defect cost microseconds. At 284,807 observations it cost 17.7 ms per four-name read against a 40 ms
budget.

The test below does not assert an absolute duration, because a loaded machine would fail it for the
wrong reason. It asserts the *shape*: a read against a series four times as long must not cost four
times as much. The lengths are 4,000 and 16,000 because at 1,000 the fixed overhead of the call itself
— roughly 15 µs — hides the linear term, and the test then passes against the defect it exists to
catch. Measured medians on the author's machine: 3 µs at both lengths after the fix, 195 µs and 943 µs
before it.
"""
from __future__ import annotations

import statistics
import time
import unittest
from datetime import datetime, timedelta, timezone

from rcf.features import InMemoryFeatureStore

BASE = datetime(2013, 9, 1, tzinfo=timezone.utc)


def build(length: int) -> tuple[InMemoryFeatureStore, datetime]:
    store = InMemoryFeatureStore()
    for index in range(length):
        store.put("portfolio", "count", BASE + timedelta(microseconds=index), float(index))
    return store, BASE + timedelta(microseconds=length)


def median_read_ms(store: InMemoryFeatureStore, as_of: datetime, repeats: int = 200) -> float:
    samples = []
    for _ in range(repeats):
        started = time.perf_counter()
        store.get("portfolio", "count", as_of)
        samples.append((time.perf_counter() - started) * 1000.0)
    return statistics.median(samples)


class LookupShape(unittest.TestCase):
    def test_a_read_does_not_scale_with_the_length_of_the_series(self):
        short_store, short_as_of = build(4000)
        long_store, long_as_of = build(16000)
        short = median_read_ms(short_store, short_as_of)
        long = median_read_ms(long_store, long_as_of)
        ratio = long / short if short else float("inf")
        self.assertLess(
            ratio, 2.5,
            f"a four-times-longer series cost {ratio:.1f}x per read ({short * 1000:.1f} us -> "
            f"{long * 1000:.1f} us): the lookup is scanning the series again",
        )

    def test_a_read_still_returns_the_last_observation_at_or_before_the_instant(self):
        store, as_of = build(50)
        self.assertEqual(store.get("portfolio", "count", as_of), 49.0)
        self.assertEqual(store.get("portfolio", "count", BASE), 0.0)
        self.assertEqual(store.get("portfolio", "count", BASE - timedelta(seconds=1)).__repr__(),
                         "<missing>")

    def test_writing_at_an_existing_instant_replaces_the_value(self):
        store, as_of = build(10)
        store.put("portfolio", "count", as_of - timedelta(microseconds=1), 999.0)
        self.assertEqual(store.get("portfolio", "count", as_of), 999.0)
        self.assertEqual(len(store.observations("portfolio", "count")), 10)


if __name__ == "__main__":
    unittest.main()
