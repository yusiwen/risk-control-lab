# Chapter 11 · Two baselines and the operating point

> **Status**: outline. This chapter has structure and no prose.

## The question it answers

When a new method is declared "better", better than what, and measured where?

## Outline

1. **Two baselines, never merged** — a naive internal one that proves the complexity is earned, and the
   incumbent that proves the work has a reason to exist.
2. **Operating-point discipline** — every decision metric quoted at a fixed false-decline rate, a fixed
   approval rate, or a fixed queue size.
3. **Where AUC belongs** — as a diagnostic beside those numbers, never as the headline.
4. **Why AUC is a lie for a review queue** — labels come from reviewers who only saw what the ranker
   surfaced, so AUC can stay high while the queue misses most of what matters.
5. **Split protocols** — chronological for in-flight, as-of with equal-age cohorts for batch, and by case
   rather than by transaction for post-hoc.
6. **Evidence bundles** — a report must regenerate from artefacts; a number typed into prose is not a
   result.

## Companion code

`rcf.evaluation` provides `confusion`, `threshold_at_false_decline`, `write_bundle` and
`render_report`. The last one reads only the bundle and raises if a file is missing, which is what makes
"the number came out of an artefact" testable.
