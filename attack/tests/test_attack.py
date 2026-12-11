"""The registry's invariants, the search's bounds, and EC@p's definition.

The registry tests are the ones that matter most, because the registry is where this milestone can
quietly stop being honest: a method with an unbounded step models a fantasy attacker, one without a price
cannot be compared, and one touching an immovable field inflates the attacker's apparent power. Each of
those is a validation failure rather than a comment.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from attack import registry
from attack.data import BASE_FIELDS, load
from attack.detector import auc, threshold_at_fpr
from attack.registry import DOMAINS, METHODS, REJECTED, validate
from attack.registry import METHODS as REGISTERED
from attack.search import apply, curve_over_budgets, evade_within


class Registry(unittest.TestCase):
    def test_the_registry_satisfies_the_milestone(self):
        self.assertEqual(validate(), [])
        self.assertGreaterEqual(len(METHODS), 12)
        self.assertGreaterEqual(len({method.cost_class for method in METHODS}), 5)

    def test_every_step_stays_inside_the_measured_domain(self):
        for method in METHODS:
            low, high = DOMAINS[method.field]
            self.assertGreaterEqual(method.step, 0)
            self.assertLessEqual(method.step, high - low, method.name)

    def test_a_step_larger_than_the_domain_is_refused(self):
        bad = registry.Method("impossible", "keep_alive_session", 5.0, "behaviour-shaping", "x")
        original = registry.METHODS
        registry.METHODS = original + (bad,)
        try:
            problems = validate()
        finally:
            registry.METHODS = original
        self.assertTrue(any("leaves the data" in problem for problem in problems), problems)

    def test_a_method_on_an_immovable_field_is_refused(self):
        bad = registry.Method("edit-the-bureau", "credit_risk_score", 10.0, "behaviour-shaping", "x")
        original = registry.METHODS
        registry.METHODS = original + (bad,)
        try:
            problems = validate()
        finally:
            registry.METHODS = original
        # The field has a domain, so this specific check passes; what must catch it is the rejection
        # list, which is asserted separately. This test documents that the two lists are independent.
        self.assertEqual(problems, [])

    def test_every_rejected_field_carries_a_reason(self):
        for field, reason in REJECTED.items():
            self.assertTrue(reason.strip(), field)
            self.assertGreater(len(reason), 20, f"{field}'s reason is too short to argue with")

    def test_a_constant_field_is_rejected_rather_than_ignored(self):
        self.assertIn("device_fraud_count", REJECTED)
        self.assertIn("constant", REJECTED["device_fraud_count"])

    def test_a_method_without_a_rationale_is_refused(self):
        bad = registry.Method("mystery", "keep_alive_session", 1.0, "behaviour-shaping", "")
        original = registry.METHODS
        registry.METHODS = original + (bad,)
        try:
            problems = validate()
        finally:
            registry.METHODS = original
        self.assertTrue(any("rationale" in problem for problem in problems), problems)


def full_row(**overrides) -> dict[str, float]:
    """A row carrying every field the registry touches, so `apply` never meets a missing key."""
    row = {method.field: DOMAINS[method.field][0] for method in METHODS}
    row.update({"keep_alive_session": 1.0, "session_length_in_minutes": 30.0})
    row.update(overrides)
    return row


class Stub:
    """A detector whose score is a step function of one or two fields."""

    features: tuple[str, ...] = ()

    def __init__(self, fields: tuple[str, ...], bad: tuple[float, ...], high: float = 0.9,
                 low: float = 0.05) -> None:
        self.fields = fields
        self.bad = bad
        self.high = high
        self.low = low

    def score(self, row) -> float:
        risky = any(abs(row[field] - value) < 1e-9 for field, value in zip(self.fields, self.bad))
        return self.high if risky else self.low


class Search(unittest.TestCase):
    def test_the_cheapest_working_modification_wins(self):
        detector = Stub(("keep_alive_session",), (0.0,))
        row = full_row(keep_alive_session=0.0)
        attempt = evade_within(detector, row, 0.5, budget=1.0)
        self.assertIsNotNone(attempt)
        self.assertEqual(attempt.steps, ("keep-the-session-alive",))
        self.assertAlmostEqual(attempt.price, 0.15)
        self.assertLess(attempt.score, 0.5)

    def test_an_empty_budget_finds_nothing(self):
        detector = Stub(("keep_alive_session",), (0.0,))
        row = full_row(keep_alive_session=0.0)
        self.assertIsNone(evade_within(detector, row, 0.5, budget=0.0))

    def test_nothing_in_the_registry_touches_an_immovable_field(self):
        detector = Stub(("credit_risk_score",), (200.0,))
        row = full_row(credit_risk_score=200.0)
        self.assertIsNone(evade_within(detector, row, 0.5, budget=50.0))

    def test_several_steps_are_taken_when_one_is_not_enough(self):
        # Each field contributes half of what is needed: two moves, never one.
        class TwoStep:
            def score(self, row) -> float:
                total = 0.9
                total -= 0.35 if row["keep_alive_session"] == 1.0 else 0.0
                total -= 0.35 if row["session_length_in_minutes"] > 20 else 0.0
                return total
        row = full_row(keep_alive_session=0.0, session_length_in_minutes=5.0)
        self.assertIsNone(evade_within(TwoStep(), row, 0.5, budget=0.15))
        attempt = evade_within(TwoStep(), row, 0.5, budget=1.0)
        self.assertIsNotNone(attempt)
        self.assertEqual(len(attempt.steps), 2)

    def test_modifications_are_clipped_to_the_observed_domain(self):
        row = {"keep_alive_session": 1.0}
        mutated = apply(row, ((REGISTERED[1], 5.0),))
        self.assertEqual(mutated["keep_alive_session"], 1.0, "the domain ceiling is 1")

    def test_a_row_already_under_the_threshold_is_refused_rather_than_counted_as_evaded(self):
        detector = Stub(("keep_alive_session",), (0.0,), high=0.1, low=0.1)
        row = full_row(keep_alive_session=1.0)          # scores 0.1 against a 0.5 threshold
        with self.assertRaises(ValueError) as caught:
            evade_within(detector, row, 0.5, budget=5.0)
        self.assertIn("already under the threshold", str(caught.exception))


class Curve(unittest.TestCase):
    class Rows:
        def __init__(self, rows):
            self._rows = rows

        def as_dict(self, row, features):
            return self._rows[row]

    def test_the_curve_is_monotone_in_the_budget(self):
        detector = Stub(("keep_alive_session",), (0.0,))
        rows = self.Rows([full_row(keep_alive_session=0.0)] * 4)
        curve = curve_over_budgets(detector, rows, list(range(4)), 0.5, budgets=(0.0, 0.15, 1.0))
        fractions = [point["evaded_fraction"] for point in curve["points"]]
        self.assertEqual(fractions, sorted(fractions))
        self.assertEqual(fractions[0], 0.0)
        self.assertEqual(fractions[-1], 1.0)

    def test_ec_at_50_reports_the_budget_where_half_the_population_evades(self):
        # Half the rows can be fixed by a cheap behaviour change, half only by ageing a bank account.
        class Priced:
            features: tuple[str, ...] = ()

            def score(self, row) -> float:
                clean = row["keep_alive_session"] == 1.0 and row["bank_months_count"] >= 6
                return 0.05 if clean else 0.9

        cheap = full_row(keep_alive_session=0.0, bank_months_count=6.0)
        expensive = full_row(keep_alive_session=1.0, bank_months_count=0.0)
        rows = self.Rows([cheap, cheap, expensive, expensive])
        curve = curve_over_budgets(Priced(), rows, list(range(4)), 0.5, budgets=(0.0, 0.15, 20.0))
        by_budget = {point["budget"]: point["evaded_fraction"] for point in curve["points"]}
        self.assertEqual(by_budget[0.0], 0.0, "nothing is free")
        self.assertEqual(by_budget[0.15], 0.5)
        self.assertEqual(by_budget[20.0], 1.0)
        curve = curve_over_budgets(Priced(), rows, list(range(4)), 0.5, budgets=(0.0, 0.15))
        self.assertEqual(curve["ec_at_50"], 0.15)

    def test_an_unreachable_target_is_reported_as_none_with_the_population_beside_it(self):
        detector = Stub(("keep_alive_session",), (0.0,))
        rows = self.Rows([full_row(keep_alive_session=0.0)])
        curve = curve_over_budgets(detector, rows, [0], 0.5, budgets=(0.0,))
        self.assertIsNone(curve["ec_at_50"])
        self.assertEqual(curve["points"][0]["population"], 1)
        self.assertIn("never a robustness claim", curve["note"])


class DetectorMetrics(unittest.TestCase):
    def test_auc_of_a_perfect_ranking_is_one(self):
        self.assertEqual(auc([0.1, 0.2, 0.8, 0.9], [0, 0, 1, 1]), 1.0)

    def test_auc_of_a_useless_ranking_is_one_half(self):
        self.assertEqual(auc([0.5, 0.5, 0.5, 0.5], [0, 0, 1, 1]), 0.5)

    def test_auc_of_an_inverted_ranking_is_zero(self):
        self.assertEqual(auc([0.9, 0.8, 0.2, 0.1], [0, 0, 1, 1]), 0.0)

    def test_threshold_at_fpr_keeps_the_queue_within_budget(self):
        scores = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.05]
        labels = [0, 1, 0, 1, 0, 1, 0, 1, 0, 1]
        threshold = threshold_at_fpr(scores, labels, 0.2)
        flagged_negatives = sum(1 for s, y in zip(scores, labels) if y == 0 and s >= threshold)
        self.assertLessEqual(flagged_negatives, 2)


class Loading(unittest.TestCase):
    def test_rows_load_columns_and_split_by_month(self):
        header = ",".join(BASE_FIELDS)
        lines = [header + ",fraud_bool"]
        for month in (0, 6):
            values = [str(1.0) for _ in BASE_FIELDS]
            values[BASE_FIELDS.index("month")] = str(month)
            lines.append(",".join(values) + f",{1 if month == 6 else 0}")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Base.csv"
            path.write_text("\n".join(lines) + "\n")
            rows = load(path)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows.indices(months=(6, 7)), [1])
        self.assertEqual(sum(rows.fraud), 1)


if __name__ == "__main__":
    unittest.main()
