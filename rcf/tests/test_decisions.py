"""Replay: the same event, the same instant, the same store, the same answer."""
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from rcf.decisions import Decision, DecisionLog, feature_digest, replay
from rcf.events import Event, parse_time
from rcf.features import MISSING, SqliteFeatureStore

T0 = parse_time("2026-01-01T00:00:00Z")


def policy(event, features):
    raw = features.get("velocity_6h")
    score = 0.0 if raw is MISSING else float(raw)
    return ("block" if score >= 3 else "allow", score)


def fixture(velocity=1.0):
    store = SqliteFeatureStore()
    store.put("a", "velocity_6h", T0, velocity)
    decided_at = T0 + timedelta(hours=1)
    event = Event("e1", decided_at, "a", 10.0, "usd", "card")
    snapshot = store.snapshot("a", ["velocity_6h"], decided_at)
    outcome, score = policy(event, snapshot)
    log = DecisionLog(
        [Decision("d1", "e1", outcome, score, ("velocity_6h",), feature_digest(snapshot), "policy@1", decided_at)]
    )
    return store, {"e1": event}, log, decided_at


class Replay(unittest.TestCase):
    def test_clean_replay_matches(self):
        store, events, log, _ = fixture()
        report = replay(events=events, store=store, policy=policy, log=log, features_for=["velocity_6h"])
        self.assertTrue(report.ok, str(report))
        self.assertEqual(report.matched, 1)

    def test_replay_is_repeatable(self):
        store, events, log, _ = fixture()
        for _ in range(3):
            self.assertTrue(replay(events=events, store=store, policy=policy, log=log, features_for=["velocity_6h"]).ok)

    def test_backdated_observation_breaks_replay(self):
        store, events, log, _ = fixture()
        store.put("a", "velocity_6h", T0 + timedelta(minutes=30), 9.0)
        report = replay(events=events, store=store, policy=policy, log=log, features_for=["velocity_6h"])
        self.assertFalse(report.ok)
        self.assertIn("features differ", str(report))

    def test_changed_policy_breaks_replay(self):
        store, events, log, _ = fixture()
        def stricter(event, features):
            return ("block", 9.0)
        report = replay(events=events, store=store, policy=stricter, log=log, features_for=["velocity_6h"])
        self.assertFalse(report.ok)
        self.assertIn("outcome", str(report))

    def test_missing_event_is_reported_not_crashed(self):
        store, events, log, _ = fixture()
        report = replay(events={}, store=store, policy=policy, log=log, features_for=["velocity_6h"])
        self.assertFalse(report.ok)
        self.assertIn("not in the replay set", str(report))


class Log(unittest.TestCase):
    def test_jsonl_roundtrip(self):
        _, _, log, _ = fixture()
        with tempfile.TemporaryDirectory() as scratch:
            path = log.write(Path(scratch) / "decisions.jsonl")
            back = DecisionLog.read(path)
        self.assertEqual(len(back), len(log))
        self.assertEqual(list(back)[0].to_record(), list(log)[0].to_record())

    def test_digest_separates_missing_from_none(self):
        self.assertNotEqual(feature_digest({"x": MISSING}), feature_digest({"x": None}))

    def test_decision_requires_a_policy_version(self):
        with self.assertRaises(ValueError):
            Decision("d1", "e1", "allow", 0.0, (), "digest", "", T0)


if __name__ == "__main__":
    unittest.main()
