"""Tests for the decay estimator: every one of them is about refusing to answer."""
from __future__ import annotations

import math
import unittest

from drift.decay import aggregate, fit_decay, quarter_label


def series(values, *, start=1, loans=5000):
    return [{"distance": start + offset, "ks": value, "loans": loans}
            for offset, value in enumerate(values)]


class HalfLife(unittest.TestCase):
    def test_a_clean_exponential_returns_the_half_life_it_was_built_with(self):
        half_life = 4.0
        values = [0.32 * 0.5 ** (offset / half_life) for offset in range(12)]
        result = fit_decay(series(values))
        self.assertEqual(result["status"], "exponential")
        self.assertAlmostEqual(result["half_life_quarters"], 4.0, delta=0.05)
        # the series starts at distance 1, so the 4-quarter half lands at distance 5
        self.assertEqual(result["quarters_to_half"], 5)
        self.assertGreater(result["r2"], 0.99)

    def test_a_series_that_never_halves_is_a_bound_not_a_fit(self):
        result = fit_decay(series([0.32, 0.31, 0.30, 0.29, 0.28]))
        self.assertEqual(result["status"], "censored")
        self.assertIsNone(result["half_life_quarters"])
        self.assertEqual(result["lower_bound_quarters"], 5)
        self.assertIn("not extrapolated", result["note"])

    def test_a_rising_series_is_not_fitted_into_a_negative_half_life(self):
        result = fit_decay(series([0.20, 0.24, 0.28, 0.31]))
        self.assertEqual(result["status"], "no-decay")
        self.assertIsNone(result["half_life_quarters"])

    def test_two_points_are_not_enough(self):
        result = fit_decay(series([0.32, 0.30]))
        self.assertEqual(result["status"], "insufficient")
        self.assertEqual(result["required"], 3)
        self.assertIsNone(result["half_life_quarters"])

    def test_thin_cohorts_do_not_count_as_observations(self):
        points = series([0.32, 0.16, 0.08])
        for point in points:
            point["loans"] = 50                      # below the minimum
        self.assertEqual(fit_decay(points)["status"], "insufficient")

    def test_the_fit_window_itself_is_excluded(self):
        # A distance-0 observation is where the model was defined; including it flatters every fit.
        points = [{"distance": 0, "ks": 0.60, "loans": 9000}] + series([0.30, 0.21, 0.15], start=1)
        result = fit_decay(points)
        self.assertEqual(result["baseline_ks"], 0.30)

    def test_a_wobbling_series_reports_the_crossing_and_not_the_fitted_parameter(self):
        result = fit_decay(series([0.32, 0.11, 0.28, 0.10, 0.20]))
        self.assertEqual(result["status"], "observed-crossing")
        self.assertEqual(result["quarters_to_half"], 2)
        self.assertLess(result["r2"], 0.7)
        self.assertIn("artefact of the assumed shape", result["note"])

    def test_the_trough_is_reported_even_when_the_series_halved(self):
        result = fit_decay(series([0.32, 0.20, 0.14, 0.16]))
        self.assertEqual(result["trough_ks"], 0.14)
        self.assertEqual(result["trough_at_quarters"], 3)


class Aggregate(unittest.TestCase):
    def test_unresolved_versions_are_counted_not_dropped(self):
        versions = [
            {"decay": {"status": "exponential", "half_life_quarters": 6.0,
                       "quarters_to_half": 6}},
            {"decay": {"status": "censored", "lower_bound_quarters": 9}},
            {"decay": {"status": "insufficient", "observed": 2}},
            {"skipped": "no variance before the cut"},
        ]
        summary = aggregate(versions)
        self.assertEqual(summary["versions"], 4)
        self.assertEqual(summary["measured"], 3)
        self.assertEqual(summary["exponential"], 1)
        self.assertEqual(summary["censored"], 1)
        self.assertEqual(summary["unresolved"], 1)
        self.assertEqual(summary["censored_lower_bounds"], [9])
        self.assertEqual(summary["median_quarters_to_half"], 6)

    def test_the_median_of_an_even_count_is_the_midpoint(self):
        versions = [{"decay": {"status": "exponential", "half_life_quarters": value,
                               "quarters_to_half": int(value)}}
                    for value in (4.0, 6.0, 8.0, 10.0)]
        self.assertEqual(aggregate(versions)["median_half_life_quarters"], 7.0)

    def test_no_estimate_reports_no_median_instead_of_zero(self):
        summary = aggregate([{"decay": {"status": "insufficient", "observed": 1}}])
        self.assertIsNone(summary["median_half_life_quarters"])
        self.assertIsNone(summary["median_quarters_to_half"])


class Labels(unittest.TestCase):
    def test_month_zero_is_the_first_quarter_of_2007(self):
        self.assertEqual(quarter_label(0), "2007Q1")

    def test_the_label_follows_the_calendar_not_the_offset(self):
        self.assertEqual(quarter_label(12), "2008Q1")
        self.assertEqual(quarter_label(95), "2014Q4")
        self.assertEqual(quarter_label(96), "2015Q1")

    def test_the_half_life_of_the_built_series_is_what_math_says(self):
        values = [0.4 * math.exp(-math.log(2) / 3 * offset) for offset in range(9)]
        result = fit_decay(series(values))
        self.assertAlmostEqual(result["half_life_quarters"], 3.0, delta=0.02)
        self.assertEqual(result["status"], "exponential")


if __name__ == "__main__":
    unittest.main()
