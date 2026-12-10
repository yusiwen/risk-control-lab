# 05 — The shared base, and what may not be shared

**Claim: the three POCs are only worth building together if the base is a set of constraints, not a
framework.** A framework invented before the second surface exists is wrong in exactly the layer that
will have to change. Constraints that are expensive to retrofit are a different matter, and they are
what P0 actually is.

## The triage that decides what goes in P0

One test, applied per item: **does deferring it force a rewrite of a schema, a query path or a log
format?** If yes it is in P0 now. If it only needs a customer, a reviewer or a nicety, it is deferred
with a trigger in `10`.

| item | deferring it costs | verdict |
|---|---|---|
| canonical event and decision schema | rewriting every stored record and every consumer | P0 |
| as-of feature store semantics | re-deriving every feature and re-running every evaluation | P0 |
| decision log with deterministic replay | losing the ability to explain any past decision | P0 |
| evaluation harness and evidence bundle format | every past number becomes incomparable | P0 |
| data acquisition contract with hashes | results that cannot be reproduced from the archive | P0 |
| per-surface adapter interfaces | one refactor | deferred until the second surface |
| plugin or model registry | one refactor, plus a permanently wrong seam | deferred with trigger |
| UI, service deployment, multi-tenancy | nothing at this stage | deferred |

## The five P0 contracts

**1. Canonical event.** One record shape for "something happened": id, timestamp (event time, not
arrival time), subject, counterparty, amount and currency, channel, and a raw payload field that
preserves what arrived. Three surfaces read the same event; the online surface reads it once, the batch
surface aggregates it, the review surface reconstructs a timeline from it. If the three each define
their own record, the "one base" claim is false before any model is written.

**2. As-of feature store.** Every feature is a function of (subject, as-of timestamp) and is stored so
that the answer for a past instant does not change when the underlying data is updated. Batch and online
read the same definition through different implementations, and a consistency test between the two is
part of P0 — not a later nice-to-have, because an online/offline skew is invisible until it has already
cost a quarter.

**3. Decision log and replay.** Each decision record carries the input event id, the feature vector by
name, the rule and model versions, the policy version, and the outcome. Replay means: feeding the log
back through the decision code reproduces the same outcome. That is testable — same input, same
output, across runs — and it is the property an LLM in the decision path cannot satisfy, which is why
`02` confines LLMs to the side.

**4. Evaluation harness and evidence bundle.** One output format per run: dataset manifest hash, split
definition, operating point, metrics with their definitions, and the artefacts the report was generated
from. Reports are generated from the bundle rather than assembled by hand, so a number cannot appear in
prose that the harness did not produce.

**5. Data acquisition contract.** A fetch step per dataset that records URL, sha256, byte size,
retrieval time, row count and column list into a manifest, and refuses to hand data to an experiment
without one. Details in `06`.

## What stays per-surface, deliberately

- the decision service itself: the latency budgets differ by three orders of magnitude, and one service
  sized for both is sized for neither
- model family and explanation regime: a scorecard's monotonicity requirement is a burden in a
  millisecond path and a legal necessity in a batch one
- iteration cadence and KPI definition

## The design rule that makes the base honest

**Design the base against the strictest constraint, even though that surface ships last.** The 40 ms
path is built third, but a feature store designed for nightly batch cannot be retrofitted into a 40 ms
lookup — the retrofit is a rewrite of exactly the schema P0 exists to freeze. So the ordering is:
constraints decided by the hardest case, implementation driven by the easiest case.

The counter-pressure is real and worth naming: building for the hard case first tends to produce a
base more elaborate than the first two surfaces need. The mitigation is not to lower the constraint but
to keep the first two implementations thin — the batch surface does not get a streaming pipeline just
because the online one will.

## The falsifier

The second surface must add **zero lines** to the base. If it needs kernel edits, the base was wrong;
fix the base rather than special-casing it, and record what was wrong in `10`. When the third surface
arrives the same test applies, and by then the base has been through two rounds of evidence rather than
one opinion.

Stated as an acceptance criterion: after POC-3 (the second surface built), a `git diff` against the base
directories shows only new adapters, new feature definitions and new configuration — no edits to event,
feature, log or evaluation code.

## Deliberately not built

Multi-tenancy, service deployment, a review UI, any plugin seam, any model registry. None of them is
needed to answer the question this repository asks, and each would be designed against a hypothetical
second user. All four are registered with triggers in `10`.
