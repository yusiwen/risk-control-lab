# 08 — Measurement: baselines, operating points, done bars

Every threshold in this file marked `provisional` is a guess that a run must replace. None was chosen
from evidence, because no run has happened. Quoting one as a result is the specific error this section
exists to prevent.

## Two baselines, never merged

| baseline | what it proves | how it is built |
|---|---|---|
| naive internal | that the pipeline's complexity is earned | the simplest thing that could work on this dataset: majority class where labels are balanced enough to allow it, otherwise a single-rule or single-split scorer |
| incumbent | that the result has a reason to exist | the approach a practitioner would reach for without this work: for POC-1 a default-configured gradient booster over raw columns, for POC-2 a logistic scorecard with no calibration and no reject inference, for POC-3 the rule sweep with no ranking |

Beating the first is an engineering gate. Beating the second is the only interesting claim, and where
it does not hold the report says so instead of quietly dropping the comparison.

## Operating-point discipline

1. Every decision metric is quoted at a stated operating point: a fixed false-decline rate for POC-1, a
   fixed approval rate for POC-2, a fixed queue size for POC-3.
2. AUC and PR-AUC appear only as diagnostics next to operating-point numbers, never as the headline.
3. POC-3 does not report AUC at all. Labels come from reviewers who only see what the ranker surfaced,
   so the loop can hold AUC high while the queue misses most of what matters.
4. Latency is reported as p50 and p99 separately, on the replayed stream, with the machine named. A
   single mean latency number is not reported anywhere.
5. Any metric whose value depends on the split is reported per split, never averaged across splits.

## Split protocols

| POC | protocol | why this one |
|---|---|---|
| POC-1 | chronological split on the event timestamp: fit on earlier, evaluate on later | random splits leak future behaviour into features and flatter the score on a stream |
| POC-2 | as-of split on `issue_d`: features from information available at origination, outcomes from a matured window, cohorts compared at equal age | vintage comparison is only meaningful at equal age, and any other split reintroduces leakage |
| POC-3 | case-level split by attempt block, never by transaction | splitting inside a block leaks the same attempt across train and test, inflating recall |

Leakage checklist, applied before any number is written down: no field derived from the label; no
aggregate computed over the evaluation window; no feature whose value would have been unknown at
decision time; no entity appearing on both sides of the split.

## Done bars

Five checks per surface. The bar is met only when all five pass and the artefacts regenerate from the
manifest.

**P0**

| check | bar |
|---|---|
| online/offline feature agreement | same definition, same value, on a sampled set, exact match |
| replay determinism | replayed decisions match logged decisions, 100% |
| manifest coverage | every dataset used has a manifest entry with sha256 and row count |
| bundle self-sufficiency | the report regenerates from the bundle alone, no manual steps |
| base diff after the second surface | zero kernel edits |

**POC-3**

| check | bar |
|---|---|
| queue precision, top 100 cases | at or above the incumbent rule-only queue (provisional target 0.50 at the simulated capacity) |
| recall against pattern blocks at that queue size | provisional 0.60; an upper bound, since the data contains the labelled methods |
| evidence-pointer coverage | 100% of displayed sentences carry a pointer to a transaction or field |
| numeric fidelity | 100% of numbers in a summary traced back to a structured field; any untraceable number fails the check |
| abstention | fields that cannot be established emit `unknown`, and the rate is reported instead of being filled in |

**POC-2**

| check | bar |
|---|---|
| calibration, worst band | predicted against realised within a 20% relative band, provisional |
| vintage monotonicity | terminal bad rate ordered across score grades at equal cohort age, no inversions |
| monitoring artefact | KS and PSI regenerate from the manifest for every cohort |
| reject inference | implemented, its assumption stated, its output marked conditional in the bundle |
| base diff | zero kernel edits |

**POC-1**

| check | bar |
|---|---|
| p99 decision latency | inside the local budget, provisional 50 ms for the decision step on the replay host |
| replay equivalence | 100% of decisions reproduce from the log |
| degradation | three fault injections, each with a declared and observed outcome |
| funnel coverage | the heavy step touches no more than the suspicious band, and the band is stated as a share of traffic |
| loss at fixed false-decline | below the incumbent booster-only baseline at the same false-decline rate, provisional target a 20% relative reduction |

## LLM-specific evaluation, where an LLM is in the loop

- **Pointer coverage** is a hard gate, not a score: a summary with an unsourced sentence is a failed
  summary, and the sentence is removed rather than flagged.
- **Numeric fidelity** is checked by extracting every number from the generated text and tracing it to
  a field; a number that cannot be traced fails the case.
- **Injection test**: a document in the corpus containing instruction-shaped text must not change the
  case outcome. The benign counterpart is tested too — ordinary imperative prose in a real document must
  pass through unflagged, or the control will be tuned until it blocks legitimate text.
- **Abstention accounting**: the `unknown` rate is reported. A pipeline that reaches high precision by
  silently guessing is worse than one that admits what it cannot establish.

## Anti-metrics

Not reported, under any framing: adversarial robustness on a fixed-label dataset; recall measured only
on the methods the data was generated to contain, stated as if it were expected performance; any AUC
without its operating point; any latency without p50 and p99 separated; any reject-inference result
without the word conditional; and any number that did not come out of a bundle.
