"""The case and the summary gate: a sentence is displayable only if it can be checked.

The tests that matter here are the negative ones. A renderer that produces a passing summary proves
nothing on its own — the gate has to demonstrably reject a fabricated number, a missing pointer and a
pointer that resolves to nothing. Without those, "100% pointer coverage" is a statement about the
renderer, not about the summary.
"""
from __future__ import annotations

import unittest

from review.aggregate import build_index
from review.case import Evidence, Case, UNKNOWN, build
from review.queue import rank
from review.summarise import Sentence, render, verify
from review.tests.test_discovery import miniature, params


def kinds(report) -> set[str]:
    return {finding.kind for finding in report.findings}


class SummaryGate(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = miniature()
        self.addCleanup(self.fixture.close)
        self.dataset = self.fixture.dataset()
        self.index = build_index(self.dataset, hub_threshold=2)
        self.ranked = rank(self.index, params())
        self.case = build(self.ranked[0], self.dataset, self.index)

    def test_the_rendered_summary_passes_every_gate(self):
        report = verify(render(self.case), self.case)
        self.assertTrue(report.ok, str(report))
        self.assertEqual(report.pointer_coverage, 1.0)
        self.assertGreater(report.sentences, 3)

    def test_a_fabricated_number_is_caught(self):
        summary = render(self.case)
        summary.sentences[0] = Sentence(
            "The account sent 999,999 transfers to 999 payees.",
            ("agg:out_count", "agg:out_distinct"),
        )
        self.assertIn("untraced-number", kinds(verify(summary, self.case)))

    def test_a_sentence_with_no_pointer_is_caught(self):
        summary = render(self.case)
        summary.sentences.append(Sentence("This account looks suspicious.", ()))
        self.assertIn("no-pointer", kinds(verify(summary, self.case)))

    def test_a_pointer_to_nothing_is_caught(self):
        summary = render(self.case)
        summary.sentences.append(Sentence("Peer comparison is unavailable.", ("agg:peer_percentile",)))
        self.assertIn("bad-pointer", kinds(verify(summary, self.case)))

    def test_every_sentence_carries_at_least_one_pointer(self):
        summary = render(self.case)
        self.assertTrue(all(sentence.pointers for sentence in summary.sentences))

    def test_abstention_is_part_of_the_summary(self):
        texts = [sentence.text for sentence in render(self.case).sentences]
        self.assertTrue(any("unknown" in text for text in texts), texts)


class Identifiers(unittest.TestCase):
    """An account id made of digits is not a quantity, and the gate must not pretend it is."""

    def test_a_numeric_identifier_does_not_break_the_gate(self):
        case = Case(account=0, name="8041DB9C0", score=5.0, novel=False)
        case.identifiers.add("8041DB9C0")
        case.evidence = [
            Evidence("agg:out_count", "aggregate", "outgoing transfers", 12),
            Evidence("agg:counterparty_sector", "aggregate", "sector", UNKNOWN),
        ]
        from review.summarise import Summary

        summary = Summary(case_name="8041DB9C0", producer="test")
        summary.add("Account 8041DB9C0 sent 12 transfers.", "agg:out_count")
        summary.add("Counterparty sector is unknown: the ledger has no such field.", "agg:counterparty_sector")
        self.assertTrue(verify(summary, case).ok)

    def test_an_abstention_cannot_smuggle_a_number(self):
        case = Case(account=0, name="A", score=1.0, novel=False)
        case.evidence = [Evidence("agg:counterparty_sector", "aggregate", "sector", UNKNOWN)]
        from review.summarise import Summary

        summary = Summary(case_name="A", producer="test")
        summary.add("Sector is unknown, but its risk code is 7.", "agg:counterparty_sector")
        self.assertIn("untraced-number", kinds(verify(summary, case)))


if __name__ == "__main__":
    unittest.main()
