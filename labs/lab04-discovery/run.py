#!/usr/bin/env python3
"""Smoke run of the review surface on the D1 ledger.

The lab is a thin wrapper on purpose: the pipeline lives in `review/`, and this script exists to
be the thing a reader types first. It runs 200,000 rows by default — enough to see the shape and
to watch both signal families produce candidates, small enough to finish while you are reading.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from rcf.manifest import ManifestError, require  # noqa: E402
from review.__main__ import main as review_main  # noqa: E402


def main() -> int:
    try:
        require("d1")
    except ManifestError:
        print("D1 is not fetched yet. Run:")
        print()
        print("    python3 scripts/fetch_datasets.py d1")
        print()
        print("then run this lab again. The other three labs need no data; this one is the")
        print("one that reads a 5-million-row ledger, because a review queue with no queue")
        print("in it would teach nothing.")
        return 0
    return review_main(["--dataset", "d1", "--limit", "200000"])


if __name__ == "__main__":
    sys.exit(main())
