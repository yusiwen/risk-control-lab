# Lab 07 · measured result

One run on 2026-12-10 on the full stream, after the base fix described at the end. Reproduce with
`python3 -m online`; the run directory is named from the dataset hash.

| | |
|---|---|
| dataset | D3, `creditcard.arff`, sha256 `fdaf12730d…`, 150,829,308 bytes |
| transactions | 284,807 over 284,807 unique instants, 2013-09-01 + seconds |
| fraud | 492 (0.1727%) |
| decisions | 113,923, on the last 40% of the stream |
| fitted on | 34,177 of 170,884 fit-window transactions (stride 5), 70 frauds in the sample |
| runtime | 4 s load, 8.6 s fit, 17.8 s total |
| **base edits** | **one** — see "the defect" below; this is the surface that broke the falsifier |

## The funnel

| outcome | decisions | share | frauds inside | fraud rate |
|---|---|---|---|---|
| approve | 82,596 | 72.5% | 4 | 0.0048% |
| challenge | 30,482 | 26.8% | 32 | 0.1050% |
| review | 720 | 0.63% | 11 | 1.5278% |
| decline | 125 | 0.11% | 85 | 68.0000% |

Layers: heavy model 113,168 (99.3%), rule 720, light model 35.

Two numbers have to be read together. **Recall of the flagged set is 128 of 132 frauds, or 97%** — the
funnel does not miss much. **The challenge rate is 26.8%**, and 0.105% of the challenged transactions
are fraudulent, so 99.9% of the step-ups are imposed on legitimate customers. That is the commercial
cost of this operating point, and it is the number a product owner negotiates, not the model's KS.

The layer distribution is the less comfortable finding: **the light model decided 35 of 113,923
transactions.** The heavy step was reached 99.3% of the time, so the gate that the funnel's whole shape
depends on is, in practice, open. The cause is calibration: the light model was fitted on 70 frauds,
over-predicts, and its scores sit above `light_low = 0.004` almost everywhere. An uncalibrated cheap
layer does not save a heavy layer's cost — it just adds its own.

## Latency

| | p50 | p95 | p99 | max |
|---|---|---|---|---|
| decision path (snapshot + assess + log) | 0.015 ms | 0.016 ms | 0.017 ms | 16.6 ms |
| write path (velocity update) | 0.005 ms | — | 0.006 ms | — |

The budget is 40 ms and p99 uses 0.04% of it. The measurement excludes network, excludes serialisation
to a downstream log, and runs single-threaded against a warm in-memory store; the max is a scheduling
outlier rather than a tail. What the number does support is narrow and worth stating: **the base's
point-lookup path is not what would stop this surface from meeting the budget** — after the fix, nothing
in the decision path is.

## The defect: a lookup that was a scan

`InMemoryFeatureStore.get` rebuilt a list of timestamps on every call:

```python
index = bisect.bisect_right([t for t, _ in series], parse_time(as_of).isoformat())
```

Bisect is logarithmic in the list it searches, and building that list is linear in the series. So the
read cost O(n), not O(log n). Measured on the pre-fix base, one decision's four-name snapshot:

| series length | read p50 | read p99 | write p50 |
|---|---|---|---|
| 1,000 | 0.049 ms | 0.058 ms | 0.052 ms |
| 4,000 | 0.195 ms | 0.209 ms | 0.201 ms |
| 16,000 | 0.943 ms | 0.967 ms | 0.942 ms |

Slope 0.062 µs per observation, which at 284,807 observations predicts **17.7 ms for the feature read
of a single decision** — 44% of the budget before any model runs, and the same cost again on the write.
Extrapolated over the stream that is roughly 59 minutes for the pass this run completed in 17.8 s.

Two surfaces had used this store without noticing. The review surface holds a few hundred observations
per subject; the batch surface reads monthly, where 46,000 observations per subject still cost 3 ms and
nobody was timing it. **The defect needed a 40 ms budget and a 284,807-observation series to become
visible, which is exactly the argument for building the strictest surface.**

The fix is to keep timestamps in a list parallel to the values:

| series length | read p50 before | read p50 after |
|---|---|---|
| 1,000 | 0.049 ms | 0.003 ms |
| 4,000 | 0.195 ms | 0.003 ms |
| 16,000 | 0.943 ms | 0.003 ms |

`rcf/tests/test_lookup_shape.py` guards it by asserting the *shape* — a series four times as long must
not cost more than 2.5 times as much — rather than an absolute duration that a loaded machine would
break. Against the old implementation that test measured a ratio of 3.83; against the new one, 1.00.

## The same-instant trap

The base answers as-of `<=`: an observation written at instant t is visible to a read at t. A decision
taken at the instant of its own event therefore has to write its aggregate effective at **t + 1 µs**,
or the transaction leaks into its own velocity and replay then disagrees with production while both look
correct. `online/velocity.py` owns that microsecond, `EFFECTIVE_LAG` names it, and
`online/tests/test_online.py` pins both halves: the write at t is visible (the trap is real), and the
write at t+1 µs is not (the fix works).

## Degradation, three faults

| fault | behaviour |
|---|---|
| feature store fails after 500 decisions | 7,435 of 8,000 decisions marked `feature-store`, velocity filled with zero, approve threshold dropped to 0.001; no exception reached the caller |
| heavy model fails after 500 decisions | 7,325 of 8,000 sent to `review` instead of falling through to approve; the light model's decline band still fires (135 decisions, 19.3% fraud) |
| configuration missing or inverted | process exits 2 in 36 ms, before the dataset is read; no transaction is scored |

Both degradation directions are chosen so that a broken dependency costs conversions rather than
losses: a degraded path may never approve more than the healthy one, and that ordering is enforced at
load rather than documented.

**The gap this exposed.** A degraded decision is not a function of (event, instant, store) alone — the
dependency that was missing is part of its input, and `rcf.decisions.replay` carries no such flag. So a
fault run cannot be replayed by the base's interface, and this lab skips it rather than reporting a
mismatch that is really a missing input. On the healthy path, replay reproduced **113,923 of 113,923**
decisions identically in 1.6 s.

## What this run cannot say

No entity key means no per-card velocity, no device fingerprint and no graph, so the funnel sees far
less than a real acquirer's. The fraud numbers demonstrate the machinery, not a deployable detector:
83,000 approvals carrying 4 missed frauds and 30,000 challenges at 0.1% precision is not an operating
point anyone would ship. Pricing what an attacker would have to spend to get under this threshold is the
next milestone, and it needs D4's semantic fields — these components are anonymous by construction.
