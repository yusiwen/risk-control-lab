#!/usr/bin/env python3
"""The book's quality gate: is the structure intact, and do the claims still match the files?

`scripts/verify.sh` is the entry point; this is the part that can fail for a reason.

Five checks, in the order that catches the most common defect first:

1. **Links resolve** — every relative `[text](target)` points at a file this repository has.
2. **Table shape** — every row of a table has the same pipe count as its header. A pipe written
   inside a cell silently adds a column, and the rendered table then lies about its own structure.
3. **No placeholders** — TODO, TBD, FIXME, lorem ipsum. In a book these are indistinguishable from
   finished prose once rendered, which is exactly why they are banned rather than tolerated.
4. **SUMMARY covers the tree** — every chapter directory is listed, every listed file exists. A
   chapter nobody links is a chapter nobody reads; a link to a missing file breaks the build.
5. **Progress table in sync** — the block in `src/index.md` must equal what this script renders now,
   so "how much is written" cannot be hand-edited into optimism.

What it does not do: it cannot tell whether a chapter is *good*, whether a claim is true, or whether
an outline labelled 提纲 has secretly become a real chapter three revisions ago.

Usage:
  python3 scripts/gate.py              five checks, verbose
  python3 scripts/gate.py --quiet      one line per check
  python3 scripts/gate.py --progress   rewrite the progress block in src/index.md
  python3 scripts/gate.py --selftest   prove the gate can fail, using a broken fixture
"""
from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)")
HEADING = re.compile(r"^(#+)\s+(.*)$")
CJK = re.compile(r"[\u4e00-\u9fff]")
PLACEHOLDERS = ("TODO", "TBD", "FIXME", "lorem ipsum", "XXX:")
PROGRESS_START = "<!-- progress:start -->"
PROGRESS_END = "<!-- progress:end -->"
WRITTEN_MIN_CJK = 600


def cjk_count(text: str) -> int:
    return len(CJK.findall(text))


def chapter_dirs(src: Path) -> list[Path]:
    return sorted(p for p in src.iterdir() if p.is_dir() and re.match(r"\d{2}-", p.name))


