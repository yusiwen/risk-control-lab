# Lab 07 · The 40 ms surface

**The question**: can the same base answer a decision inside the budget, log it so that it replays, and
degrade in a declared way when a dependency is gone?

```bash
python3 scripts/fetch_datasets.py d3        # 150 MB, anonymous
python3 labs/lab07-inflight/run.py          # about 20 s on the full stream
python3 labs/lab07-inflight/run.py --benchmark-lookup   # the defect this lab found
```

## What it runs

1. **D3 replayed as an ordered stream.** 284,807 transactions, 492 of them fraud. The export carries
   integer seconds and no entity key, so the sub-second order is reconstructed from row order and
   velocity is portfolio-level. Both are findings, declared at the top of `online/stream.py`.
2. **A three-layer funnel.** A rule on the amount band, a light model on eight features, a heavy model
   on thirty-two reached only by the band where the light model is uninformative.
3. **Latency, measured on the synchronous path** — snapshot, assess, log append — with the write path
   reported separately because in production it is asynchronous.
4. **A replay of every decision** from the event, the instant and the store.

## The defect it found

`InMemoryFeatureStore` rebuilt its list of timestamps on every read, so a lookup cost time proportional
to the series length. Two surfaces had used it without noticing — the review surface holds hundreds of
observations per subject, the batch surface reads monthly. At 284,807 observations one four-name read
cost **17.7 ms** of a 40 ms budget, measured as a slope of 0.06 µs per observation and extrapolated from
a 16,000-observation fixture.

`python3 labs/lab07-inflight/run.py --benchmark-lookup` reproduces the measurement. After the fix the
same read costs 0.003 ms and the slope is flat; `rcf/tests/test_lookup_shape.py` asserts the shape
rather than a duration, so a regression fails on a fast machine and a slow one alike.

## What to look at

- `metrics.json` — `latency_ms`, the outcome and layer distributions, and `fraud_by_outcome`, which is
  where the funnel's real price shows up.
- `decisions.jsonl` — one line per decision, with the feature digest that makes replay possible.
- `python3 labs/lab07-inflight/run.py --fault store` — the same stream with the feature store failing
  after 500 decisions. Nothing raises; every decision is marked and the approve threshold drops.

## What it cannot say

There is no entity key in this export, so there is no per-card velocity, no device fingerprint, and no
graph. The funnel therefore sees a weaker feature set than a real acquirer's, and its numbers should be
read as a demonstration of the machinery rather than as a fraud model. The evasion work — what it costs
an attacker to get under the threshold — is the next milestone, and needs the semantic feature space in
D4 rather than these anonymous components.
