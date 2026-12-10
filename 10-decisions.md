# 10 — Decisions, open questions, deferrals

Only rows in this file are commitments. Everything else in the set is a proposal.

## Decision log

| date | decision | rationale | reversible |
|---|---|---|---|
| 2026-12-10 | the repository is named `risk-control-lab` | descriptive, wider than any single surface, and nothing imports it yet | yes, cheap |
| 2026-12-10 | build a shared base before the three surfaces | three independent POCs would share no code and prove nothing about the architecture | yes, at the cost of the base work |
| 2026-12-10 | the base is a set of constraints, not a framework | abstractions designed before the second surface are wrong in the layer that later has to change; only schema-, query- and log-level constraints cannot be retrofitted | yes |
| 2026-12-10 | the base is designed to the strictest latency, implemented easiest-first | a batch-shaped feature store cannot be retrofitted into a point-lookup path; order of implementation is a separate decision from order of constraints | yes |
| 2026-12-10 | POC-3 ships first, then POC-2, then POC-1 | labels are cheapest to obtain and mistakes cheapest to debug on the review surface; the fast surface inherits a base that has already survived one surface | yes |
| 2026-12-10 | datasets D1, D2, D3 as recorded in `06` | the three chosen all fetch anonymously and hash cleanly; the more attractive alternatives sit behind registration walls | yes, with re-vetting |
| 2026-12-10 | documents in English, Chinese mirror on request only | the repository convention for a technical project set, kept consistent with sibling repositories | yes, a mirror is additive |
| 2026-12-10 | no adversarial, no regulatory and no validated-reject-inference claims | the data cannot support them; the limitation is printed in every report rather than footnoted | no, this is the honest bound |
| 2026-12-10 | all thresholds start `provisional` | no run has happened, so every number is a guess awaiting calibration | yes, by measurement |

## Open questions — only the owner can answer

| question | why it is not decided here | what it changes |
|---|---|---|
| Is the audience internal learning, or an artefact someone else reads? | it is a purpose question, not a technical one | whether M6 produces a written report at all, and its tone |
| Is there an intended real dataset behind one of these surfaces? | requires a business fact this repository cannot invent | the base's tenancy posture, and whether the event schema must carry an organisation field from day one |
| How much calendar time is available — evenings, or dedicated days? | a scheduling fact | milestone sizing; the cut order in `07` becomes the default rather than the fallback |
| Should a Chinese mirror of this set exist? | a preference, and the convention says English first | four to six hours of translation work and a second set to keep in sync |

## Deferred by design

Each row has a trigger; a deferral without a trigger is a forgotten item.

| deferred | why not now | trigger to start |
|---|---|---|
| review workbench UI | the case object is enough to measure the queue, and a UI designed before a reviewer uses one is a guess | a real reviewer works the queue |
| model registry or plugin seam | three models across three surfaces do not justify an abstraction; the seam would be wrong in the layer that changes | a third model family beyond scorecard and GBDT appears |
| multi-tenancy, auth, isolation | one user, one machine, no customer | a second organisation's data enters the same instance |
| separate deployment for the online surface | in-process is enough until the latency floor is known | P99 misses budget with the feature lookup already a point lookup |
| Chinese mirror of this set | English is the convention; a mirror doubles maintenance | the owner asks for it |
| limit optimisation and portfolio concentration | needs a liability model and a portfolio; D2 has neither | a dataset with balances and a portfolio appears |
| uplift and intervention modelling | D2 contains no intervention, so effect cannot be estimated | data with an assigned treatment appears |
| OFAC and adverse-media screening sub-task | it is a name-matching problem, not a queue problem | POC-3's case object proves useful enough to attach a screening step |

## Superseded framing

| abandoned | replaced by | why |
|---|---|---|
| "three independent POCs, one per direction" | "one base plus three surfaces, built in a fixed order" | the independent version answers "can each be coded", which nobody doubted; the shared version answers "does one base survive three latencies", which is the real question |
| "pick a dataset per direction and start coding" | "vet the dataset, then the fetch contract, then the POC" | two of the three obvious datasets are behind registration walls, a fact only visible after probing |
| naming after a mechanism (`limen`, threshold) | naming after the class of system | a mechanism name ages badly the moment the second surface lands |
