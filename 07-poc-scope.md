# 07 — POC scope: what each one is, and what it refuses to be

Four pieces of work: one base (P0) and three surfaces. Scope here; the numeric done bar is in `08`,
the milestone order and effort in `09`.

## P0 — the base (`rcf/`)

Implemented as the `rcf` package: `events`, `features`, `decisions`, `evaluation`, `manifest`, with
`python3 -m rcf.selftest` as the exit command. The book half of the repository (`src/`) explains it.

**Question it answers:** can one set of constraints serve a 40 ms decision, a batch run and a review
queue without the second surface editing the first?

**Must produce:** the five contracts in `05` — canonical event, as-of feature store with an
online/offline consistency test, decision log with deterministic replay, evaluation harness with an
evidence bundle, and the data fetch manifest. Plus the first dataset fetch (D1) proving the manifest
path works end to end.

**Not in scope:** any abstraction over models, any plugin seam, any service deployment, any UI.
Multi-tenancy, auth and packaging are registered as deferred in `10`.

**Fails if:** the second surface needs kernel edits — the acceptance test in `05`.

## POC-3 — post-hoc review (first surface built)

**Question:** given a labelled transaction universe with ground-truth attempt blocks, can we rank a
case queue that is worth a reviewer's morning, and can an LLM summarise a case without inventing a
single number?

**In scope:** ingestion of D1 through the manifest; entity and account graph construction; four
discovery methods of which at least two must run (rule sweep plus graph, or graph plus unsupervised);
a ranking function over risk, novelty and impact; a case object with an evidence list; an LLM summary
step with evidence pointers; a queue simulation at a fixed reviewer capacity.

**Out of scope:** a review UI (the case object is printed, not rendered); any determination logic; any
report filing format; reviewer productivity measurement with real reviewers.

**Deliverables:** a ranked queue artefact, per-case summaries with pointers, and a metrics bundle
containing queue precision, recall against pattern blocks, pointer coverage and numeric fidelity.

## POC-2 — batch admission (second surface built)

**Question:** can the same base express point-in-time features, a scorecard with a calibrated
probability and a strategy matrix — and does the second surface leave the base untouched?

**In scope:** D2 ingestion and as-of splitting on `issue_d`; WOE/IV binning and a logistic scorecard;
one GBDT as a cross-check; a calibration layer; a strategy matrix expressed as configuration; vintage
curves by origination cohort; a reject-inference implementation with its assumption stated and its
result marked conditional; a PSI/KS monitoring artefact regenerated from the manifest.

**Out of scope:** limit optimisation and portfolio concentration (needs a liability model and a
portfolio, neither of which is in the data); uplift modelling (no intervention in the data); any
regulatory documentation pack; any claim that the reject-inference correction is validated.

**Deliverables:** the vintage chart, the calibration table by band, the strategy matrix as config, the
KS/PSI monitoring artefact, and the base diff proving zero kernel edits.

## POC-1 — online decision (third surface built)

**Question:** can the same base answer a decision inside the budget, log it so that it replays, degrade
in a declared way when a dependency is gone — and can it price what it costs an attacker to get under
the threshold?

**In scope:** D3 replayed as an ordered event stream at a controlled arrival rate, for the latency, funnel,
log and replay tests; D4 loaded for the evasion and drift work, since its fields are semantic and its
`month` column gives eight periods; three feature classes with the near-line class served from a lookup
store; a rule funnel plus a light model, the heavy step gated to the suspicious band; four declared
outcomes including challenge; a decision log and a replay test; three fault injections covering feature
store, model service and policy load; an attack registry of at least twelve reproducible evasion
generators across at least five cost classes; a cost model in operational units; a cost curve and a
drift-replay half-life; a no-regression comparison against the previous policy version; p50 and p99
latency reported separately.

**Out of scope:** any robustness claim (see `08`); a hidden or adaptive adversary that learns during
evaluation, because it cannot be reproduced; any real-time graph computation (neighbourhood features are
precomputed); online learning; anything on the production-only levers — controlled allowance of
suspicious traffic, shadow policies, opponent intelligence feeds — which static data cannot emulate and
which the report names as the remaining gap.

**Deliverables:** the latency distribution on the replayed stream; the replay equivalence result; the
three fault-injection outcomes; the funnel's coverage at the chosen operating point; the registry with its
cost per method; the EC@50% curve at three budgets; the half-life per policy version; the no-regression
table; and the feature-misplacement findings, which are reported ahead of the metrics.

## Cut order

If the budget halves: drop the heavy-step model from POC-1's funnel (rules plus the light model remain),
drop the GBDT cross-check from POC-2, and shrink the registry to the minimum of twelve methods across four
classes.

**Never cut P0, POC-3, the base-diff test, or the attack registry** — the first three answer whether one
base survives three latencies, and the registry is the only thing in this repository that survives the
next policy version. A run of all three POCs with the base built afterwards is the failure this plan
exists to prevent; a run with the adversarial layer deferred to "later" is the second one.

## What all four share

One manifest, one event schema, one evaluation bundle format, one decision log format. Any deliverable
that cannot be regenerated from the manifest plus the code is not a deliverable, it is a screenshot.

## Stop conditions

- POC-3 queue precision stays at the naive baseline after two ranking iterations: stop ranking work and
  report that the discovery layer, not the ranker, is the problem.
- POC-2's base diff is non-empty after the surface is complete: stop feature work, fix the base, record
  what was wrong.
- POC-1's P99 exceeds the budget after the funnel is in place: stop optimising the model and report the
  measured floor — that number is itself a useful result about what a base in Python cannot do.
