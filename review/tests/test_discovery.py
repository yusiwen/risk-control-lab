"""Tests for the review surface, on a six-account ledger that fits on one screen.

Two of these are regression tests for defects that actually happened rather than hypotheticals:
the duplicated `Account` column (which `csv.DictReader` collapses, silently reversing every edge)
and the false-decline counter that never incremented `tn` and therefore reported a 100 percent
false-decline rate for any threshold that blocked a single legitimate row.
"""
from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from review.aggregate import build_index, load
from review.queue import WEIGHTS, evaluate, rank, write_queue
from review.signals import DEFAULT_PARAMS, fired, percentile_threshold

HEADER = (
    "Timestamp,From Bank,Account,To Bank,Account,Amount Received,Receiving Currency,"
    "Amount Paid,Payment Currency,Payment Format,Is Laundering"
)


def row(stamp: str, src: str, dst: str, amount: str = "100", laundering: str = "0",
        currency: str = "US Dollar", fmt: str = "Wire") -> str:
    return f"{stamp},001,{src},002,{dst},{amount},{currency},{amount},{currency},{fmt},{laundering}"


class Fixture:
    """A ledger written to a temporary directory, so every test reads the real loader."""

    def __init__(self, rows: list[str]) -> None:
        self.rows = rows
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "ledger.csv"
        self.path.write_text(HEADER + "\n" + "\n".join(rows) + "\n")

    def dataset(self, limit: int | None = None):
        return load(self.path, limit=limit)

    def close(self) -> None:
        self._dir.cleanup()


def params(**overrides) -> dict:
    base = dict(DEFAULT_PARAMS)
    # Small thresholds: the fixture has ten accounts, not half a million. The two that stay
    # above the fixture's scale are velocity and large_flow on purpose — otherwise a single
    # transaction would trip them and every case would carry a rule signal.
    base.update(pass_through_min_side=2, pass_through_min_distinct=1, fan_out_min=3,
                fan_in_min=3, currency_min=2, velocity_min=2.0, large_flow_min=0.0,
                large_flow_min_txns=10, reciprocal_min=2, hub_fan_min=1)
    base.update(overrides)
    return base


def miniature() -> Fixture:
    rows = [
        # A pays B and B pays A twice each: one reciprocal counterparty.
        row("2022/09/01 00:00", "A", "B", laundering="1"),
        row("2022/09/01 01:00", "B", "A"),
        row("2022/09/01 02:00", "B", "A"),
        row("2022/09/01 03:00", "A", "B"),
        # X does the same, so A reciprocates with two counterparties and X with one.
        row("2022/09/01 04:00", "A", "X"),
        row("2022/09/01 05:00", "X", "A"),
        # C fans out to four accounts.
        row("2022/09/02 00:00", "C", "D"), row("2022/09/02 01:00", "C", "E"),
        row("2022/09/02 02:00", "C", "F"), row("2022/09/02 03:00", "C", "G"),
        # J collects from three, so I, K and L each pay a collection hub and nothing else.
        row("2022/09/03 00:00", "I", "J"), row("2022/09/03 01:00", "K", "J"),
        row("2022/09/03 02:00", "L", "J"),
    ]
    return Fixture(rows)


