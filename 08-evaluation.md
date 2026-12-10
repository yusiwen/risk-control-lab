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

Five checks per surface, except POC-1, which carries the adversarial layer and therefore has eight. The
bar is met only when every check passes and the artefacts regenerate from the manifest.

**P0**

| check | bar |
|---|---|
| online/offline feature agreement | same definition, same value, on a sampled set, exact match |
| replay determinism | replayed decisions match logged decisions, 100% |
| manifest coverage | every dataset used has a manifest entry with sha256 and row count |
| bundle self-sufficiency | the report regenerates from the bundle alone, no manual steps |
| base diff after the second surface | zero kernel edits |

**POC-3**

| check | bar | measured 2026-12-10 |
|---|---|---|
| queue precision, top 100 cases | at or above the incumbent rule-only queue (provisional target 0.50 at the simulated capacity) | 0.470 against an incumbent of 0.430 — above the incumbent, **below the provisional 0.50** |
| attempt coverage at that queue size | provisional 0.60 | **0.1595 — missed by a wide margin**; 0.3216 at a queue of 2000 |
| evidence-pointer coverage | 100% of displayed sentences carry a pointer to a transaction or field | 1.00 over 25 summaries |
| numeric fidelity | 100% of numbers in a summary traced back to a structured field; any untraceable number fails the check | 0 findings over 25 summaries, and the verifier was shown rejecting an invented count |
| abstention | fields that cannot be established emit `unknown`, and the rate is reported instead of being filled in | one abstention per summary, pointing at a field the ledger does not carry |

Two bars were written before any run existed and both were missed. They stay in the table as missed
rather than being re-worded into a passing criterion; a threshold that moves to meet its result is not
a threshold.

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
| attack registry | at least 12 methods across at least 5 classes, each with a fixed seed and a generator version, the whole registry runnable from CI |
| evasion cost and decay | an EC@50% curve at three cost budgets and a T-half for the shipped policy, both regenerated from the bundle |
| no regression across versions | no method's success rate rises more than 10 points against the previous policy version |

## Adversarial evaluation: an attack surface, not a robustness score

The claim this section supports is **fragility against a named family of evasion methods, priced**. It
does not support a robustness score, an adversarial AUC, or the sentence "this system is robust", and
none of those is reported anywhere.

**The registry is the asset.** Each method is a generator with a fixed seed and a version: it takes a
record from the evaluation split, applies a bounded modification, and returns both the modified record
and the cost it incurred. The registry enters CI, so every policy version is tested against every method
it has ever faced. That property — known methods never quietly stop working — is the durable part; the
individual success rates are not.

**A modification without a cost is discarded.** The interesting question is never "can the score be
lowered" but "at what price". Costs use the units recorded in `06`: months waited, money spent,
throughput surrendered, labour hours, tooling changed, geography chosen. They are combined into one
scalar for plotting only, with the weights stated in the bundle; a single blended cost number reported
without its weights is a number nobody can check.

**Three metrics, one per question.**

| metric | question | reported as |
|---|---|---|
| evasion cost EC@50% | at what price does a method reach a 50% success rate | a curve across cost budgets, per method and per class |
| cost elasticity | how fast does success rise as the attacker spends | a slope per method; steep means expensive to beat |
| decay half-life T-half | how long until the policy's loss reduction halves | months, per policy version |

**Drift replay supplies the half-life.** BAF carries `month` from 0 to 7 and the paper's own protocol
splits six months of fitting against two of validation. Fit on months 0 to 5, evaluate month by month on
6 and 7, then roll the window and repeat; the half-life is read off that series. The six bias variants
are run as separate populations, which is the closest this data gets to an opponent moving to another
segment.

**An LLM or RL attacker is permitted, with guards.** The numeric layer uses a constrained optimiser or
RL with its objective anchored to the cost model, a fixed seed and a committed script — that produces
reproducible attacks. The semantic layer uses an LLM for what numeric perturbation cannot reach: invented
application narratives, entity names deformed to slip past a matcher, disguised product titles. Three
guards against the two known failure modes — attacks that cannot be executed, and attacks the model
happened to think of: a capability budget (which fields, how far), a grey box (the attacker sees decisions
only, never weights or importances), and a feasibility review that sends unrealistic attacks to a
rejection list with the reason recorded, so the registry does not fill with fiction.

**The most valuable output is usually not a number.** An adversarial run tends to expose feature
misplacement: a policy leaning on a field the attacker changes for free, or on a field that should never
carry risk. That finding is reported as its own line, ahead of the metrics.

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

Not reported, under any framing: an adversarial robustness score or an adversarial AUC; a single
method's success rate described as if it characterised the whole family; an evasion result whose
perturbation has no operational cost; recall measured only on the methods the data was generated to
contain, stated as if it were expected performance; any AUC without its operating point; any latency
without p50 and p99 separated; any reject-inference result without the word conditional; and any number
that did not come out of a bundle.