def prose_of(path: Path) -> str:
    """Body text without the title line, so a long heading does not look like prose."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    return "\n".join(lines)


def check_links(src: Path) -> list[str]:
    problems = []
    for page in sorted(src.rglob("*.md")):
        for number, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
            for target in LINK.findall(line):
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                clean = target.split("#")[0]
                if not clean:
                    continue
                resolved = (page.parent / clean).resolve()
                if resolved.is_dir():
                    resolved = resolved / "index.md"
                if not resolved.exists():
                    problems.append(f"{page.relative_to(src)}:{number}: link to missing {target}")
    return problems


def check_tables(src: Path) -> list[str]:
    problems = []
    for page in sorted(src.rglob("*.md")):
        header_pipes = None
        for number, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if not stripped.startswith("|"):
                header_pipes = None
                continue
            pipes = stripped.count("|")
            if header_pipes is None:
                header_pipes = pipes
            elif pipes != header_pipes:
                problems.append(f"{page.relative_to(src)}:{number}: {pipes} pipes, header has {header_pipes}")
    return problems


def check_placeholders(src: Path) -> list[str]:
    problems = []
    for page in sorted(src.rglob("*.md")):
        text = page.read_text(encoding="utf-8")
        for token in PLACEHOLDERS:
            if token in text:
                problems.append(f"{page.relative_to(src)}: placeholder {token!r}")
    return problems


def check_summary(src: Path) -> list[str]:
    summary = src / "SUMMARY.md"
    if not summary.exists():
        return ["src/SUMMARY.md is missing"]
    text = summary.read_text(encoding="utf-8")
    problems = []
    listed = {target.split("#")[0] for target in LINK.findall(text)}
    for target in sorted(listed):
        if not (src / target).exists():
            problems.append(f"SUMMARY.md lists {target}, which does not exist")
    chapter_pages = {f"{d.name}/index.md" for d in chapter_dirs(src)}
    for page in sorted(chapter_pages - listed):
        problems.append(f"SUMMARY.md does not list the chapter {page}")
    return problems


def progress_block(src: Path) -> str:
    chapters = chapter_dirs(src)
    rows = []
    for directory in chapters:
        page = directory / "index.md"
        text = prose_of(page) if page.exists() else ""
        chars = cjk_count(text)
        rows.append((directory.name, chars, chars >= WRITTEN_MIN_CJK))
    written = sum(1 for _, _, done in rows if done)
    total_chars = sum(chars for _, chars, _ in rows)
    average = total_chars // len(rows) if rows else 0
    lines = [
        "| 项 | 值 |",
        "|---|---|",
        f"| 章节 | {len(rows)} 章，其中 {written} 章有正文、{len(rows) - written} 章为提纲 |",
        f"| 正文汉字 | {total_chars:,}（平均 {average:,} 字/章，目标深度 5,000 字/章） |",
        f"| 有正文的章节 | {', '.join(name.split('-')[0] for name, _, done in rows if done) or '无'} |",
        f"| 仍为提纲的章节 | {', '.join(name.split('-')[0] for name, _, done in rows if not done) or '无'} |",
    ]
    return "\n".join(lines)


def check_progress(src: Path) -> list[str]:
    index = src / "index.md"
    if not index.exists():
        return ["src/index.md is missing"]
    text = index.read_text(encoding="utf-8")
    if PROGRESS_START not in text or PROGRESS_END not in text:
        return ["src/index.md has no progress block markers"]
    current = text.split(PROGRESS_START, 1)[1].split(PROGRESS_END, 1)[0].strip()
    expected = progress_block(src).strip()
    if current != expected:
        return ["the progress block in src/index.md is out of sync; run: python3 scripts/gate.py --progress"]
    return []


CHECKS = (
    ("links resolve", check_links),
    ("table shape", check_tables),
    ("no placeholders", check_placeholders),
    ("SUMMARY covers the tree", check_summary),
    ("progress in sync", check_progress),
)


def run(src: Path, quiet: bool) -> int:
    failed = 0
    for name, check in CHECKS:
        problems = check(src)
        if problems:
            failed += 1
            print(f"FAIL {name}")
            for problem in problems[:15]:
                print(f"     {problem}")
            if len(problems) > 15:
                print(f"     … and {len(problems) - 15} more")
        elif not quiet:
            print(f"ok   {name}")
    chapters = chapter_dirs(src)
    written = sum(1 for d in chapters if cjk_count(prose_of(d / "index.md")) >= WRITTEN_MIN_CJK if (d / "index.md").exists())
    print(f"\n{len(chapters)} chapters, {written} written, {sum(cjk_count(p.read_text(encoding='utf-8')) for p in src.rglob('*.md')):,} CJK characters in src/")
    return 1 if failed else 0


def write_progress(src: Path) -> int:
    index = src / "index.md"
    text = index.read_text(encoding="utf-8")
    if PROGRESS_START not in text or PROGRESS_END not in text:
        print("src/index.md has no progress markers")
        return 1
    head, rest = text.split(PROGRESS_START, 1)
    _, tail = rest.split(PROGRESS_END, 1)
    block = f"{PROGRESS_START}\n{progress_block(src)}\n{PROGRESS_END}"
    index.write_text(head + block + tail, encoding="utf-8")
    print("progress block rewritten")
    return 0


def selftest() -> int:
    """Build a tree with one defect per check; every check must report it."""
    with tempfile.TemporaryDirectory() as scratch:
        src = Path(scratch) / "src"
        (src / "01-broken").mkdir(parents=True)
        (src / "index.md").write_text(f"# 序言\n\n{PROGRESS_START}\nstale\n{PROGRESS_END}\n")
        (src / "SUMMARY.md").write_text("# Summary\n\n- [第 1 章](01-broken/index.md)\n")
        (src / "01-broken/index.md").write_text(
            "# 第 1 章\n\n"
            "TODO 这里还没写\n\n"
            "[断链](missing.md)\n\n"
            "| a | b |\n|---|---|\n| 1 | 2 | 3 |\n"
        )
        (src / "02-unlisted").mkdir()
        (src / "02-unlisted/index.md").write_text("# 第 2 章\n\n正文\n")

        expected = {
            "links resolve": "missing.md",
            "table shape": "pipes",
            "no placeholders": "TODO",
            "SUMMARY covers the tree": "does not list",
            "progress in sync": "out of sync",
        }
        failures = 0
        for name, check in CHECKS:
            problems = " ".join(check(src))
            if expected[name] in problems:
                print(f"ok   selftest: {name} can fail")
            else:
                print(f"FAIL selftest: {name} did not detect its defect (got {problems!r})")
                failures += 1
        return 1 if failures else 0


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return selftest()
    if "--progress" in argv:
        return write_progress(SRC)
    return run(SRC, quiet="--quiet" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
