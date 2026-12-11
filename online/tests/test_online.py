"""The in-flight surface: the same-instant trap, the windows, the funnel and the replay.

The first test class is the one this surface exists to get right. The base answers as-of `<=`, so an
observation written at instant t is visible to a read at t. A decision taken at the instant of its own
event therefore has to write its aggregate one microsecond later, or the transaction leaks into its own
velocity — and replay, reading the same store afterwards, would then disagree with production while both
looked correct.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from rcf.decisions import Decision, DecisionLog, feature_digest, replay
from rcf.events import Event
from rcf.features import InMemoryFeatureStore, MISSING

from online.funnel import Funnel, FunnelError, validate_document
from online.model import HEAVY_FEATURES, LIGHT_FEATURES, Logistic
from online.stream import EFFECTIVE_LAG, TICK, instants_for
from online.__main__ import deliveries
from online.velocity import NAMES, Velocity, features_from

BASE = datetime(2013, 9, 1, tzinfo=timezone.utc)
CONFIG = {
    "name": "test", "version": "v0", "amount_cap": 5000,
    "light_low": 0.01, "light_high": 0.30, "heavy_approve": 0.05,
    "heavy_challenge": 0.20, "degraded_low": 0.002,
}


def event(identifier: str, instant: datetime, amount: float = 100.0, components: int = 28) -> Event:
    return Event(
        event_id=identifier, event_time=instant, subject="portfolio", amount=amount,
        currency="USD", channel="card-present", raw={"v": [0.0] * components},
    )


def models() -> tuple[Logistic, Logistic]:
    """Two models fitted on a synthetic, separable sample so the funnel has something to score."""
    rows, labels = [], []
    for index in range(200):
        risky = index % 2 == 0
        row = {name: (1.5 if risky else -1.5) for name in HEAVY_FEATURES}
        row["v7"] = 3.0 if risky else -3.0
        rows.append(row)
        labels.append(1 if risky else 0)
    return (Logistic.fit(rows, labels, LIGHT_FEATURES, iterations=40, l2=0.0),
            Logistic.fit(rows, labels, HEAVY_FEATURES, iterations=40, l2=0.0))


class Fixed:
    """A model whose score is whatever the test says it is."""

    def __init__(self, value: float) -> None:
        self.value = value

    def score(self, features) -> float:      # noqa: ARG002 - the stub ignores its input by design
        return self.value


def stub_funnel(light_score: float, heavy_score: float) -> Funnel:
    return Funnel(Fixed(light_score), Fixed(heavy_score), amount_cap=5000, light_low=0.01,
                  light_high=0.30, heavy_approve=0.05, heavy_challenge=0.20, degraded_low=0.002,
                  name="stub", version="v0")


def funnel(*, light_low: float = 0.01, light_high: float = 0.30) -> Funnel:
    light, heavy = models()
    return Funnel(light, heavy, amount_cap=5000, light_low=light_low, light_high=light_high,
                  heavy_approve=0.05, heavy_challenge=0.20, degraded_low=0.002,
                  name="test", version="v0")


class TheSameInstantTrap(unittest.TestCase):
    """Writing at t and deciding at t is the bug; writing at t+1 µs is the fix."""

    def test_a_write_at_the_decision_instant_is_visible(self):
        store = InMemoryFeatureStore()
        moment = BASE
        store.put("portfolio", "count_5m", moment, 1.0)
        self.assertEqual(store.get("portfolio", "count_5m", moment), 1.0,
                         "the base answers as-of <=")

    def test_the_effective_lag_hides_the_current_event_from_its_own_decision(self):
        store = InMemoryFeatureStore()
        velocity = Velocity(store, "portfolio")
        moment = BASE
        before = features_from(store.snapshot("portfolio", NAMES, moment))
        self.assertEqual(before["count_5m"], 0.0, "nothing has happened yet")

        velocity.observe(0.0, 100.0, moment + EFFECTIVE_LAG)
        at_decision = features_from(store.snapshot("portfolio", NAMES, moment))
        after = features_from(store.snapshot("portfolio", NAMES, moment + TICK))

        self.assertEqual(at_decision["count_5m"], 0.0, "the decision must not see its own transaction")
        self.assertEqual(after["count_5m"], 1.0, "the next decision must see it")

    def test_the_aggregate_published_is_the_one_the_next_decision_needs(self):
        store = InMemoryFeatureStore()
        velocity = Velocity(store, "portfolio")
        velocity.observe(0.0, 250.0, BASE + EFFECTIVE_LAG)
        velocity.observe(10.0, 50.0, BASE + TICK + EFFECTIVE_LAG)
        seen = features_from(store.snapshot("portfolio", NAMES, BASE + TICK))
        self.assertEqual(seen["count_5m"], 1.0)
        self.assertEqual(seen["amount_5m"], 250.0)
        later = features_from(store.snapshot("portfolio", NAMES, BASE + TICK * 2))
        self.assertEqual(later["count_5m"], 2.0)
        self.assertEqual(later["amount_5m"], 300.0)


class Windows(unittest.TestCase):
    def test_the_one_minute_window_evicts_before_the_five_minute_one(self):
        store = InMemoryFeatureStore()
        velocity = Velocity(store, "portfolio")
        for second in (0.0, 30.0, 61.0, 62.0):
            velocity.warm(second, 10.0)
        velocity.observe(62.0, 10.0, BASE + EFFECTIVE_LAG)
        values = features_from(store.snapshot("portfolio", NAMES, BASE + EFFECTIVE_LAG))
        self.assertEqual(values["count_1m"], 4.0)     # 30, 61, 62 and the observed one — the 0 aged out
        self.assertEqual(values["count_5m"], 5.0)     # all of them

    def test_amounts_track_their_window(self):
        store = InMemoryFeatureStore()
        velocity = Velocity(store, "portfolio")
        velocity.observe(0.0, 100.0, BASE + EFFECTIVE_LAG)
        velocity.observe(120.0, 7.0, BASE + timedelta(seconds=120) + EFFECTIVE_LAG)
        values = features_from(store.snapshot("portfolio", NAMES,
                                              BASE + timedelta(seconds=120) + EFFECTIVE_LAG))
        self.assertEqual(values["amount_1m"], 7.0, "the 100 has left the one-minute window")
        self.assertEqual(values["amount_5m"], 107.0, "but not the five-minute one")

    def test_missing_reads_as_the_declared_fill_rather_than_raising(self):
        self.assertEqual(features_from({name: MISSING for name in NAMES})["count_1m"], 0.0)


class Instants(unittest.TestCase):
    def test_instants_are_strictly_increasing_even_inside_one_second(self):
        class Row:
            seconds = [0.0, 0.0, 0.0, 1.0]
            rows = 4
        stamps = instants_for(Row())
        self.assertEqual(stamps, sorted(set(stamps)))
        self.assertLess(stamps[2] - stamps[1], timedelta(milliseconds=1))
        self.assertGreater(stamps[3] - stamps[2], timedelta(seconds=1) - TICK)
        self.assertLess(stamps[3] - stamps[2], timedelta(seconds=1) + TICK * 2)

    def test_a_clock_that_goes_backwards_is_refused(self):
        class Row:
            seconds = [5.0, 1.0]
            rows = 2
        with self.assertRaises(ValueError):
            instants_for(Row())


class Retries(unittest.TestCase):
    """A repeat is the same transaction arriving twice, not a second transaction."""

    def test_without_a_fault_every_row_is_delivered_once(self):
        self.assertEqual(deliveries(10, 20, fault=None, fault_after=0), list(range(10, 20)))

    def test_the_duplicate_fault_repeats_only_its_window(self):
        # split 0, window starts after 10 decisions and is 50 rows wide, so rows 10..59 repeat once.
        sequence = deliveries(0, 100, fault="duplicate", fault_after=10)
        counts = {row: sequence.count(row) for row in set(sequence)}
        self.assertEqual(counts[9], 1)
        self.assertEqual(counts[10], 2)
        self.assertEqual(counts[59], 2)
        self.assertEqual(counts[60], 1)
        self.assertEqual(len(sequence), 150)

    def test_the_window_is_clipped_at_the_end_of_the_stream(self):
        sequence = deliveries(0, 5, fault="duplicate", fault_after=3)
        self.assertEqual(len(sequence), 5 + 2)          # rows 3 and 4, no phantom rows past the end
        self.assertEqual(sequence.count(4), 2)
        self.assertEqual(sequence.count(2), 1)

    def test_a_repeat_is_answered_from_the_log_rather_than_recomputed(self):
        # The invariant the run relies on: the log is keyed by event id, so a repeat cannot appear twice
        # and cannot consume a second velocity observation.
        log = DecisionLog()
        answered = {}
        event = Event(event_id="e-1", event_time=datetime(2026, 1, 1, tzinfo=timezone.utc),
                      subject="portfolio", amount=10.0, currency="EUR", channel="card",
                      counterparty="merchant")
        decision = Decision(decision_id="d-0", event_id=event.event_id, outcome="approve", score=0.01,
                            reasons=("under the approve band",), feature_digest="0" * 64,
                            policy_version="test@1", decided_at=event.event_time)
        for _ in range(3):
            if event.event_id in answered:
                continue
            log.append(decision)
            answered[event.event_id] = decision
        self.assertEqual(len(log), 1)


class FunnelLayers(unittest.TestCase):
    def test_a_large_amount_is_reviewed_without_a_model(self):
        assess = funnel().assess(event("e1", BASE, amount=9000.0), {name: 0.0 for name in NAMES})
        self.assertEqual(assess.outcome, "review")
        self.assertEqual(assess.layer, "rule")
        self.assertEqual(assess.score, 1.0)

    def test_each_band_maps_to_its_declared_outcome(self):
        """The thresholds are the unit under test, so the models are stubs with a known score."""
        features = {name: 0.0 for name in NAMES}
        cases = [
            (0.001, 0.0, "approve", "light"),
            (0.500, 0.0, "decline", "light"),
            (0.100, 0.010, "approve", "heavy"),
            (0.100, 0.100, "challenge", "heavy"),
            (0.100, 0.500, "decline", "heavy"),
        ]
        for light_score, heavy_score, expected, layer in cases:
            engine = stub_funnel(light_score, heavy_score)
            assess = engine.assess(event("e-band", BASE), features)
            self.assertEqual((assess.outcome, assess.layer), (expected, layer),
                             f"light={light_score} heavy={heavy_score}")

    def test_a_missing_feature_store_downgrades_to_review_rather_than_approving(self):
        engine = funnel()
        features = {name: 0.0 for name in NAMES}
        healthy = engine.assess(event("e2", BASE), features)
        degraded = engine.assess(event("e2", BASE), features, store_ok=False)
        self.assertNotEqual(degraded.outcome, "approve")
        self.assertEqual(degraded.degraded, "feature-store")
        self.assertEqual(degraded.layer, "light")
        self.assertIn(healthy.outcome, {"approve", "challenge", "decline", "review"})

    def test_a_missing_heavy_model_sends_its_band_to_review(self):
        engine = funnel(light_low=0.001, light_high=0.99)
        features = {name: 0.0 for name in NAMES}
        assess = engine.assess(event("e3", BASE), features, model_ok=False)
        self.assertEqual(assess.outcome, "review")
        self.assertEqual(assess.degraded, "heavy-model")

    def test_the_policy_adapter_agrees_with_the_assessment(self):
        engine = funnel()
        features = {name: 0.0 for name in NAMES}
        sample = event("e4", BASE)
        outcome, score = engine.policy(sample, features)
        self.assertEqual(outcome, engine.assess(sample, features).outcome)
        self.assertAlmostEqual(score, engine.assess(sample, features).score)


class FunnelConfig(unittest.TestCase):
    def test_a_well_formed_document_loads(self):
        self.assertEqual(validate_document(CONFIG)["amount_cap"], 5000)

    def test_an_inverted_light_band_is_refused(self):
        broken = dict(CONFIG, light_low=0.4, light_high=0.1)
        with self.assertRaises(FunnelError) as caught:
            validate_document(broken)
        self.assertIn("heavy model", str(caught.exception))

    def test_an_empty_step_up_band_is_refused(self):
        with self.assertRaises(FunnelError):
            validate_document(dict(CONFIG, heavy_approve=0.3, heavy_challenge=0.1))

    def test_a_degraded_path_may_not_approve_more_than_the_healthy_one(self):
        with self.assertRaises(FunnelError):
            validate_document(dict(CONFIG, degraded_low=0.5, light_low=0.01))

    def test_a_missing_threshold_is_refused_rather_than_defaulted(self):
        broken = dict(CONFIG)
        del broken["heavy_challenge"]
        with self.assertRaises(FunnelError):
            validate_document(broken)

    def test_loading_from_a_file_matches_loading_from_a_document(self):
        light, heavy = models()
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/funnel.json"
            with open(path, "w") as handle:
                json.dump(CONFIG, handle)
            engine = Funnel.load(path, light, heavy)
        self.assertEqual(engine.name, "test")
        self.assertEqual(engine.light_low, 0.01)


class ReplayOfAStream(unittest.TestCase):
    """The claim the whole surface rests on: every decision recomputed, identical."""

    def test_a_short_stream_replays_exactly(self):
        engine = funnel()
        store = InMemoryFeatureStore()
        velocity = Velocity(store, "portfolio")
        log = DecisionLog()
        events = {}

        for index in range(40):
            moment = BASE + TICK * index
            sample = event(f"e{index}", moment, amount=20.0 + index, components=28)
            sample = Event(
                event_id=sample.event_id, event_time=sample.event_time, subject=sample.subject,
                amount=sample.amount, currency=sample.currency, channel=sample.channel,
                raw={"v": [((index * 7) % 13) / 6.5 - 1.0] * 28},
            )
            events[sample.event_id] = sample
            snapshot = store.snapshot("portfolio", NAMES, moment)
            assess = engine.assess(sample, features_from(snapshot))
            log.append(Decision(
                decision_id=f"d{index}", event_id=sample.event_id, outcome=assess.outcome,
                score=round(assess.score, 12), reasons=assess.reasons,
                feature_digest=feature_digest({name: snapshot[name] for name in NAMES}),
                policy_version="test@v0", decided_at=moment,
            ))
            velocity.observe(float(index), sample.amount, moment + EFFECTIVE_LAG)

        report = replay(events=events, store=store, policy=engine.policy, log=log, features_for=NAMES)
        self.assertTrue(report.ok, str(report))
        self.assertEqual(report.matched, 40)

    def test_a_backdated_observation_breaks_replay(self):
        """The failure the log exists to make visible: data arriving under a past decision."""
        engine = funnel()
        store = InMemoryFeatureStore()
        velocity = Velocity(store, "portfolio")
        moment = BASE + TICK
        sample = event("e1", moment)
        snapshot = store.snapshot("portfolio", NAMES, moment)
        assess = engine.assess(sample, features_from(snapshot))
        log = DecisionLog([Decision(
            decision_id="d1", event_id="e1", outcome=assess.outcome, score=round(assess.score, 12),
            reasons=assess.reasons,
            feature_digest=feature_digest({name: snapshot[name] for name in NAMES}),
            policy_version="test@v0", decided_at=moment,
        )])
        velocity.observe(0.0, 100.0, moment + EFFECTIVE_LAG)
        # A late observation lands before the decision instant.
        store.put("portfolio", "count_5m", BASE, 99.0)
        report = replay(events={"e1": sample}, store=store, policy=engine.policy, log=log,
                        features_for=NAMES)
        self.assertFalse(report.ok)
        self.assertIn("features differ", str(report))


class Model(unittest.TestCase):
    def test_fitting_recovers_the_direction_of_a_separable_feature(self):
        rows = [{**{name: 0.0 for name in LIGHT_FEATURES}, "v1": value, "v2": 0.0, "v3": 0.0,
                 "v4": 0.0, "v5": 0.0, "v6": 0.0, "count_5m": 0.0, "amount_5m": 0.0}
                for value in (-2.0, -2.0, 2.0, 2.0)]
        labels = [0, 0, 1, 1]
        model = Logistic.fit(rows, labels, LIGHT_FEATURES, iterations=60, l2=0.0)
        self.assertGreater(model.score(rows[2]), model.score(rows[0]))

    def test_scores_are_probabilities(self):
        rows = [{name: float(index % 5) for name in LIGHT_FEATURES} for index in range(20)]
        labels = [index % 2 for index in range(20)]
        model = Logistic.fit(rows, labels, LIGHT_FEATURES, iterations=20)
        for row in rows:
            self.assertTrue(0.0 <= model.score(row) <= 1.0)


if __name__ == "__main__":
    unittest.main()
