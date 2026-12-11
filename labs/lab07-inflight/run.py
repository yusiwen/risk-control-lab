#!/usr/bin/env python3
"""Run the in-flight surface: the funnel, the latency, the log, the replay, the faults."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from rcf.manifest import ManifestError, require  # noqa: E402
from online.__main__ import main as online_main  # noqa: E402


def main() -> int:
    try:
        require("d3")
    except ManifestError:
        print("D3 is not fetched yet. Run:")
        print()
        print("    python3 scripts/fetch_datasets.py d3")
        print()
        print("It is 150 MB. The lab replays the whole stream: the latency question is about how the")
        print("feature read behaves at the end of a long series, and a short stream does not ask it.")
        return 0
    return online_main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
