# risk-control-lab

Planning set and three proofs of concept for **one risk-control base serving three decision
surfaces**: a sub-100 ms online decision, a batch admission decision, and a human case-review queue.

The question the repository exists to answer is not "can each be built" — it is whether one set of
constraints survives all three latencies without the second surface rewriting the first.

**Status: specification complete, execution at zero.** No POC has been run, no model has been trained,
and no threshold in `08` has been calibrated. Every number marked `provisional` is a guess waiting for
a run.

## Start here

[`INDEX.md`](INDEX.md) — read order, the four verdicts, and the conventions (numbers live in one file;
provisional means provisional; external facts carry a probe date).

| path | what it holds |
|---|---|
| `00` – `10` | one question per file: naming, taxonomy, the three surfaces, the shared base, datasets, scope, evaluation, roadmap, decisions |
| `poc/` | empty by design; the intended layout is in `poc/README.md` |
| `scripts/fetch_datasets.py` | fetches the four vetted datasets and writes `data/manifest.json` |
| `scripts/verify-docset.py` | link, table-shape and cross-reference gate: `python3 scripts/verify-docset.py .` |
| `WORKING-RULES.md` | the five non-negotiables and the layout |

## Data is not in this repository

Bytes land in `data/`, which is gitignored. What is committed is `data/manifest.json`: URL, sha256,
byte size, row count, columns and retrieval time per file. The rule the scripts enforce is that an
experiment may not touch a dataset without a manifest entry.

The four datasets keep their own terms, stated per dataset in `06-datasets.md`. One of them matters
outside this repository: the Bank Account Fraud suite is **CC BY-NC-SA 4.0**, so it is
non-commercial, and nothing built on it inherits this repository's assumptions about reuse.

To reproduce the cache:

```bash
python3 scripts/fetch_datasets.py --check     # credential state; none is needed today
python3 scripts/fetch_datasets.py all         # ~1.2 GB compressed, ~2.0 GB unpacked
```

## Scope of what is claimed

Public data cannot prove adversarial robustness, validate reject inference, or establish regulatory
acceptance. `06` lists those gaps and `08` states which claims are forbidden, including the ones this
repository would find flattering. The adversarial work here prices evasion; it does not score it.
