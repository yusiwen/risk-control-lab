# Chapter 10 · Cost curves, elasticity, half-life

> **Status**: outline. This chapter has structure and no prose.

## The question it answers

How does "it costs an attacker money to get around us" become a number that can go in a report?

## Outline

1. **Cost units** — months waited, money spent, throughput surrendered, labour hours, tooling changed,
   geography chosen. Blending them into one scalar is allowed for plotting only, with the weights printed
   beside it.
2. **EC@50%** — the minimum cost at which a method reaches a 50 percent success rate. Reported as a curve,
   never as one number.
3. **Cost elasticity** — the slope of success against cost. Steep means expensive to beat.
4. **Half-life** — months until the loss reduction falls to half its peak under drift replay. With only
   two evaluation periods the half-life is unidentified: report the series, do not fit two points.
5. **Anti-metrics** — a robustness score, an adversarial AUC, one method's success rate standing in for
   the family, and any perturbation with no price.

## The test for the chapter

You should be able to defend the sentence "this policy is harder to bypass but decays faster", and say
which numbers are behind it.
