"""Attempt-level recall: counting schemes rather than rows.

The two readings are tested against each other on purpose. Generous coverage ("any node surfaced")
and strict coverage ("every node surfaced") differ by the whole meaning of the metric, and a report
that prints one without saying which is a report that cannot be read.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from review.patterns import parse, recall

BLOCK = """BEGIN LAUNDERING ATTEMPT - FAN-OUT:  Max 3-degree Fan-Out
2022/09/01 00:00,001,A1,002,B1,10,US Dollar,10,US Dollar,Wire,1
2022/09/01 00:01,001,A1,002,B2,10,US Dollar,10,US Dollar,Wire,1
END LAUNDERING ATTEMPT
BEGIN LAUNDERING ATTEMPT - CYCLE:  3-account cycle
2022/09/02 00:00,001,C1,002,C2,10,US Dollar,10,US Dollar,ACH,1
2022/09/02 00:01,001,C2,002,C3,10,US Dollar,10,US Dollar,ACH,1
END LAUNDERING ATTEMPT
"""


class Parsing(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.path = Path(self._dir.name) / "patterns.txt"
        self.path.write_text(BLOCK)

    def test_blocks_become_attempts(self):
        attempts = parse(self.path)
        self.assertEqual(len(attempts), 2)
        self.assertEqual([a.kind for a in attempts], ["FAN-OUT", "CYCLE"])
        self.assertEqual(attempts[0].transactions, 2)

    def test_both_sides_of_each_transaction_are_attributed(self):
        attempts = parse(self.path)
        self.assertEqual(attempts[0].accounts, frozenset({"A1", "B1", "B2"}))
        self.assertEqual(attempts[1].accounts, frozenset({"C1", "C2", "C3"}))

    def test_an_empty_block_is_dropped_rather_than_counted(self):
        self.path.write_text("BEGIN LAUNDERING ATTEMPT - STACK: nothing\nEND LAUNDERING ATTEMPT\n" + BLOCK)
        self.assertEqual(len(parse(self.path)), 2)


class Coverage(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        path = Path(self._dir.name) / "patterns.txt"
        path.write_text(BLOCK)
        self.attempts = parse(path)

    def test_one_node_is_enough_under_the_generous_reading(self):
        report = recall(self.attempts, {"B1"})
        self.assertEqual(report["covered"], 1)
        self.assertEqual(report["recall"], 0.5)

    def test_the_strict_reading_needs_every_node(self):
        self.assertEqual(recall(self.attempts, {"B1"}, require_all=True)["covered"], 0)
        self.assertEqual(
            recall(self.attempts, {"A1", "B1", "B2"}, require_all=True)["covered"], 1
        )

    def test_nothing_surfaced_is_zero_not_an_error(self):
        report = recall(self.attempts, set())
        self.assertEqual(report["covered"], 0)
        self.assertEqual(report["recall"], 0.0)

    def test_kind_breakdown_adds_up(self):
        report = recall(self.attempts, {"A1"})
        tally = report["kind_breakdown"]
        self.assertEqual(tally["FAN-OUT"]["covered"], 1)
        self.assertEqual(tally["CYCLE"]["covered"], 0)
        self.assertEqual(sum(v["attempts"] for v in tally.values()), len(self.attempts))

    def test_no_attempts_reports_zero_rather_than_dividing(self):
        self.assertEqual(recall([], {"A1"})["recall"], 0.0)


if __name__ == "__main__":
    unittest.main()
