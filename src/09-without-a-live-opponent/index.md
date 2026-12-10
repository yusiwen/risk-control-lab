# Chapter 9 · What to measure with no live opponent

> **Status**: outline. This chapter has structure and no prose.

## The question it answers

Public datasets contain no live opponent; the labels are pre-assigned. Can "how hard is this to beat" be
measured at all?

## Outline

1. **Give up one goal first** — robustness is not provable. Even with a live opponent you can only measure
   degradation under a named attack family.
2. **Change the question** — what does evasion cost, how fast does the policy decay, does it regress
   against known methods. All three are measurable and comparable.
3. **Why "write an adversary" is the wrong path** — one adversary is one assumption, and its numbers do
   not travel. Reinforcement learning finds perturbations that are optimal and impossible; an LLM writes
   attacks that are plausible and unexecutable.
4. **The property the data must have** — semantic features with stated domains. A perturbation of an
   anonymised component corresponds to nothing an attacker can buy, wait for or configure, so no cost
   function exists.
5. **The attack registry** — one fixed-seed generator per method, run in CI against every policy version.
   That is the durable form: known methods never quietly stop working.

## The test for the chapter

You should be able to say which of "cost to evade", "decay", "no regression" a proposed experiment
measures — and which claims it still cannot support.
