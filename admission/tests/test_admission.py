"""The batch surface: the loader, the as-of pass, the scorecard and the monitoring numbers.

The as-of test is the one that matters. A feature that counts prior loans is only correct if it is
read *before* the current loan is written; the test asserts the sequence by construction, with one
borrower taking three loans, so a wrong order shows up as an off-by-one rather than as a plausible
number.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from admission.ledger import build_as_of_features, consistency_sample, load
from admission.monitor import bands, brier, ks, psi, vintage
from admission.scorecard import fit_binning, fit_logistic, predict, sigmoid

HEADER = (
    "id,member_id,addr_state,loan_amnt,term,int_rate,grade,purpose,home_ownership,annual_inc,dti,"
    "delinq_2yrs,fico_range_low,inq_last_6mths,open_acc,pub_rec,revol_util,issue_d,loan_status"
)


def row(loan_id: str, member: str, amount: str, issue: str, status: str,
        fico: str = "700", dti: str = "20.0", state: str = "CA") -> str:
    return (
        f"{loan_id},{member},{state},{amount}, 36 months,12.0,B,debt_consolidation,RENT,50000,{dti},"
        f"0,{fico},1,8,0,30%,{issue},{status}"
    )


class Fixture:
    def __init__(self, rows: list[str], header: str = HEADER) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "loans.csv"
        self.path.write_text(header + "\n" + "\n".join(rows) + "\n")

    def close(self) -> None:
        self._dir.cleanup()


def three_loans() -> Fixture:
    """Two loans in CA, one each in TX and NY, in ascending date order.

    The subject of the as-of store is `addr_state`, not `member_id`, because `member_id` is blank in
    this export. These fixtures exercise the state key; a second test file exercises the borrower key
    on a different dataset where it exists.
    """
    return Fixture([
        row("1", "m1", "1000", "Jan-2010", "Fully Paid", state="CA"),
        row("2", "m2", "3000", "Mar-2011", "Charged Off", state="TX"),
        row("3", "m1", "2000", "Jan-2012", "Charged Off", state="CA"),
        row("4", "m1", "4000", "Feb-2013", "Current", state="CA"),
        row("5", "m3", "5000", "Jun-2014", "Fully Paid", state="NY"),
    ])


class Loading(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = three_loans()
        self.addCleanup(self.fixture.close)
        self.apps = load(self.fixture.path)

    def test_rows_and_statuses(self):
        self.assertEqual(len(self.apps), 5)
        self.assertEqual(self.apps.status_counts["Fully Paid"], 2)
        self.assertEqual(self.apps.status_counts["Current"], 1)

    def test_issue_date_becomes_a_month_index(self):
        self.assertEqual(self.apps.issue_month[0], 36)   # Jan-2010
        self.assertEqual(self.apps.issue_month[2], 60)   # Jan-2012

    def test_a_duplicated_header_is_refused(self):
        # Same class of defect as D1's two `Account` columns, and refused here rather than handled,
        # because this export has no legitimate reason to repeat a name.
        fixture = Fixture([row("1", "m1", "1000", "Jan-2010", "Fully Paid")], header=HEADER + ",dti")
        self.addCleanup(fixture.close)
        with self.assertRaises(ValueError):
            load(fixture.path)

    def test_policy_exception_statuses_keep_their_outcome(self):
        """`Does not meet the credit policy. Status:Charged Off` is a bad loan, not an unknown one."""
        fixture = Fixture([
            row("1", "m1", "1000", "Jan-2010", "Does not meet the credit policy. Status:Charged Off"),
            row("2", "m1", "1000", "Jan-2010", "Does not meet the credit policy. Status:Fully Paid"),
            row("3", "m1", "1000", "Jan-2010", "Late (31-120 days)"),
        ])
        self.addCleanup(fixture.close)
        apps = load(fixture.path)
        self.assertEqual(list(apps.status), [1, 0, -1])

    def test_an_unparseable_date_is_counted_not_guessed(self):
        fixture = Fixture([row("1", "m1", "1000", "Jan-2010", "Fully Paid"),
                           row("2", "m1", "1000", "not-a-date", "Fully Paid")])
        self.addCleanup(fixture.close)
        apps = load(fixture.path)
        self.assertEqual(len(apps), 1)
        self.assertEqual(apps.skipped, 1)


class AsOf(unittest.TestCase):
    """The whole reason the base exists, exercised by a surface that did not exist yet."""

    def setUp(self) -> None:
        self.fixture = three_loans()
        self.addCleanup(self.fixture.close)
        self.apps = load(self.fixture.path)
        self.frame = build_as_of_features(self.apps)

    def test_the_first_loan_in_a_region_sees_no_history(self):
        self.assertEqual(self.frame.prior_loans[0], 0)
        self.assertEqual(self.frame.prior_bad[0], 0)

    def test_the_second_loan_in_a_region_sees_the_first_and_not_itself(self):
        # Row 2 is the second CA loan; it must see exactly one prior loan.
        self.assertEqual(self.frame.prior_loans[2], 1)
        self.assertEqual(self.frame.prior_bad[2], 0)

    def test_history_accumulates_in_issue_order(self):
        self.assertEqual(self.frame.prior_loans[3], 2)
        self.assertEqual(self.frame.prior_bad[3], 1, "the 2012 charge-off should be visible by 2013")

    def test_another_region_is_not_contaminated(self):
        self.assertEqual(self.frame.prior_loans[1], 0)
        self.assertEqual(self.frame.prior_loans[4], 0)

    def test_the_two_implementations_agree(self):
        report = consistency_sample(self.apps)
        self.assertTrue(report.ok, str(report))
        self.assertGreater(report.comparisons, 0)


class Scorecard(unittest.TestCase):
    def test_binning_produces_one_woe_per_bin(self):
        binning = fit_binning([100, 200, 300, 400, 500, 600], [1, 1, 0, 0, 0, 0], name="x", bins=3)
        self.assertEqual(len(binning.edges), 2)
        self.assertEqual(len(binning.woe), 3)
        self.assertGreaterEqual(binning.iv, 0.0)

    def test_the_risky_bin_has_positive_weight_of_evidence(self):
        values = [10, 20, 30, 40, 50, 60]
        labels = [1, 1, 1, 0, 0, 0]
        binning = fit_binning(values, labels, name="x", bins=2)
        self.assertGreater(binning.transform(10), binning.transform(60))

    def test_logistic_recovers_a_positive_relationship(self):
        columns = [[0.0, 0.0, 0.0, 1.0, 1.0, 1.0]]
        labels = [0, 0, 0, 1, 1, 1]
        beta = fit_logistic(columns, labels, iterations=8)
        self.assertGreater(beta[1], 0.0)
        self.assertGreater(predict(beta, [1.0]), predict(beta, [0.0]))

    def test_predictions_are_probabilities(self):
        beta = fit_logistic([[0.0, 1.0]], [0, 1], iterations=4)
        for value in (-50.0, 0.0, 50.0):
            self.assertTrue(0.0 <= predict(beta, [value]) <= 1.0)

    def test_row_major_input_is_refused_rather_than_misread(self):
        with self.assertRaises(ValueError):
            fit_logistic([[0.0, 1.0], [1.0]], [0, 1, 1])

    def test_sigmoid_is_stable_at_the_extremes(self):
        self.assertAlmostEqual(sigmoid(0.0), 0.5)
        self.assertGreater(sigmoid(800), 0.99)
        self.assertLess(sigmoid(-800), 0.01)


class Monitoring(unittest.TestCase):
    def test_ks_is_one_for_perfect_separation(self):
        self.assertAlmostEqual(ks([0.1, 0.2, 0.8, 0.9], [0, 0, 1, 1]), 1.0)

    def test_ks_is_zero_when_the_score_says_nothing(self):
        self.assertAlmostEqual(ks([0.5, 0.5, 0.5, 0.5], [0, 0, 1, 1]), 0.0)

    def test_bands_cover_every_row_once(self):
        predictions = [i / 100 for i in range(100)]
        labels = [i % 2 for i in range(100)]
        table = bands(predictions, labels, bins=10)
        self.assertEqual(sum(b.count for b in table), 100)
        self.assertEqual(len(table), 10)

    def test_band_error_is_absolute(self):
        table = bands([0.1] * 50 + [0.9] * 50, [0] * 50 + [1] * 50, bins=2)
        # Each band predicts 0.1 or 0.9 and observes 0 or 1: the error is the predicted value.
        self.assertTrue(all(abs(b.error - 0.1) < 1e-6 for b in table), [b.error for b in table])

    def test_brier_of_a_perfect_model_is_zero(self):
        self.assertEqual(brier([0.0, 1.0], [0, 1]), 0.0)

    def test_psi_of_the_same_distribution_is_zero(self):
        values = [i / 100 for i in range(100)]
        self.assertLess(psi(values, values), 1e-9)

    def test_psi_grows_when_the_population_shifts(self):
        before = [i / 100 for i in range(100)]
        after = [0.5 + i / 200 for i in range(100)]
        self.assertGreater(psi(before, after), 0.1)

    def test_vintage_groups_into_quarters(self):
        table = vintage([0, 1, 2, 3, 3, 3], [0, 1, 0, 1, 0, 1])
        self.assertEqual(len(table), 2)      # Q1 2007 holds months 0-2, Q2 2007 holds month 3
        self.assertEqual(sum(row["loans"] for row in table), 6)
        self.assertEqual([row["loans"] for row in table], [3, 3])


if __name__ == "__main__":
    unittest.main()
