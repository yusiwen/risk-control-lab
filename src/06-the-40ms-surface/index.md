# Chapter 6 · In-flight: spending the 40 milliseconds

> **Status**: written. Every number comes from `labs/lab07-inflight/report.md`, on the full D3 stream
> (284,807 transactions, 492 of them fraud).

## The question it answers

A hundred-millisecond request loses most of its budget to the gateway, the downstream calls and the
network. What is left, and how is it allocated?

The allocation is the design. Whatever the budget is, most of it is already spent before the decision
layer is reached, and the layer's job is to spend the remainder on a bounded number of lookups and one
model — never on a join, never on an aggregation, and never on anything whose cost grows with the data.

## The budget table

An honest table for a payment authorisation, with the numbers you would actually measure:

| stage | budget | what breaks it |
|---|---|---|
| gateway, TLS, auth | 15 ms | a synchronous call to a permissions service |
| downstream checks | 20 ms | a "quick" balance lookup with no timeout |
| network jitter (reserve) | 15 ms | p99 chasing at the expense of p50 |
| **the decision** | **30–50 ms** | a feature that aggregates, a model that loads, a log write on the hot path |

Overrunning this is an incident, not slowness: the acquirer's timeout turns a decision into a decline,
so exceeding the budget converts a risk decision into an availability one. That is why the number is a
constraint on the architecture rather than a target to optimise after the fact.

On the replayed stream, the decision path measures **0.017 ms at p99** against a 40 ms budget — 0.04% of
it. That number is worth almost nothing on its own, and it is worth a lot next to the number that came
before it: 17.7 ms, measured on the same path, from a defect that only a budget could reveal.

## Three feature classes, and the rule that separates them

- **In-request** — computed from the event itself. Free, no consistency question.
- **Near-line** — a point lookup against state maintained from the stream: velocity, counters, last-seen.
- **Offline** — anything whose staleness is tolerated: model coefficients, customer history, list
  memberships.

The rule that makes the budget: **no aggregation and no join on the hot path.** A window aggregate is
computed when the transaction is written, not when the decision is taken, so the decision reads a value
rather than deriving one.

That rule has a sharp consequence, and it is the trap this chapter most wants to leave behind. The base
answers as-of `<=`: a value written at instant t is visible to a read at t. So a decision taken at the
instant of its own event must write its aggregate effective at **t + 1 µs**. Write it at t and the
transaction enters its own velocity — and the failure is invisible, because the offline numbers simply
look good. Worse, replay then disagrees with production while both look correct: replay reads the store
afterwards, sees the same row, and computes the same wrong feature.

`EFFECTIVE_LAG` is that microsecond, named and tested. The test asserts both halves: a write at t *is*
visible at t (so the trap is real), and a write at t + 1 µs *is not* (so the fix works).

## The funnel

Lists, then hard rules, then a light model, then a heavy model — and the heavy model is reached only by
the band where the light model is uninformative. The shape exists so that most traffic takes the
cheapest path; if it does not, the funnel is decoration.

What the run shows is exactly the failure mode of that sentence. On 113,923 decisions the light model
decided **35** — 0.03% — so the heavy step was reached 99.3% of the time. The gate was open. The cause
was calibration: the light model was fitted on 70 frauds, over-predicted, and its scores sat above the
approve threshold almost everywhere. **An uncalibrated cheap layer does not save the heavy layer's cost;
it just adds its own.** Before blaming the funnel's shape, check that its first layer is calibrated.

## Four outcomes, and the price of the third

Allow, challenge, block, review — and `challenge` is the one that matters commercially, because a step-up
authentication costs a conversion. A funnel with two outcomes cannot express the trade, so it ends up
optimising the wrong loss.

| outcome | decisions | share | fraud rate inside |
|---|---|---|---|
| allow | 82,596 | 72.5% | 0.0048% |
| challenge | 30,482 | 26.8% | 0.1050% |
| review | 720 | 0.63% | 1.5278% |
| block | 125 | 0.11% | 68% |

