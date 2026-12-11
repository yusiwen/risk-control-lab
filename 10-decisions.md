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
| 2026-12-10 | datasets D1, D2, D3 plus D4 as recorded in `06` | the first three fetch by script and hash cleanly; D4 adds the only semantic feature space available and pays for it with one recorded manual fetch | yes, with re-vetting |
| 2026-12-10 | documents in English, Chinese mirror on request only | the repository convention for a technical project set, kept consistent with sibling repositories | yes, a mirror is additive |
| 2026-12-10 | no robustness, no regulatory and no validated-reject-inference claims | the data cannot support them; fragility is measured instead, and the limitation is printed in every report rather than footnoted | no, this is the honest bound |
| 2026-12-10 | all thresholds start `provisional` | no run has happened, so every number is a guess awaiting calibration | yes, by measurement |
| 2026-12-10 | the adversary is measured as a priced attack surface, never reported as a robustness claim | "no live opponent" is a genuine gap, but leaving it as a stated limitation forgoes the one direction that is measurable; a registry plus a cost function turns it into a number that can be compared across policy versions | yes |
| 2026-12-10 | POC-1 gets a second dataset (D4) for evasion and drift | D3's anonymised components cannot host a cost function, and a perturbation with no price answers no question a business has | yes |
| 2026-12-10 | D4's apparent registration wall is not enforced in practice; the fetch stays scripted and anonymous, with a token kept as fallback | probed on 2026-12-10: the download endpoint answers 302 to a signed storage URL and serves byte ranges with no credential, so the wall was a documentation fact rather than an access control | yes |
| 2026-12-10 | the repository becomes book plus base (`src/`, `rcf/`, `labs/`) instead of the planned `poc/` subtrees | the sibling book repository already proves the shape: prose explains, a package enforces, labs demonstrate. The plan's `poc/base/` also predicted the base would be built last, which it was not | yes |
| 2026-12-10 | the as-of pass takes an explicit chronological order rather than trusting file order | the D2 export is sorted newest-first, so walking the file turns "prior activity" into "all activity" while every number downstream stays plausible; the ordering is a named function with its own test | yes |
| 2026-12-10 | the batch surface keys as-of features on `addr_state` and publishes the per-feature PSI | `member_id` is blank in D2, so borrower history does not exist; geography works mechanically but doubles as a clock (PSI 0.86 against 0.06 for the next feature), and the honest move is to show the drift rather than drop the column | yes, if a dataset with a borrower key appears |
| 2026-12-10 | calibration, PSI and vintage stay in the surface, not in the base | they are batch-surface metrics; the base's evaluator stayed at confusion, threshold and percentiles, and the second surface did not need it to grow | yes |
| 2026-12-10 | the strategy matrix is a document with a closed operator vocabulary, and an unknown field or operator is a load error | the alternative — a matrix that can express anything — is a program with a JSON syntax: unaudited and untestable. Silently ignoring an unrecognised condition would leave a policy in force that nobody checks | yes, at the cost of a code review for new operators |
| 2026-12-10 | monitoring is computed per cohort, not once over the whole test window | the aggregate could not tell "the model broke" from "the book has not resolved": worst band error 0.0498 overall against 0.416 inside 2018Q4, and KS 0.321 falling to 0.089, with the same score behind both | yes |
| 2026-12-10 | reject inference reports a measured anchor and a measured tightening bias, and refuses to produce a point estimate for the never-funded population | the 2,749 policy-exception fundings and the simulated cut-off both have outcomes, so they can be measured; the applicants with no row cannot, and a blended number there would be an assumption wearing a measurement's clothes | yes, if a file with refused applicants appears |
| 2026-12-10 | the third surface's performance defect is fixed in the base, not worked around in the caller | `InMemoryFeatureStore.get` was O(n) in the series length: 17.7 ms per four-name read at 284,807 observations, 44% of the 40 ms budget. A per-surface cache would have left it for the next caller; the fix is O(log n) with a shape-preserving regression test (`rcf/tests/test_lookup_shape.py`) rather than an absolute-duration test | no, this is the base being wrong and saying so |
| 2026-12-10 | observations on the in-flight surface become effective one microsecond after the event that produced them | the base answers as-of `<=`, so a write at instant t is visible to a decision at t — the transaction would enter its own velocity and replay would then disagree with production while both looked correct | yes, if the base ever gains a strict "before" read |
| 2026-12-10 | an in-flight service that cannot load its policy refuses to score anything | falling back to "approve" to avoid an outage is a silent policy change; the run exits non-zero in 36 ms instead, before reading the data | no |
| 2026-12-10 | a degraded decision is recorded as not-replayable rather than replayed against a healthy store | the missing dependency is part of the decision's input and the replay interface carries no flag for it; recomputing it would report a mismatch that is really a missing input | yes, if the flag is added to the log |
| 2026-12-11 | a half-life is reported as the crossing the series shows, and the fitted parameter only beside it | an exponential through three versions of the D2 series reports 40.4 quarters for a series that halves at 23, with R² 0.18; quoting the parameter would be a claim the shape cannot support, and quoting nothing would discard a real observation | yes |
| 2026-12-11 | every decay estimate is also computed with the final cohort removed | on this data the full series halves for all three versions (median 19 quarters) and the trimmed series halves for none — so the "half-life" is one censored cohort, and a report that showed only the first number would be describing an artefact as a rate | yes |
| 2026-12-11 | a policy version whose design is singular is refused, not scored | an all-zero coefficient vector produces a constant prediction, which reports as KS exactly 0.00 and Brier exactly 0.25 — a plausible "this model never worked" series that is really "this model was never fitted", and any median over versions would absorb it | yes |
| 2026-12-11 | degraded decisions stay unreplayable, and the gap is published rather than closed | closing it needs a flag the base's replay interface does not carry; adding one would change the base for the sake of the report. The third injected fault — a duplicate delivery — *is* replayable because a repeat is served from the log, which makes the contrast visible instead of uniform | deferred, with the cost stated |
| 2026-12-11 | the delivery report is generated from bundles frozen under `delivery/`, and `verify.sh` checks the committed file | run directories are gitignored, so a report that read them could not be verified on a fresh clone; freezing the json keeps every published number checkable without the datasets, and makes a stale report a diff instead of a suspicion | yes |
| 2026-12-10 | the attack surface is measured as a price, never reported as robustness | "is it robust" is unanswerable with or without a live opponent; "what does evasion cost, at a stated capability" is measurable, comparable across policy versions, and refuses to be quoted as safety — the refusal is printed in every bundle | no, this is the honest bound |
| 2026-12-10 | a method is one action at one price, applied at most once per row | the first greedy search let a method repeat, which walks a categorical field a step at a time and reports three cheap actions where an attacker performs one; 128 of 175 "evasions" were that artefact | yes |
| 2026-12-10 | fields that cannot be priced go on a rejection list with a reason, not into the registry | pricing a bureau score models fraud rather than evasion, and a registry that prices everything produces a more powerful attacker and a worse analysis | yes, per field with an argument |
| 2026-12-10 | the evaluation reports the margin regime beside the boundary regime | boundary cost is dominated by how far above the threshold the flagged population sits — a threshold artefact — so comparing detectors on the boundary column alone inverts the conclusion | yes |
| 2026-12-10 | dual licence, matching the sibling repository: Apache-2.0 for code, CC BY-NC-SA 4.0 for the book | two halves, two natural terms; one root `LICENSE` would leave the reader of the prose unable to tell what they may do with it. Both texts fetched and byte-compared, not retyped | yes |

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
| a hidden or adaptive adversary that learns during evaluation | not reproducible, so its results cannot be compared across policy versions, and an incomparable number is worse than none | a method proves reusable across two policy generations and needs to react to them |
| production-only opponent levers — controlled allowance of suspicious traffic, shadow policies, intelligence feeds | static data cannot emulate any of them | a real traffic stream exists |

