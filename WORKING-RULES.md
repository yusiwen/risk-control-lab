# Working rules for this repository

Read `INDEX.md` first. When the documents and the code disagree, **the documents win** until someone
amends them and records it in `10-decisions.md`.

These rules live here rather than in `AGENTS.md` because that path is a protected agent-instruction file
in this environment and requires a separate approval to write. If that approval is ever given, this file
moves there and this note disappears.

## Non-negotiables

1. **No data without a manifest entry.** A dataset enters an experiment only through a fetch step that
   recorded URL, sha256, byte size, retrieval time, row count and columns. Bytes live in `data/`, which
   is gitignored.
2. **No metric without an operating point and a split definition.** A number quoted without the
   threshold it was taken at, and the split it was taken on, is not a result. `08-evaluation.md` defines
   both; `provisional` thresholds are arguments, not findings.
3. **Every decision must replay.** Same input, same code, same policy version, same output — across
   runs and across processes. Anything that cannot satisfy this (an LLM call, a random seed without a
   recording, a wall-clock read) does not belong on a decision path.
4. **Numbers come out of evidence bundles.** Not out of a notebook cell, not out of a probe script, not
   out of a chat transcript. A probe is a decision aid; the bundle is the record.
5. **Surfaces do not edit the base.** A surface that needs a kernel change means the base was wrong:
   fix the base, and add a row to `10-decisions.md` naming the defect.

## Layout

```
README.md             the public entry point: what this is, how to verify, how it is licensed
INDEX.md              the specification set's entry point and read order
00..10                the specification set, one question per file
WORKING-RULES.md      this file
src/                  the book (mdBook source); book/ is the generated site
rcf/                  the base: five contracts, stdlib only
rcf/tests/            the contract tests
review/               the first surface: discovery, ranking, the case queue
review/tests/         signals, structure and ranking tests
labs/                 four labs; three run with no dataset
scripts/              gate.py, verify.sh, fetch_datasets.py, verify-docset.py
data/                 gitignored dataset cache plus manifest.json
review_runs/          gitignored run artefacts; the report is committed, the queue is not
```

## Gate before every commit

```bash
python scripts/verify-docset.py .
```

It checks link resolution, table shape and stale cross-references, and exits non-zero on any of them.
A link checker alone would pass over a broken table, which is the defect this set is most exposed to.

## Language

English in documents, code comments, docstrings and commit messages. Chinese only in a same-structure
mirror of this set, if one is ever requested, and never mixed into these files.

## Commit messages

Subject in the imperative, body saying what moved and why. A commit that changes a threshold must name
the run that justified it.