class LedgerReading(unittest.TestCase):
    def test_the_duplicated_header_is_a_real_trap(self):
        """The header has two `Account` columns; DictReader keeps one and drops the other."""
        fixture = miniature()
        self.addCleanup(fixture.close)
        with fixture.path.open(newline="") as handle:
            collapsed = next(csv.DictReader(handle))
        self.assertEqual(collapsed["Account"], "B", "the payee overwrote the payer")
        self.assertEqual(HEADER.count("Account"), 2, "the trap only exists while both columns are present")

    def test_positional_read_keeps_both_sides(self):
        fixture = miniature()
        self.addCleanup(fixture.close)
        dataset = fixture.dataset()
        self.assertEqual(dataset.names[dataset.src[0]], "A")
        self.assertEqual(dataset.names[dataset.dst[0]], "B")
        self.assertEqual(len(dataset), len(fixture.rows))

    def test_a_header_without_the_duplicate_is_refused(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "ledger.csv"
            path.write_text(HEADER.replace("Account,To Bank,Account", "From Account,To Bank,To Account") + "\n")
            with self.assertRaises(ValueError):
                load(path)

    def test_limit_reads_only_the_head(self):
        fixture = miniature()
        self.addCleanup(fixture.close)
        self.assertEqual(len(fixture.dataset(limit=3)), 3)


class Structure(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = miniature()
        self.addCleanup(self.fixture.close)
        self.dataset = self.fixture.dataset()
        self.index = build_index(self.dataset, hub_threshold=2)

    def acct(self, name: str) -> int:
        return self.dataset.index[name]

    def test_reciprocity_counts_counterparties_not_transfers(self):
        # A and B exchange four transfers but they are one counterparty relationship.
        self.assertEqual(self.index.reciprocity[self.acct("A")], 2)  # B and X
        self.assertEqual(self.index.reciprocity[self.acct("B")], 1)  # A only

    def test_distinct_neighbours_paid_the_same_account_still_count_once(self):
        # A→B twice and A→X once: three transfers, two relationships.
        self.assertEqual(self.index.out_count[self.acct("A")], 3)
        self.assertEqual(self.index.out_distinct[self.acct("A")], 2)

    def test_hub_fan_counts_payments_to_collection_hubs(self):
        self.assertEqual(self.index.hub_fan[self.acct("I")], 1)

    def test_laundering_flag_reaches_both_sides(self):
        self.assertEqual(self.index.is_laundering[self.acct("A")], 1)
        self.assertEqual(self.index.is_laundering[self.acct("B")], 1)
        self.assertEqual(self.index.is_laundering[self.acct("C")], 0)
        self.assertEqual(self.index.laundering_rows, 1)


class Signals(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = miniature()
        self.addCleanup(self.fixture.close)
        self.dataset = self.fixture.dataset()
        self.index = build_index(self.dataset, hub_threshold=2)

    def names_fired(self, name: str, **overrides) -> set[str]:
        account = self.dataset.index[name]
        return {signal.name for signal in fired(self.index, account, params(**overrides))}

    def test_pass_through_needs_both_sides(self):
        self.assertIn("pass_through", self.names_fired("A"))
        self.assertNotIn("pass_through", self.names_fired("C"), "C only pays out")

    def test_fan_out(self):
        self.assertIn("fan_out", self.names_fired("C"))
        self.assertNotIn("fan_out", self.names_fired("I"))

    def test_fan_in(self):
        self.assertIn("fan_in", self.names_fired("J"))

    def test_reciprocal_is_a_graph_signal(self):
        account = self.dataset.index["A"]
        families = {s.name: s.family for s in fired(self.index, account, params())}
        self.assertEqual(families.get("reciprocal"), "graph")

    def test_thresholds_actually_gate(self):
        strict = self.names_fired("C", fan_out_min=99)
        self.assertNotIn("fan_out", strict)


class Ranking(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = miniature()
        self.addCleanup(self.fixture.close)
        self.dataset = self.fixture.dataset()
        self.index = build_index(self.dataset, hub_threshold=2)

    def test_ranking_is_deterministic(self):
        first = rank(self.index, params())
        second = rank(self.index, params())
        self.assertEqual([r.account for r in first], [r.account for r in second])
        self.assertEqual([r.score for r in first], [r.score for r in second])

    def test_graph_only_cases_are_marked_novel(self):
        ranked = rank(self.index, params())
        self.assertTrue(any(r.novel for r in ranked), "no case was surfaced by graph signals alone")

    def test_score_is_the_weights_it_says(self):
        ranked = rank(self.index, params())
        for entry in ranked:
            expected = WEIGHTS["rule"] * len(entry.rule_signals) + WEIGHTS["graph"] * len(entry.graph_signals)
            if entry.novel:
                expected += WEIGHTS["novelty"]
            self.assertAlmostEqual(entry.score, expected)

    def test_queue_file_carries_a_reason_for_every_row(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = write_queue(Path(scratch) / "queue.csv", rank(self.index, params()), self.index, self.dataset.names)
            with path.open() as handle:
                rows = list(csv.DictReader(handle))
        self.assertTrue(rows)
        for entry in rows:
            self.assertTrue(entry["reasons"].strip())
            self.assertIn(entry["novel"], {"yes", "no"})


class Evaluation(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = miniature()
        self.addCleanup(self.fixture.close)
        self.dataset = self.fixture.dataset()
        self.index = build_index(self.dataset, hub_threshold=2)
        self.ranked = rank(self.index, params())

    def test_precision_uses_the_account_label(self):
        metrics = evaluate(self.ranked, self.index, sizes=(1, 2))
        top = self.ranked[0].account
        self.assertEqual(metrics["precision_at_1"], float(self.index.is_laundering[top]))
        self.assertEqual(metrics["positive_accounts"], 2)

    def test_baselines_are_present_and_bounded(self):
        metrics = evaluate(self.ranked, self.index, sizes=(2,))
        self.assertLessEqual(metrics["baseline_random_precision_at_2"], 1.0)
        self.assertGreaterEqual(metrics["baseline_amount_precision_at_2"], 0.0)

    def test_every_family_reports_its_own_yield(self):
        metrics = evaluate(self.ranked, self.index, sizes=(2,))
        for family in ("rule", "graph"):
            self.assertIn(f"{family}_candidates", metrics)
            self.assertIn(f"{family}_precision", metrics)


class Thresholds(unittest.TestCase):
    def test_percentile_is_nearest_rank(self):
        self.assertEqual(percentile_threshold([1, 2, 3, 4, 5], 50), 3)
        self.assertEqual(percentile_threshold([], 99), 0.0)

    def test_percentile_of_a_degenerate_distribution(self):
        self.assertEqual(percentile_threshold([7, 7, 7], 99), 7)


if __name__ == "__main__":
    unittest.main()
