"""Rank accounts into a queue, write the artefact, and measure it at a fixed queue size.

The ranking is the whole point of this layer, so the tie-break is not an afterthought. It is
deliberately **not** monetary impact: ordering by amount is the failure described in chapter 8
— a small case using a method nobody has seen never reaches the top of the queue, and that is
the case worth reading. The tie-break here is the number of graph signals, then out-degree,
then account id so the order is total and the artefact is reproducible.

Novelty is scored, not assumed: an account surfaced only by graph signals and by no rule is
the most interesting thing in the queue, because the rules are what the opponent already knows.
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from rcf.evaluation import write_bundle

from .aggregate import AccountIndex
from .patterns import recall as attempts_recall
from .signals import SIGNALS, Signal, fired

__all__ = ["Ranked", "rank", "write_queue", "evaluate", "write_run", "WEIGHTS"]

# Weights are a policy choice, stated in the bundle with the result rather than hidden in code.
WEIGHTS = {"rule": 2.0, "graph": 3.0, "novelty": 2.0}


@dataclass(frozen=True)
class Ranked:
    account: int
    score: float
    rule_signals: tuple[str, ...]
    graph_signals: tuple[str, ...]
    reasons: tuple[str, ...]

    @property
    def novel(self) -> bool:
        return bool(self.graph_signals) and not self.rule_signals


def rank(index: AccountIndex, params: dict, *, only_flagged: bool = True) -> list[Ranked]:
    """Score every account with at least one signal, best first. Deterministic by construction."""
    rows: list[Ranked] = []
    for account in range(index.n_accounts):
        signals = fired(index, account, params)
        if not signals and only_flagged:
            continue
        rules = tuple(s.name for s in signals if s.family == "rule")
        graph = tuple(s.name for s in signals if s.family == "graph")
        score = WEIGHTS["rule"] * len(rules) + WEIGHTS["graph"] * len(graph)
        if graph and not rules:
            score += WEIGHTS["novelty"]
        rows.append(
            Ranked(
                account=account,
                score=score,
                rule_signals=rules,
                graph_signals=graph,
                reasons=tuple(s.reason(index, account, params) for s in signals),
            )
        )
    rows.sort(key=lambda r: (-r.score, -len(r.graph_signals), -index.out_count[r.account], r.account))
    return rows


def write_queue(path: str | Path, ranked: Iterable[Ranked], index: AccountIndex, names: list[str]) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "rank", "account", "score", "novel", "rule_signals", "graph_signals",
            "out_count", "in_count", "out_distinct", "in_distinct", "out_amount", "reasons",
        ])
        for position, row in enumerate(ranked, 1):
            writer.writerow([
                position,
                names[row.account],
                f"{row.score:.1f}",
                "yes" if row.novel else "no",
                ";".join(row.rule_signals),
                ";".join(row.graph_signals),
                index.out_count[row.account],
                index.in_count[row.account],
                index.out_distinct[row.account],
                index.in_distinct[row.account],
                f"{index.out_amount[row.account]:.2f}",
                " | ".join(row.reasons),
            ])
    return target


def evaluate(
    ranked: list[Ranked],
    index: AccountIndex,
    *,
    sizes: Iterable[int] = (100, 500, 2000),
    attempts: list | None = None,
    names: list[str] | None = None,
) -> dict:
    """Queue precision at fixed sizes, attempt coverage, and how each family contributes alone.

    Two label readings, because they answer different questions. The account label counts an
    account as positive if it touched a laundering transfer on either side — generous, and it
    includes the receiving side of a layering chain. The attempt label counts a *scheme* as
    covered if any of its accounts is in the queue — the question a reviewer actually asks.
    Reporting only the first rewards a queue for finding the busiest node in a ring it missed.
    """
    positives = sum(1 for a in range(index.n_accounts) if index.is_laundering[a])
    metrics: dict = {
        "accounts": index.n_accounts,
        "positive_accounts": positives,
        "laundering_transactions": index.laundering_rows,
        "candidates": len(ranked),
    }
    for size in sizes:
        chosen = ranked[:size]
        if not chosen:
            continue
        hits = sum(1 for row in chosen if index.is_laundering[row.account])
        metrics[f"precision_at_{size}"] = round(hits / len(chosen), 4)
        metrics[f"recall_at_{size}"] = round(hits / positives, 4) if positives else 0.0
        metrics[f"novel_share_at_{size}"] = round(sum(1 for row in chosen if row.novel) / len(chosen), 4)

    # Two baselines, because "is 0.47 good" is unanswerable on its own. Random is the floor;
    # ordering by money is the wrong answer a practitioner reaches for first, and chapter 8
    # claims it is wrong. Measuring it here is how that claim stays a claim and not a belief.
    # The amount baseline ranks *every* account, not only the flagged ones, or it would be
    # flattered by the discovery layer it is meant to compete with.
    by_amount = sorted(range(index.n_accounts), key=lambda a: (-index.out_amount[a], a))
    for size in sizes:
        if not ranked:
            continue
        head = by_amount[:size]
        amount_hits = sum(1 for account in head if index.is_laundering[account])
        metrics[f"baseline_amount_precision_at_{size}"] = round(amount_hits / len(head), 4)
        metrics[f"baseline_random_precision_at_{size}"] = round(positives / index.n_accounts, 4)

    for family in ("rule", "graph"):
        members = [r for r in ranked if (r.rule_signals if family == "rule" else r.graph_signals)]
        if not members:
            metrics[f"{family}_candidates"] = 0
            continue
        hits = sum(1 for row in members if index.is_laundering[row.account])
        metrics[f"{family}_candidates"] = len(members)
        metrics[f"{family}_precision"] = round(hits / len(members), 4)
        metrics[f"{family}_recall"] = round(hits / positives, 4) if positives else 0.0
        # The incumbent this surface has to beat is not "random" and not "rules at large": it is
        # the queue a rule-only system would hand a reviewer on the same morning.
        for size in sizes:
            head = members[:size]
            if not head:
                continue
            covered = sum(1 for row in head if index.is_laundering[row.account])
            metrics[f"baseline_{family}_queue_precision_at_{size}"] = round(covered / len(head), 4)

    metrics["novel_candidates"] = sum(1 for r in ranked if r.novel)

    if attempts and names:
        sizes = tuple(sizes)
        for size in sizes:
            surfaced = {names[row.account] for row in ranked[:size]}
            metrics[f"attempt_recall_at_{size}"] = attempts_recall(attempts, surfaced)["recall"]
            metrics[f"attempt_recall_strict_at_{size}"] = attempts_recall(attempts, surfaced, require_all=True)["recall"]
        metrics["attempts"] = len(attempts)
        if sizes:
            breakdown = attempts_recall(attempts, {names[r.account] for r in ranked[:sizes[0]]})
            metrics["attempt_kind_breakdown"] = breakdown["kind_breakdown"]

    return metrics


def write_run(
    out_root: str | Path,
    *,
    run_name: str,
    dataset_entry: dict,
    params: dict,
    metrics: dict,
    queue_path: Path,
    notes: str,
) -> Path:
    """A run directory that regenerates its own report: the bundle plus the queue artefact."""
    run_dir = Path(out_root) / run_name
    config = {
        "run": run_name,
        "signals": [s.name for s in SIGNALS],
        "weights": WEIGHTS,
        "params": params,
        "queue": str(queue_path.name),
    }
    write_bundle(
        run_dir,
        dataset={"id": "d1", "sha256": dataset_entry["sha256"], "path": dataset_entry["path"]},
        config=config,
        metrics=metrics,
        notes=notes,
    )
    (run_dir / "queue.csv").write_bytes(queue_path.read_bytes())
    return run_dir
