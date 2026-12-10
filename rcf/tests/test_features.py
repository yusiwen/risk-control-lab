"""As-of semantics: the answer for a past instant must not change when data is added later."""
import unittest
from datetime import timedelta

from rcf.events import Event, parse_time
from rcf.features import (
    MISSING,
    InMemoryFeatureStore,
    SqliteFeatureStore,
    consistency_check,
)

T0 = parse_time("2026-01-01T00:00:00Z")


def filled_store():
    store = SqliteFeatureStore()
    store.put("a", "velocity_6h", T0, 1.0)
    store.put("a", "velocity_6h", T0 + timedelta(hours=5), 4.0)
    store.put("a", "country", T0, "PT")
    store.put("a", "segment", T0, None)
    return store


class AsOf(unittest.TestCase):
    def test_before_the_first_observation_is_missing_not_none(self):
        store = filled_store()
        self.assertIs(store.get("a", "velocity_6h", T0 - timedelta(seconds=1)), MISSING)

    def test_none_is_a_value_and_missing_is_not(self):
        store = filled_store()
        self.assertIsNone(store.get("a", "segment", T0))
        self.assertIs(store.get("a", "nothing", T0), MISSING)

    def test_latest_observation_at_or_before_the_instant(self):
        store = filled_store()
        self.assertEqual(store.get("a", "velocity_6h", T0 + timedelta(hours=4)), 1.0)
        self.assertEqual(store.get("a", "velocity_6h", T0 + timedelta(hours=5)), 4.0)

    def test_snapshot_is_the_same_question_asked_once(self):
        store = filled_store()
        snap = store.snapshot("a", ["velocity_6h", "country", "nothing"], T0)
        self.assertEqual(snap["velocity_6h"], 1.0)
        self.assertEqual(snap["country"], "PT")
        self.assertIs(snap["nothing"], MISSING)

    def test_append_only_does_not_rewrite_past_answers(self):
        store = filled_store()
        before = store.get("a", "velocity_6h", T0 + timedelta(hours=1))
        store.put("a", "velocity_6h", T0 + timedelta(hours=2), 99.0)
        after = store.get("a", "velocity_6h", T0 + timedelta(hours=1))
        self.assertEqual(before, after)


class OnlineOfflineAgreement(unittest.TestCase):
    def test_online_copy_built_from_offline_agrees_everywhere(self):
        offline = filled_store()
        names = ["velocity_6h", "country", "segment"]
        online = InMemoryFeatureStore.from_store(offline, ["a"], names)
        grid = [T0 - timedelta(hours=1), T0, T0 + timedelta(hours=3), T0 + timedelta(hours=5)]
        report = consistency_check(offline, online, subjects=["a"], names=names, as_ofs=grid)
        self.assertTrue(report.ok, str(report))
        self.assertEqual(report.comparisons, len(names) * len(grid))

    def test_a_skewed_copy_is_reported(self):
        offline = filled_store()
        online = InMemoryFeatureStore()
        online.put("a", "country", T0, "PT")
        report = consistency_check(
            offline, online, subjects=["a"], names=["velocity_6h"], as_ofs=[T0 + timedelta(hours=1)]
        )
        self.assertFalse(report.ok)
        self.assertEqual(len(report.mismatches), 1)


if __name__ == "__main__":
    unittest.main()
