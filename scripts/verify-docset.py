#!/usr/bin/env python3
"""Verify a markdown specification set: links, table shape, cross-references.

Usage:
    python3 verify-docset.py <dir> [--quiet]

Checks, in the order that catches the most common defects first:
  1. every relative markdown link resolves to a file in the set
  2. every table row has the same `|` count as its header (outside code fences)
     — a pipe written inside a cell silently adds a column
  3. every backticked NN reference and every NN-*.md mention names a file that exists
  4. reports file count and word count, so progress claims are counted, not felt

Exit code 1 when anything fails, so it can be a commit hook or a gate step.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

LINK = re.compile(r"\]\(([^)\s]+)")
NUMREF = re.compile(r"`(\d{2})`")
FILENAME = re.compile(r"\b(\d{2}-[a-z0-9-]+\.md)\b")


def check(root: Path) -> int:
    files = sorted(root.glob("*.md"))
    if not files:
        print(f"no markdown in {root}")
        return 1

    broken: list[tuple[str, int, str]] = []
    tables: list[tuple[str, int, int, int]] = []
    stale: list[tuple[str, int, str]] = []

    for f in files:
        lines = f.read_text(encoding="utf-8").splitlines()
        in_fence = False
        header_pipes: int | None = None
        for n, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue

            for m in LINK.finditer(line):
                target = m.group(1).split("#")[0]
                if not target or target.startswith(("http", "mailto:")):
                    continue
                if not (root / target).exists():
                    broken.append((f.name, n, target))

            for name in FILENAME.findall(line):
                if not (root / name).exists():
                    stale.append((f.name, n, name))
            for num in NUMREF.findall(line):
                if not any(p.name.startswith(num + "-") for p in files):
                    stale.append((f.name, n, f"`{num}`"))

            if stripped.startswith("|"):
                pipes = stripped.count("|")
                if header_pipes is None:
                    header_pipes = pipes
                elif pipes != header_pipes:
                    tables.append((f.name, n, pipes, header_pipes))
            else:
                header_pipes = None

    words = sum(len(f.read_text(encoding="utf-8").split()) for f in files)
    ok = True
    for label, rows in (("broken links", broken), ("ragged tables", tables), ("stale references", stale)):
        if rows:
            ok = False
            print(f"FAIL {label}: {len(rows)}")
            for row in rows:
                print("   ", row)
        else:
            print(f"ok   {label}: 0")
    print(f"files: {len(files)}   words: {words}")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(check(Path(sys.argv[1]).expanduser().resolve()))
