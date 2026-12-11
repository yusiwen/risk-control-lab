# 09 — Roadmap: order, exit criteria, falsifiers

Order: base first, then the easiest surface, then the batch surface, then the fast one. Effort totals
**34–46 person-days**; the cut order in `07` brings the same question to about 22–26 by trimming model
depth rather than trimming the adversarial layer.

The counter-intuitive half: the fast surface ships last but governs the base's design, for the reason
in `05`. Implementation order and constraint order are different things.

## Phases

| phase | milestone | produces | effort (person-days) | depends on |
|---|---|---|---|---|
| 0 | M0 | the five base contracts, D1 fetched with a manifest | 6–8 | nothing |
| 1 | M1 | POC-3 discovery plus graph plus ranking | 4–5 | M0 |
| 1 | M2 | POC-3 case summary, queue simulation, metrics bundle | 3–4 | M1 |
| 2 | M3 | POC-2 as-of features, scorecard, calibration, vintages | 5–7 | M2 |
| 2 | M4 | POC-2 strategy matrix, reject inference, monitoring artefact | 3–4 | M3 |
| 3 | M5 | POC-1 funnel, feature lookup, decision log, replay on D3 | 5–7 | M4 |
| 3 | M6 | attack registry, cost model, EC@50%, no-regression table | 4–6 | M5 |
| 4 | M7 | drift replay and half-life, degradation, final report | 4–5 | M6 |

## Milestones

**M0 — base contracts.** Exit: `python3 -m rcf.selftest` prints five green checks covering
event round-trip, as-of consistency on a synthetic case, replay determinism, bundle regeneration and
manifest presence for D1. Falsifier: the as-of store cannot express a feature the review surface needs
without a schema change — then the schema was wrong and M0 is not done. Effort 6–8.

**M1 — discovery and ranking.** Exit: the discovery stage writes a candidate table and a queue
artefact reproducible from the manifest hash. Falsifier: fewer than two discovery methods produce
non-empty candidate sets on D1 — then the graph construction or the rule sweep is broken, not the
ranking. Effort 4–5.

*Done 2026-12-10, and the falsifier passed: rules produced 9,912 candidates and graph signals 22,538
out of 515,080 accounts. The queue beats money-ordering by five times at the top and random by
thirty-eight; recall is 0.0074 at a queue of a hundred, which is a morning's work rather than a
detector. Numbers and the honest limits are in `labs/lab04-discovery/report.md`.*

**M2 — case summary and queue.** Exit: the five POC-3 checks in `08` are all measured into one bundle;
pointer coverage and numeric fidelity are hard gates. Falsifier: pointer coverage cannot reach 100%
without dropping most sentences — that is a finding about the summariser's format, report it rather
than relaxing the gate. Effort 3–4.

*Done 2026-12-10. Pointer coverage 1.00 and numeric fidelity 0 findings across 25 summaries; the two
provisional bars from `08` were missed (precision 0.470 against a 0.50 target, attempt coverage 0.1595
against 0.60) and are recorded as missed. Two defects the gate caught in its own renderer before they
could reach a reader: a ratio printed at two decimals against a field held at three, and an account id
made of digits being read as three quantities.*

**M3 — second surface, and the base test.** Exit: scorecard trained on as-of features, calibration
table by band, vintage chart, and `git diff` on base directories containing only additions.
Falsifier: the base diff is non-empty. Stop the phase, fix the base, record the defect in `10`.
This milestone is where the repository's central claim is either supported or refuted. Effort 5–7.

*Done 2026-12-10, and the falsifier passed: `git diff rcf/` is empty after the second surface went
green. The manifest gate, the event contract, both feature-store implementations with their consistency
checker (3,000 as-of reads, zero mismatches), the decision log and the evidence bundle were used as
written; WOE bins, calibration, PSI and vintages live in `admission/monitor.py`, which is where
surface metrics belong. Three surface-level findings are recorded in `10`: the export is sorted
newest-first so the pass needs an explicit chronological order, `member_id` is blank so the entity key
had to change, and 2,749 policy-exception rows are invisible to exact-match label mapping. Numbers and
the honest limits are in `labs/lab06-batch-admission/report.md`.*

**M4 — policy and monitoring.** Exit: strategy matrix loads from config and changes outcomes without a
code change; reject inference runs and its output is labelled conditional; KS and PSI regenerate per
cohort. Falsifier: the matrix cannot express a decision without a code path — then it is not a policy
asset, it is a script. Effort 3–4.

*Done 2026-12-10, and the falsifier passed in the direction that matters: every decision is a document
(`config/strategy-matrix.json`), and the tests assert that an unknown operator or field is a **load
error** rather than a silently ignored condition. Measured on 894,290 test loans: approve 62.5%, review
32.8%, decline 4.7%, expected default among approvals 0.1019 against 0.2148 for the book they came
from. One override moves 20.6% of the book, which is the argument for versioning and replaying the
matrix rather than editing it. Reject inference stops where the data does: the 2,749 policy-exception
fundings resolve at 0.2768 against 0.1996 (×1.39), a simulated cut-off at `pd > 0.20` shows the bias a
refit would inherit (0.3551 realised against 0.3248 predicted), and every number about the never-funded
population is labelled conditional because nothing here can check it. Per-cohort monitoring found what
the aggregate hid: worst band error 0.0498 overall against 0.416 inside 2018Q4, with KS falling from
0.321 to 0.089 — censoring, not decay, and the two need opposite responses.*

