#!/usr/bin/env python3
"""Build a review queue from the AMLworld ledger.

    python3 -m review --dataset d1                 # the full 5.08 million transfers
    python3 -m review --dataset d1 --limit 200000  # a smoke run
    python3 -m review --report <run dir>           # regenerate the report from a bundle

Two of the three steps here are base code. The manifest refuses data it cannot account for, and
the bundle is written through `rcf.evaluation` so the numbers in the report come out of files
rather than out of this script's stdout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from rcf.evaluation import render_report
from rcf.manifest import require

from .aggregate import build_index, load
from .case import build as build_case
from .patterns import parse
from .queue import evaluate, rank, write_queue, write_run
from .signals import DEFAULT_PARAMS, SIGNALS, percentile_threshold
from .summarise import render, verify

ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = ROOT / "review_runs"


def _file_ending(entry: dict, suffix: str) -> dict | None:
    for record in entry["files"]:
        if record["path"].endswith(suffix):
            return record
    return None


def _transaction_file(entry: dict) -> dict:
    record = _file_ending(entry, "Trans.csv")
    if record is None:
        raise SystemExit("the manifest entry for d1 has no transaction file")
    return record


def _config_key(params: dict) -> str:
    payload = json.dumps(params, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()[:8]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", default="d1")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--out", default=str(OUT_ROOT))
    parser.add_argument("--summaries", type=int, default=25, help="how many cases to summarise and verify")
    parser.add_argument("--report", default=None, help="render the report from an existing run directory")
    args = parser.parse_args(argv)

    if args.report:
        print(render_report(args.report))
        return 0

    entry = require(args.dataset)          # the base's gate; no manifest entry, no run
    trans = _transaction_file(entry)
    source = ROOT / trans["path"]
    if not source.exists():
        raise SystemExit(f"{source} is in the manifest but not on disk; run scripts/fetch_datasets.py {args.dataset}")

    started = time.time()
    dataset = load(source, limit=args.limit)
    print(f"loaded {len(dataset):,} transfers across {len(dataset.names):,} accounts "
          f"in {time.time() - started:.1f}s")

    started = time.time()
    index = build_index(dataset)
    print(f"indexed in {time.time() - started:.1f}s: "
          f"{index.laundering_rows:,} laundering transfers touching "
          f"{sum(index.is_laundering):,} accounts")

    params = dict(DEFAULT_PARAMS)
    amounts = [index.out_amount[a] for a in range(index.n_accounts) if index.out_count[a] >= params["large_flow_min_txns"]]
    params["large_flow_min"] = round(percentile_threshold(amounts, 99.9), 2)

    ranked = rank(index, params)
    patterns_record = _file_ending(entry, "Patterns.txt")
    attempts = []
    if patterns_record is not None:
        patterns_path = ROOT / patterns_record["path"]
        if patterns_path.exists():
            attempts = parse(patterns_path)
    metrics = evaluate(ranked, index, attempts=attempts, names=dataset.names)

    # The summary gates from `08`: every displayed sentence carries a pointer, every number traces
    # to a cited field. Measured on the top of the queue, which is the part a reviewer reads.
    reports = []
    sample = None
    for row in ranked[: args.summaries]:
        case = build_case(row, dataset, index, attempts=attempts)
        summary = render(case)
        report = verify(summary, case)
        reports.append(report)
        if sample is None:
            sample = (summary, report)
    metrics["summaries"] = len(reports)
    metrics["summaries_displayable"] = sum(1 for report in reports if report.ok)
    metrics["pointer_coverage_min"] = round(min((r.pointer_coverage for r in reports), default=1.0), 4)
    metrics["summary_findings"] = sum(len(r.findings) for r in reports)

    run_name = f"{args.dataset}-{trans['sha256'][:10]}-p{_config_key(params)}"
    if args.limit:
        run_name += f"-limit{args.limit}"
    queue_path = Path(args.out) / run_name / "queue.csv"
    write_queue(queue_path, ranked, index, dataset.names)

    notes = (
        "Discovery run over the AMLworld HI-Small ledger. Account labels are generous: an account "
        "counts as positive if it appears on either side of a transaction the dataset marks as "
        "laundering, so the figure is 'touched a laundering transfer', not 'is a mule'. Signal "
        "parameters were set from the shape of the data before anything was scored; none of them "
        "was tuned against the labels."
    )
    run_dir = write_run(
        args.out,
        run_name=run_name,
        dataset_entry=trans,
        params=params,
        metrics=metrics,
        queue_path=queue_path,
        notes=notes,
    )

    families = {s.family for s in SIGNALS}
    produced = {family: metrics.get(f"{family}_candidates", 0) for family in sorted(families)}
    print()
    print(f"queue  : {run_dir / 'queue.csv'}")
    print(f"bundle : {run_dir}")
    print(f"families with candidates: {produced}")
    print()
    print(render_report(run_dir))

    if sample:
        summary, report = sample
        print("\n== how the top case reads ==")
        for sentence in summary.sentences:
            print("  -", sentence.text)
            print(f"    cites: {', '.join(sentence.pointers)}")
        print("\n  verifier:", report)

    # The M1 falsifier: fewer than two discovery methods producing candidates means the
    # plumbing is broken, not the ranking. It is asserted on the full ledger only — a smoke run
    # over a slice of the first 200k rows has not seen enough structure for the graph signals
    # to fire, and failing there would teach a reader to ignore the exit code.
    if args.limit is None and sum(1 for count in produced.values() if count) < 2:
        print("\nFAIL: fewer than two discovery families produced candidates", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
