# Chapter 7 · Batch: as-of semantics and scorecards

> **Status**: outline. This chapter has structure and no prose.

## The question it answers

Why does the same model look excellent offline and behave like a different model in production?

## Outline

1. **What as-of means** — every feature answers "what was this value at the instant of application". The
   implementation is feature versioning plus a snapshot at decision time, not a join against the latest
   table.
2. **Two implementations, one definition** — append-only observations offline, a preloaded point lookup
   online, and both must answer identically. `rcf.features.consistency_check` is that contract's checker.
3. **Scorecard and gradient boosting, divided by job** — one carries explanation and stability, the other
   carries discrimination. A large gap between them is a reason to investigate, not to keep the higher
   number.
4. **Calibration** — a score must become a probability, or pricing and provisioning are both wrong.
   Calibration error matters more than AUC.
5. **The strategy matrix** — not a single cut-off, but risk grade crossed with customer value and
   requested amount. It is a configuration asset owned jointly by business and risk.
6. **Reject inference** — the rejected population has no outcome; ignore that and the model
   systematically underestimates risk, increasingly so as the policy tightens.

## The test for the chapter

You should finish able to write the line that answers "how many delinquencies did this customer have in
the 90 days before 2025-03-01".