**M5 — third surface.** Exit: D3 replays as an event stream; decisions logged; replay reproduces 100%;
p50 and p99 reported. Falsifier: p99 exceeds the budget with the funnel in place and the feature lookup
is already a point lookup — then the base's language or process shape is the cause, and the honest output
is the measured floor. Effort 5–7.

*Done 2026-12-10, and this is the milestone where the falsifier fired. `git diff rcf/` is not empty: the
in-flight surface needed a kernel change, and the honest record is that the base was wrong. The defect
was performance, not contract — `InMemoryFeatureStore.get` rebuilt its timestamp list on every call, so a
lookup cost O(n) instead of O(log n). Two surfaces had used it without noticing; at 284,807 observations
one four-name read cost 17.7 ms of a 40 ms budget (slope 0.062 µs per observation, extrapolated from a
16,000-observation fixture and confirmed by the 300× improvement after the fix). Measured on the full
stream: 113,923 decisions, p50 0.015 ms and p99 0.017 ms, replay 113,923 of 113,923 identical, and a
funnel that flags 128 of 132 frauds at the price of challenging 26.8% of traffic — with the light layer
deciding 35 transactions, which is the funnel's cheap gate found open. Numbers, the same-instant trap,
the three fault injections and the degraded-replay gap are in `labs/lab07-inflight/report.md`.*

**M6 — attack surface.** Exit: D4 is loaded and manifested; the registry runs end to end from CI; every
method returns a bounded modification plus a cost in operational units; the EC@50% curve is produced at
three budgets; the no-regression table compares two policy versions. Falsifier: a method's cost cannot be
expressed in an operational unit — then that field is not attackable in reality, and it belongs on the
rejection list rather than in the registry. Effort 4–6.

*Done 2026-12-10, and the falsifier produced a list rather than a failure: 13 methods over 6 cost classes
were priceable, and 14 fields went onto the rejection list with a reason each — a bureau score, a verified
age, a constant column, a clock, and the amount the attacker merely wants. Measured on D4's Base file
(1,000,000 applications, fit months 0-5, evaluate months 6-7): **every flagged fraud has an evasion under
one attacker-credit**, at all three false-positive budgets, for both detectors. The cheapest lever is
behavioural — consolidate the device's mailboxes for 0.60, flip the session keep-alive for 0.15. Adding
three immovable fields raised AUC 0.720 → 0.780 and cut the population that can evade comfortably from
99% to 75% at one credit, while leaving the fifteen-cent floor untouched. Two defects in the analysis
itself were found by reading the output: a greedy attacker buying the same action three times, and rows
already under the threshold counted as evasions. Numbers and the registry are in
`labs/lab08-attack-surface/report.md`.*

**M7 — drift, degradation and report.** Exit: the drift replay yields a half-life series per policy
version; three fault injections produce their declared outcomes; the final report regenerates from the
bundles of M2, M4, M5 and M6 with no manual assembly. Falsifier: the half-life cannot be separated from
noise because two evaluation periods are too few — then report the series and state that the half-life is
unresolved, instead of fitting a curve to two points. Effort 4–5.

*Done 2026-12-11, and the falsifier fired by a route the plan did not anticipate: the window was long
enough (24 quarters) and the half-life still is not identified. Three versions were fitted (2012Q1 was
refused — its design is singular and an all-zero scorecard silently reports KS 0.00), and every one is
flat or rising for twenty quarters before a cliff in the final cohort. With every cohort the median time
to half is 19 quarters; with the final cohort removed, **no version halves at all**. That cohort is
2018Q4, measured on the 3.9% of its loans that have resolved — the same censoring artefact `07` found in
the vintage table, now wearing the costume of a decay rate. The exponential is also the wrong shape: the
2013Q1 series halves at 23 quarters while the fit implies 40.4 with R² 0.18, so the crossing is reported
as measured and the parameter is kept beside it, labelled. Three fault injections now cover store, model
and duplicate delivery; the third found that a retry must be answered from the decision log rather than
recomputed, and it is the only injected fault whose run still replays. The delivery report regenerates
from bundles frozen under `delivery/`, and `scripts/verify.sh` fails if the committed file differs.
Numbers in `labs/lab09-drift/report.md`.*

## Rules that travel with every milestone

- No milestone closes without its exit command passing, and the exit command is a command, not a
  judgement.
- Every milestone writes its falsifier into `10` on completion, with what actually happened.
- Effort ranges are per milestone and are not re-estimated mid-flight; a milestone that overruns records
  the overrun as a row in `10` rather than silently eating the next one's budget.
- Thresholds met are marked `calibrated` in `08`; thresholds not reached are reported as missed, never
  re-worded into a passing criterion.

## Why this order and not the obvious one

Starting with the fast surface would be the natural instinct, and it is the wrong first move here: it
demands the base be correct about point lookups, log replay and degradation before any of those has been
exercised on something cheap to debug. Starting with the review surface gives the base its hardest
semantic requirement (cases, evidence, entity graph) at a latency where mistakes are affordable to find.
The fast surface then arrives to a base that has already survived one surface, which is precisely the
evidence `05` asks for.
