#!/usr/bin/env python3
"""Read the dataset manifest, verify it against the bytes, and explain itself when absent."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from rcf.manifest import ManifestError, load, summary, verify  # noqa: E402

EXAMPLE = """
一份清单条目长这样（这里只列结构，数字来自真实抓取）：

  {
    "d3": {
      "name": "ULB credit card fraud (OpenML 1597)",
      "licence": "Public (OpenML record)",
      "files": [
        {"path": "data/d3/creditcard.arff", "bytes": 150829308,
         "rows": 284807, "column_count": 31,
         "sha256": "fdaf1273…", "retrieved_at": "2026-12-10T17:31:27+0800"}
      ]
    }
  }

生成它的命令：python3 scripts/fetch_datasets.py d3
"""


def main() -> int:
    try:
        manifest = load()
    except ManifestError as exc:
        print(exc)
        print(EXAMPLE)
        return 0

    print(summary(manifest))
    print()
    problems = verify(manifest=manifest)
    if problems:
        print(f"{len(problems)} 处不一致：")
        for problem in problems:
            print("  -", problem)
        return 1
    print("清单与磁盘上的字节一致。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
