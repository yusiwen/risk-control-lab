"""Operating points and bundles: a number is only a result with its threshold attached."""
import tempfile
import unittest
from pathlib import Path

from rcf.evaluation import (
    BundleError,
    confusion,
    load_bundle,
    loss_at_fixed_false_decline,
    percentiles,
    render_report,
    threshold_at_false_decline,
    write_bundle,
)

ROWS = [(0.9, 1), (0.8, 0), (0.7, 1), (0.2, 0)]


class Percentiles(unittest.TestCase):
    def test_nearest_rank(self):
        self.assertEqual(percentiles([1, 2, 3, 4, 5], (50,))[50], 3)
        self.assertEqual(percentiles([5, 1], (99,))[99], 5)
        self.assertEqual(percentiles([], (50,)), {})


class Confusion(unittest.TestCase):
    def test_counts_and_rates(self):
        result = confusion(ROWS, 0.75)
        self.assertEqual((result["blocked_bad"], result["blocked_legit"]), (1, 1))
        self.assertEqual((result["allowed_bad"], result["allowed_legit"]), (1, 1))
        self.assertAlmostEqual(result["false_decline_rate"], 0.5)
        self.assertAlmostEqual(result["recall"], 0.5)
        self.assertAlmostEqual(result["precision"], 0.5)

    def test_blocking_everything_declines_every_legitimate_row(self):
        self.assertEqual(confusion(ROWS, 0.0)["false_decline_rate"], 1.0)

    def test_spending_the_whole_budget_is_the_lowest_passing_threshold(self):
        self.assertEqual(threshold_at_false_decline(ROWS, 0.5), 0.7)
        self.assertEqual(threshold_at_false_decline(ROWS, 0.0), 0.9)

    def test_budget_out_of_range_is_rejected(self):
        with self.assertRaises(ValueError):
            threshold_at_false_decline(ROWS, 1.5)

    def test_loss_metric_carries_its_operating_point(self):
        result = loss_at_fixed_false_decline(ROWS, target_rate=0.5)
        self.assertEqual(result["target_false_decline_rate"], 0.5)
        self.assertEqual(result["threshold"], 0.7)
        self.assertEqual(result["blocked_bad"], 2)


class Bundles(unittest.TestCase):
    def test_report_regenerates_from_the_bundle_alone(self):
        with tempfile.TemporaryDirectory() as scratch:
            run = Path(scratch) / "run"
            write_bundle(
                run,
                dataset={"id": "d3", "sha256": "cd" * 32},
                config={"run": "unit"},
                metrics={"recall": 0.42},
                notes="synthetic",
            )
            report = render_report(run)
            self.assertIn("0.42", report)
            self.assertIn("d3", report)
            self.assertEqual(load_bundle(run)["notes"], "synthetic")

    def test_incomplete_bundle_cannot_render(self):
        with tempfile.TemporaryDirectory() as scratch:
            run = Path(scratch) / "run"
            write_bundle(run, dataset={}, config={}, metrics={})
            (run / "dataset.json").unlink()
            with self.assertRaises(BundleError):
                render_report(run)


if __name__ == "__main__":
    unittest.main()
