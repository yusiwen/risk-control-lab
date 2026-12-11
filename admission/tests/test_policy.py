"""The policy matrix, the reject-inference boundary, and per-cohort monitoring.

The interesting tests here are the two that pin down what the matrix *cannot* do. A configuration
language that silently ignores an unrecognised condition is worse than no configuration language: the
policy author believes a rule is in force and nothing checks. So an unknown operator, an unknown field,
an unordered band list and an override without a reason are all load errors, not warnings.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from admission.ledger import BAD, GOOD, IMMATURE, build_as_of_features, load
from admission.monitor import cohort_metrics, vintage
from admission.policy import DECLINE, MatrixError, StrategyMatrix, summarise
from admission.reject import conditional_rate, exception_anchor, tightening_experiment

DOCUMENT = {
    "name": "test",
    "version": "v-test",
    "bands": [
        {"max_pd": 0.10, "action": "approve", "max_amount": 20000, "rate_multiplier": 0.9},
        {"max_pd": 0.25, "action": "approve", "max_amount": 8000, "rate_multiplier": 1.1},
        {"max_pd": 0.40, "action": "review"},
        {"max_pd": 1.00, "action": "decline"},
    ],
    "overrides": [
        {"when": {"grade": {"in": ["G"]}, "amount": {"over": 5000}},
         "action": "review", "reason": "grade G above 5k"},
    ],
}


def matrix(**changes) -> StrategyMatrix:
    document = json.loads(json.dumps(DOCUMENT))
    document.update(changes)
    return StrategyMatrix.from_document(document)


class Matrix(unittest.TestCase):
    def test_a_low_probability_is_approved_within_the_band_ceiling(self):
        decision = matrix().decide(0.05, 50000)
        self.assertEqual(decision.action, "approve")
        self.assertEqual(decision.amount, 20000, "the request is capped by the band, not granted")
        self.assertEqual(decision.rate_multiplier, 0.9)

    def test_a_request_below_the_ceiling_is_approved_in_full(self):
        decision = matrix().decide(0.05, 5000)
        self.assertEqual(decision.amount, 5000)

    def test_bands_are_first_match_so_the_order_is_the_policy(self):
        self.assertEqual(matrix().decide(0.09, 10000).action, "approve")
        self.assertEqual(matrix().decide(0.20, 10000).action, "approve")
        self.assertEqual(matrix().decide(0.30, 10000).action, "review")
        self.assertEqual(matrix().decide(0.60, 10000).action, "decline")

    def test_an_override_fires_inside_an_approve_band(self):
        decision = matrix().decide(0.02, 9000, grade="G")
        self.assertEqual(decision.action, "review")
        self.assertEqual(decision.override, "overrides[0]")
        self.assertEqual(decision.reason, "grade G above 5k")

    def test_an_override_needs_every_condition_to_hold(self):
        self.assertEqual(matrix().decide(0.02, 4000, grade="G").action, "approve")
        self.assertEqual(matrix().decide(0.02, 9000, grade="A").action, "approve")

    def test_a_missing_attribute_does_not_match(self):
        self.assertEqual(matrix().decide(0.02, 9000).action, "approve")

    def test_configuration_changes_the_decision_and_no_code_changes(self):
        looser = matrix(bands=[{"max_pd": 1.0, "action": "approve", "max_amount": 99000}])
        self.assertEqual(looser.decide(0.9, 99000).action, "approve")
        self.assertEqual(matrix().decide(0.9, 99000).action, DECLINE)

    def test_an_unknown_operator_is_refused_rather_than_ignored(self):
        with self.assertRaises(MatrixError):
            matrix(overrides=[{"when": {"pd": {"between": [0.1, 0.2]}}, "action": "review",
                               "reason": "x"}])

    def test_an_unknown_field_is_refused(self):
        with self.assertRaises(MatrixError) as caught:
            matrix(overrides=[{"when": {"state": {"in": ["CA"]}}, "action": "review", "reason": "x"}])
        self.assertIn("vocabulary", str(caught.exception))

    def test_an_unordered_band_list_is_refused(self):
        with self.assertRaises(MatrixError):
            matrix(bands=[{"max_pd": 0.5, "action": "review"}, {"max_pd": 0.2, "action": "decline"}])

    def test_an_override_without_a_reason_is_refused(self):
        with self.assertRaises(MatrixError):
            matrix(overrides=[{"when": {"pd": {"over": 0.3}}, "action": "decline"}])

    def test_an_approve_band_without_a_ceiling_is_refused(self):
        with self.assertRaises(MatrixError):
            matrix(bands=[{"max_pd": 0.2, "action": "approve"}])

    def test_loading_from_a_file_matches_loading_from_a_document(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "matrix.json"
            path.write_text(json.dumps(DOCUMENT))
            from_file = StrategyMatrix.load(path)
        self.assertEqual(from_file.decide(0.2, 9000).action, "approve")
        self.assertEqual(from_file.version, "v-test")

    def test_summary_counts_and_volume(self):
        decisions = [matrix().decide(pd, amount) for pd, amount in
                     ((0.02, 5000), (0.02, 30000), (0.30, 5000), (0.90, 5000))]
        summary = summarise(decisions)
        self.assertEqual(summary["total"], 4)
        self.assertEqual(summary["counts"]["approve"], 2)
        self.assertEqual(summary["counts"]["review"], 1)
        self.assertEqual(summary["counts"]["decline"], 1)
        self.assertEqual(summary["approved_volume"], 25000)   # 5000 + the 20000 cap
        self.assertEqual(summary["approved_fraction"], 0.5)


class Reject(unittest.TestCase):
    def frame(self, statuses, exceptions):
        rows = []
        for index, (status, exception) in enumerate(zip(statuses, exceptions)):
            label = ("Does not meet the credit policy. Status:" if exception else "") + status
            rows.append(f"{index},m{index},CA,1000, 36 months,12.0,B,debt_consolidation,RENT,50000,20.0,"
                        f"0,700,1,8,0,30%,Jan-2010,{label}")
        header = ("id,member_id,addr_state,loan_amnt,term,int_rate,grade,purpose,home_ownership,annual_inc,dti,"
                  "delinq_2yrs,fico_range_low,inq_last_6mths,open_acc,pub_rec,revol_util,issue_d,loan_status")
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "loans.csv"
        path.write_text(header + "\n" + "\n".join(rows) + "\n")
        return load(path)

    def test_the_exception_group_is_measured_separately(self):
        apps = self.frame(["Fully Paid", "Charged Off", "Fully Paid", "Charged Off"],
                          [False, False, True, True])
        anchor = exception_anchor(apps)
        self.assertEqual(anchor["standard"]["matured"], 2)
        self.assertEqual(anchor["standard"]["bad_rate"], 0.5)
        self.assertEqual(anchor["exception"]["matured"], 2)
        self.assertEqual(anchor["exception"]["bad_rate"], 0.5)
        self.assertEqual(anchor["ratio"], 1.0)

    def test_immature_rows_are_excluded_from_the_anchor(self):
        apps = self.frame(["Fully Paid", "Current"], [False, True])
        anchor = exception_anchor(apps)
        self.assertEqual(anchor["exception"]["matured"], 0)
        self.assertIsNone(anchor["exception"]["bad_rate"])

    def test_tightening_reports_the_bias_a_refit_would_inherit(self):
        scores = [0.05, 0.05, 0.05, 0.60, 0.60]
        labels = [0, 0, 1, 1, 1]
        table = tightening_experiment(scores, labels, cutoffs=(0.2,))
        row = table[0]
        self.assertAlmostEqual(row["refused_share"], 0.4)
        self.assertAlmostEqual(row["refused_actual_bad_rate"], 1.0)
        self.assertAlmostEqual(row["refused_predicted_bad_rate"], 0.6)
        self.assertAlmostEqual(row["refused_understatement"], 0.4)
        self.assertGreater(row["refit_optimism"], 0, "dropping the bad ones flatters the retained book")

    def test_a_conditional_rate_is_labelled_conditional(self):
        result = conditional_rate(0.20, 0.27, refused_multiple=1.0, refused_share=0.4)
        self.assertTrue(result["conditional"])
        self.assertIn("1x", result["assumption"])
        self.assertAlmostEqual(result["whole_population_bad_rate"], 0.228)
        self.assertIn("must never be quoted", result["note"])

    def test_an_impossible_refused_share_is_refused(self):
        with self.assertRaises(ValueError):
            conditional_rate(0.2, 0.3, refused_multiple=1.0, refused_share=1.0)


class Cohorts(unittest.TestCase):
    def test_vintage_reports_the_matured_share_not_just_the_rate(self):
        # Two loans in one quarter, one of them still open: the rate is computed on the resolved one,
        # and the table has to say so or it reads as a cohort with a 0% bad rate.
        table = vintage([0, 0], [BAD, IMMATURE])
        self.assertEqual(table[0]["loans"], 2)
        self.assertEqual(table[0]["matured"], 1)
        self.assertEqual(table[0]["matured_share"], 0.5)
        self.assertEqual(table[0]["bad_rate"], 1.0)

    def test_a_fully_immature_cohort_has_no_rate_rather_than_zero(self):
        table = vintage([0], [IMMATURE])
        self.assertIsNone(table[0]["bad_rate"])
        self.assertEqual(table[0]["matured_share"], 0.0)

    def test_cohort_metrics_are_computed_within_each_cohort(self):
        predictions = [0.1, 0.2, 0.7, 0.8]
        labels = [GOOD, BAD, GOOD, BAD]      # one good and one bad per cohort
        table = cohort_metrics(predictions, labels, ["2015Q1", "2015Q1", "2017Q1", "2017Q1"])
        self.assertEqual([row["cohort"] for row in table], ["2015Q1", "2017Q1"])
        self.assertEqual([row["loans"] for row in table], [2, 2])
        for row in table:
            self.assertEqual(row["bad_rate"], 0.5)
            self.assertEqual(row["ks"], 1.0, "within a perfectly separated pair the KS is one")

    def test_a_cohort_closed_in_is_one_quarter_is_still_reported(self):
        table = cohort_metrics([0.3], [BAD], ["2016Q2"])
        self.assertEqual(len(table), 1)
        self.assertEqual(table[0]["bad_rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