## Superseded framing

| abandoned | replaced by | why |
|---|---|---|
| "three independent POCs, one per direction" | "one base plus three surfaces, built in a fixed order" | the independent version answers "can each be coded", which nobody doubted; the shared version answers "does one base survive three latencies", which is the real question |
| "pick a dataset per direction and start coding" | "vet the dataset, then the fetch contract, then the POC" | the first pass rejected datasets on their publishers' stated access terms; probing showed at least one wall was nominal, which is itself the argument for vetting by request rather than by description |
| naming after a mechanism (`limen`, threshold) | naming after the class of system | a mechanism name ages badly the moment the second surface lands |
| "BAF is rejected because its data sits behind a Kaggle registration wall" | "BAF is adopted as D4 and fetches anonymously" | the wall was in the README, not in the endpoint: a probe found a 302 to a signed storage URL that serves byte ranges with no token, so the objection dissolved once it was tested instead of trusted |
| "POC-1 cannot measure anything about the opponent" | "POC-1 measures fragility against a named attack family, priced, plus how fast the policy decays" | "cannot prove robustness" was correct and was mistaken for "nothing is measurable"; the corrected claim is narrower and testable |
| "`poc/base/`, `poc/poc1-online/`, `poc/poc2-admission/`, `poc/poc3-review/`" | "`rcf/` for the base, `src/` for the book, `labs/` for the three demonstrations" | the base was written first, not last, so a directory named after a predicted order would have been wrong from its first commit |