Read the first two columns together: the flagged set catches 128 of 132 frauds (97% recall), and the
challenge rate is **26.8%** at a 0.1% fraud rate inside it. Every thousand step-ups include about one
fraud and 999 legitimate customers. That ratio is the operating point, and it is negotiated with a
product owner, not with a model.

## The degradation path

Three dependencies can fail, and each has an answer fixed in advance rather than improvised at 3 a.m.:

| fault | declared behaviour |
|---|---|
| feature store fails | velocity takes its declared fill, the light model runs alone, the approve threshold **drops** |
| heavy model fails | the band it would have decided goes to `review`, not to `approve` |
| policy fails to load | the process exits non-zero **before** reading the data; nothing is scored |

Both directions point the same way: a broken dependency must cost conversions, never losses. The
ordering is enforced where the file is parsed — a configuration whose degraded path approves more than
its healthy one is rejected — because a rule that lives only in a runbook is a rule nobody runs.

The third row is the one teams get wrong. An in-flight service that cannot load its policy is tempted to
fall back to "allow" so it does not take an outage; that is a silent policy change, and the outage it
avoids is cheaper than the one it causes. Fail closed, in 36 ms, with a message that says why.

## The defect, and what it took to find it

`InMemoryFeatureStore.get` bisected a list it rebuilt on every call:

```python
index = bisect.bisect_right([t for t, _ in series], parse_time(as_of).isoformat())
```

Bisect is logarithmic in the list it searches; building that list is linear in the series, so the read
was O(n). Two surfaces had used this store and neither noticed: the review surface holds a few hundred
observations per subject, and the batch surface reads monthly, where 46,000 observations per subject
still cost 3 ms and nothing was timing it.

At 284,807 observations, one decision's four-name read cost **17.7 ms** — 44% of the budget before any
model ran, with the same cost again on the write. Extrapolated over the stream, that is roughly 59
minutes for a pass that took 17.8 seconds after the fix.

| series length | read p50 before | read p50 after |
|---|---|---|
| 1,000 | 0.049 ms | 0.003 ms |
| 4,000 | 0.195 ms | 0.003 ms |
| 16,000 | 0.943 ms | 0.003 ms |

Three lessons, in order of how much they cost to learn:

1. **A budget is a test instrument.** Nobody would have looked at this read without a 40 ms number to
   compare it against. Two surfaces had already certified the store as fast enough.
2. **Fix the base, do not special-case the caller.** The temptation was a per-surface cache. That would
   have left the defect in place for the next caller and turned one bug into a family of them.
3. **Guard the shape, not the duration.** `rcf/tests/test_lookup_shape.py` asserts that a series four
   times as long must not cost 2.5 times as much per read. Against the old code that ratio measured
   3.83; against the new one, 1.00. A test asserting "under 1 ms" would have passed on a fast machine
   with the bug still in place.

This is the chapter where the repository's central claim finally paid a price. The first two surfaces
left `rcf/` untouched; the third needed a kernel change, and the honest record is that the base was
wrong — in performance, not in contract, but wrong in a way only the strictest surface could see.

## What the log cannot tell you yet

A degraded decision is not a function of (event, instant, store) alone: the dependency that was missing
is part of its input, and the replay interface carries no flag for it. So a fault run is not replayable
by this interface, and the lab skips it rather than reporting a mismatch that is really a missing input.

On the healthy path, replay reproduced **113,923 of 113,923** decisions identically in 1.6 s — outcome,
score and feature digest. That is the property worth paying for: not that the decision was right, but
that it can be recomputed and shown to be the same decision, months later, after the model and the data
have moved on.

## The test for the chapter

You should be able to state your budget as a table, name for each feature whether it is in-request,
near-line or offline, and say what your service does when each of its dependencies is gone — including
the one that makes it refuse to answer.
