# Chapter 8 · Post-hoc: ranking is the scarce resource

> **Status**: outline. This chapter has structure and no prose.

## The question it answers

Finding ten thousand suspicious items and finding ten are the same output if a reviewer can clear forty a
day. So what is the engineering work?

## Outline

1. **The capacity arithmetic** — forty cases a day. The work is therefore not discovery but ordering.
2. **Four ways to find** — retroactive rule sweeps, unsupervised anomaly detection, graph mining,
   sequence patterns. What each is good at, and what each cannot see.
3. **The ranking function** — risk score, novelty, monetary impact, proximity to a known ring. The
   characteristic failure is impact dominance: a small-value case using an unseen method never reaches
   the top.
4. **The workbench** — subject and graph, timeline, key transactions, the reason it was surfaced, similar
   historical cases, all on one screen.
5. **Label return** — reviewer conclusions are the only stable label source in the whole stack. Break
   that path and the other two surfaces degrade within a quarter.
6. **The miss rate** — the metric most worth having and most often absent: cases found later that had
   earlier entered the queue and were never worked.

## Companion code

The operating-point discipline in `rcf.evaluation` means "precision at a fixed queue size" here, not AUC.
