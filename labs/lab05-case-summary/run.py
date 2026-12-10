#!/usr/bin/env python3
"""Summarise the top case, verify it, then try to sneak two bad summaries past the gate."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from rcf.manifest import ManifestError, require  # noqa: E402
from review.aggregate import build_index, load  # noqa: E402
from review.case import build  # noqa: E402
from review.patterns import parse  # noqa: E402
from review.queue import rank  # noqa: E402
from review.signals import DEFAULT_PARAMS, percentile_threshold  # noqa: E402
from review.summarise import Sentence, render, verify  # noqa: E402


def main() -> int:
    try:
        entry = require("d1")
    except ManifestError:
        print("D1 is not fetched yet. Run: python3 scripts/fetch_datasets.py d1")
        return 0

    trans = next(f for f in entry["files"] if f["path"].endswith("Trans.csv"))
    dataset = load(ROOT / trans["path"])

    # A smaller ledger than Lab 04 for the same reason: this lab is about the summary, not the scan.
    index = build_index(dataset)
    params = dict(DEFAULT_PARAMS)
    amounts = [index.out_amount[a] for a in range(index.n_accounts) if index.out_count[a] >= params["large_flow_min_txns"]]
    params["large_flow_min"] = round(percentile_threshold(amounts, 99.9), 2)
    ranked = rank(index, params)

    patterns = next((f for f in entry["files"] if f["path"].endswith("Patterns.txt")), None)
    attempts = parse(ROOT / patterns["path"]) if patterns and (ROOT / patterns["path"]).exists() else []

    case = build(ranked[0], dataset, index, attempts=attempts)
    summary = render(case)
    report = verify(summary, case)

    print(f"== case {case.name} (score {case.score}, novel={case.novel}) ==")
    for sentence in summary.sentences:
        print()
        print(" ", sentence.text)
        print("   cites:", ", ".join(sentence.pointers))
    print()
    print("== verifier ==")
    print(" ", report)
    if not report.ok:
        return 1

    print()
    print("== now try to get a bad summary past the same gate ==")
    bad = render(case)
    bad.producer = "hand-written"
    bad.sentences[0] = Sentence(
        f"Account {case.name} sent 900,000 transfers to 41,000 payees.",
        ("agg:out_count", "agg:out_distinct"),
    )
    bad.sentences.append(Sentence("This is almost certainly a mule network.", ()))
    bad.sentences.append(Sentence("Peer percentile is 99.", ("agg:peer_percentile",)))

    verdict = verify(bad, case)
    print(" ", verdict)
    print()
    print("  three different failures, one gate:")
    print("   - the counts are invented (untraced-number)")
    print("   - the opinion has no field behind it (no-pointer)")
    print("   - the percentile cites a field that does not exist (bad-pointer)")
    print()
    print("  A summary that fails this is not a worse summary. It is not a summary,")
    print("  and the case object is what makes that decidable without reading the prose.")
    return 0 if report.ok and not verdict.ok else 1


if __name__ == "__main__":
    sys.exit(main())
