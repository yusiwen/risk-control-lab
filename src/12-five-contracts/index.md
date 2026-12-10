# Chapter 12 · Five contracts

This chapter is where the book lands. Everything designed in the previous parts converges on a small set
of **constraints**. Not a framework, not a plugin system — constraints, and they share one property:
**deferred, they force a rewrite.**

There is exactly one test for what belongs in the base: **would postponing this force a change to a
schema, a query path or a log format?** If yes, it goes in now. If it only needs a customer, it waits for
the second real use case.

The `rcf` package in this repository is the executable form of the five that pass that test.

## One: the event — what "something happened" looks like

`rcf/events.py`

One record: who, when, how much, in which currency, through which channel, against which counterparty,
plus a field that preserves the raw payload. Three surfaces read it: in-flight reads it once, batch
aggregates it, post-hoc rebuilds a timeline from it.

Two properties have to hold or everything downstream collapses:

- `event_time` is a **timezone-aware instant**, not a string. A naive timestamp is not a point in time.
- `to_record()` is **canonical**, so two equal events digest equal.

One detail deserves its own paragraph: `from_row` maps columns **by position**, not by name. The reason is
concrete — one of the public datasets used here has two columns both called `Account`, one for the payer
and one for the payee. Read by name, they collapse silently, and the resulting graph has half its edges
reversed while looking entirely plausible.

## Two: as-of features — what this value was, at that instant

`rcf/features.py`

The contract is not "store features". It is "answer what this value was at a past instant, and keep
answering the same thing after the underlying data changes".

Two implementations of one definition:

- `SqliteFeatureStore` — the offline path. Append-only observations, one row per observation, so a past
  answer can be reconstructed from the table alone.
- `InMemoryFeatureStore` — the online path. Preloaded, one bisect per field, which is the only shape that
  fits inside forty milliseconds.

`consistency_check` compares them on a grid of instants. **An online/offline skew is invisible until it
has already cost a quarter**, which is why the comparison belongs to the base rather than to a later
nice-to-have.

There is a second design decision here worth naming: values are stored as JSON, so `None`, `0`, `False`
and `""` remain distinguishable. **"The value is zero" and "we never observed this" are two different
facts**, and merging them lets a default value become a silent policy change. The code uses a `MISSING`
sentinel for the second one.

## Three: the decision log and replay — why this was declined

`rcf/decisions.py`

Each decision records the event id, the outcome, the score, the reasons, the **feature digest**, the
policy version and the instant. Replay means: feed those back through the same policy and the same store
and get the same outcome, the same score and the same digest. That property is testable, and it is
precisely why a large language model cannot sit on the decision path: the same input does not give the
same output, so replay fails at the root.

Replay fails for only three reasons, and the code distinguishes them:

1. the policy version changed — an intended change, which re-baselines the log;
2. a late observation was back-dated below the decision instant — a data defect, and the reason
   `decided_at` is recorded rather than inferred;
3. the decision was never reproducible — an unseeded random draw, a wall-clock read, a model call.

## Four: the evidence bundle — numbers come out of artefacts

`rcf/evaluation.py`

A bundle is a directory: `dataset.json`, `config.json`, `metrics.json`, `notes.md`. `render_report` reads
only that directory and **raises if a file is missing**.

That is how "the number in the report came out of an artefact" becomes a mechanism instead of a promise:
a sentence typed into prose has nowhere to live. Alongside it sits the operating point — every decision
metric quoted at a fixed false-decline rate, with AUC only ever as a diagnostic beside it.

## Five: the dataset manifest — an experiment may not touch data it cannot account for

`rcf/manifest.py`

`scripts/fetch_datasets.py` writes the manifest: URL, sha256, byte size, row count, columns, retrieval
time. The experiment entry point passes through `require()` first; no entry, no run.

The reason is that **reproducibility attaches to the hash, not to the download script.** Mirrors move and
licence pages change, but as long as the manifest exists, the run can be reproduced from the bytes it
names.

## One command for all five

```bash
python3 -m rcf.selftest
```

Five checks, two of them **negative controls**: they assert that the checkers themselves can fail. A
consistency check that has quietly lost the ability to disagree with itself is more dangerous than no
check at all, because it puts a green light on every step after it.

The next chapter is the last, and the only one that can refute this entire design.
