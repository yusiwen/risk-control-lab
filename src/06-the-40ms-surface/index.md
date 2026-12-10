# Chapter 6 · In-flight: spending the 40 milliseconds

> **Status**: outline. This chapter has structure and no prose.

## The question it answers

A hundred-millisecond request loses most of its budget to the gateway, the downstream calls and the
network. What is left, and how is it allocated?

## Outline

1. **The budget table** — 100 ms end to end: gateway 15, downstream 20, network jitter 15, leaving 30–50
   for the decision. Overrunning is an incident, not slowness.
2. **Three feature classes** — in-request (computed inline), near-line (point lookups only), offline
   (staleness tolerated). The rule: no aggregation and no join on the hot path.
3. **The funnel** — lists, then hard rules, then a light model, then a heavy model on the suspicious band
   only. The point is that most traffic takes the cheapest path.
4. **Four outcomes** — allow, challenge, block, review. Challenge is a first-class outcome.
5. **The degradation path** — feature service down, model service down, policy failing to load: three
   cases, each with an answer fixed in configuration in advance.

## Companion code

`rcf.features.InMemoryFeatureStore` is the point-lookup-only implementation: preloaded, one bisect.
`rcf.decisions` defines the log format that decides whether this layer can be recomputed at all.
