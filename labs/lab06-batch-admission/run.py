#!/usr/bin/env python3
"""Run the batch admission surface: as-of features, a scorecard, calibration and vintages."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from rcf.manifest import ManifestError, require  # noqa: E402
from admission.__main__ import main as admission_main  # noqa: E402


def main() -> int:
    try:
        require("d2")
    except ManifestError:
        print("D2 is not fetched yet. Run:")
        print()
        print("    python3 scripts/fetch_datasets.py d2")
        print()
        print("It is 1.6 GB. The lab reads the whole file: the split needs applications from")
        print("both sides of 2015, and the export is sorted newest-first.")
        return 0
    return admission_main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
