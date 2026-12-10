# 02 — Direction A: the sub-100 ms decision surface

The surface where a decision must be returned inside the request. Latency is the architectural
constraint; everything else follows from it.

## Shape

Opposition is active: every policy you ship is a question the opponent will answer. The real failure
mode is not "the model is inaccurate" but "the policy was bypassed and nobody noticed". A leading
indicator table (below) exists because loss alone reports the bypass weeks late.

Budget: the whole call is 100 ms; strip gateway, downstream and network and the decision itself has
30–50 ms. That budget rules out cross-service aggregation, LLM inference, and most ensemble stacks
before a single line is written.

## Layers

**Features, three classes, never mixed:**

| class | source | constraint |
|---|---|---|
| in-request | fields on this request (amount, BIN, device fingerprint, geography) | computed inline, no lookup |
| near-line | Redis or local cache (last N events, 1 h frequency, accounts per device) | point lookup only, O(1) |
| offline | profile, historical risk grade | streaming update, small staleness tolerated |

**Online only allows point lookups. Any aggregation, scan or join is precomputed offline.** Most
latency incidents in this layer are one engineer adding a `count(*)` or a cross-table join to the hot
path, months after the design was correct.

**The decision is a funnel, not a parallel ensemble:**

```
list / blocklist hit -> hard rules (device, velocity, geo jump)
      -> candidate set
light model score (GBDT, 20-50 features)
      -> suspicious band
heavy model or graph features (top ~5% of traffic only)
      -> allow / challenge / block / manual review
```

The funnel exists so that the overwhelming majority of traffic takes the cheapest path. The common
error is routing all traffic to the heavy model for accuracy; latency collapses and the metric moves in
the third decimal.

**"Challenge" is a first-class outcome, not an error.** Step-up authentication costs less than a block
and is safer than an allow. It must be measured as its own rate and its own post-challenge loss.

**The degradation path is designed in advance.** Feature service down, model service down, policy
config failing to load: three cases, each with a declared answer (fail open, fail closed, or
challenge). Deciding this during an incident is how a small outage becomes a business event.

## Maintaining an adaptive opponent

- Watch **declining block rates** and **rising challenge pass rates**. Both usually mean the pattern
  was learned, not that risk improved.
- Keep feature snapshots of blocked events. Attackers return with variants, and those snapshots are
  next week's policy inputs.
- Review policy weekly. An offline-trained model is decaying from the day it ships.
- On key methods, run a controlled allowance of small-value suspicious traffic to buy observation.
  That is a policy decision with a cost, not a technical one.

## Where AI and LLMs sit

On the hot path: GBDT over tabular features, behavioural sequence embeddings, precomputed graph
neighbourhood statistics (the graph algorithm runs offline; only the lookup is online), device-fingerprint
clustering. All of these fit the latency budget.

Off the hot path, where an LLM is genuinely the right tool:

| use | why it fits |
|---|---|
| ordering the manual-review queue | sort pending cases by "looks like a known ring" or "looks like a new method" over free text; the win is fewer misses by reviewers |
| turning unstructured signal into features | complaint text, tickets, merchant descriptions, disguised product titles become structured features for the GBDT |
| method summarisation | overnight clustering plus a prose brief of the day's novel methods for the policy owner |
| rule proposal | proposed rules go to an offline replay sandbox and must report hit volume and false-kill volume before any deployment |

Five reasons an LLM does not go on the hot path, any one of which is sufficient: probabilities are
uncalibrated, identical input does not give identical output, the decision cannot be replayed, text
the user controls can carry injected instructions, and cost and latency both exceed the budget.

## Metrics

- system: P99 decision latency, degradation rate, availability
- decision: **loss reduction at a fixed false-decline rate**, rule-hit coverage, challenge pass rate
- business: approval rate, volume, complaint volume

Discipline: every decision-layer metric is quoted with its false-decline anchor. "Approval rate fell"
is uninterpretable — it may mean the control got stronger or that false declines went up.

## Failure modes

Feature leakage (a T+1 field used as real-time), untested degradation path, rules and model running as
two competing deciders, monitoring loss without monitoring bypass, and trading latency for model
accuracy without measuring what the accuracy bought.

## What the POC can and cannot show

The public datasets for this surface carry pre-assigned labels and no live opponent. The POC therefore
proves the event-replay harness, the feature contract, the funnel, the decision log and its
replayability, the degradation path, and the operating-point discipline.

What it measures about the opponent is **fragility under a named attack family**, not robustness. A
constrained attack surface — reproducible evasion generators with stated costs, a registry that
regression-tests every policy version, and a drift replay that yields a decay half-life — supports
comparisons between policy versions and between model choices. It does not support the sentence "this
system is adversarially robust", and `08` forbids that sentence. See `06` for both datasets, `08` for
the metrics, and `07` for the done bar.
