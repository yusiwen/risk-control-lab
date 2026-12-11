#!/usr/bin/env python3
"""Run the attack surface: registry, budgeted evasion, and the no-regression table."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from rcf.manifest import ManifestError, require  # noqa: E402
from attack.__main__ import main as attack_main  # noqa: E402


def main() -> int:
    try:
        require("d4")
    except ManifestError:
        print("D4 is not fetched yet. Run:")
        print()
        print("    python3 scripts/fetch_datasets.py d4")
        print("    unzip -o data/d4/baf-suite.zip Base.csv -d data/d4")
        print()
        print("It is 558 MB compressed, 213 MB extracted. Only Base.csv is needed: the variants are")
        print("for drift work, not for the attack surface.")
        return 0
    base = ROOT / "data" / "d4" / "Base.csv"
    if not base.exists():
        print(f"the archive is on disk but {base} is not extracted. Run:")
        print()
        print("    unzip -o data/d4/baf-suite.zip Base.csv -d data/d4")
        return 0
    return attack_main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
