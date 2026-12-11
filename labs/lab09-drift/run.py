#!/usr/bin/env python3
"""Run the drift replay: one half-life attempt per policy version, and the honest fallback."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from rcf.manifest import ManifestError, require  # noqa: E402
from drift.__main__ import main as drift_main  # noqa: E402


def main() -> int:
    try:
        entry = require("d2")
    except ManifestError:
        print("D2 is not fetched yet. Run:")
        print()
        print("    python3 scripts/fetch_datasets.py d2")
        return 0
    record = next((f for f in entry["files"] if f["path"].endswith(".csv")), None)
    if record is None:
        print("the manifest entry for d2 has no csv")
        return 1
    if not (ROOT / record["path"]).exists():
        print(f"{record['path']} is in the manifest but not on disk. Run:")
        print()
        print("    python3 scripts/fetch_datasets.py d2")
        return 0
    return drift_main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
