# Chapter 13 · Can one base hold three latencies

This is the question the repository actually exists to answer, and it comes with a falsifier.

The five contracts in chapter 12 look sound on paper. The real question is different: **when the second
decision surface goes live, does it have to modify the base?**

## The falsifier

There is one acceptance test, and it is mechanically executable:

```bash
git diff rcf/    # after the second surface exists, only additions
```

What should appear: adapters, feature definitions, configuration. **What must not appear is an edit to
the event, feature, log or evaluation code.** If it does, the base was wrong. The correct response is not
to add a special case; it is to fix the base and record in the decision log which judgement it missed.

## Why this test is worth more than any architecture diagram

A diagram can express how you intend to layer things. It cannot veto you. `git diff` can.

The usual failure when designing an abstraction is this: the first surface ships, you believe you
understand the shape, so you extract "a generic adapter layer". The second surface arrives and the seam
sits exactly where the change needs to happen — and because two surfaces now wrap it, changing it costs
more than not having abstracted at all.

Constraints do not fail that way. An event schema, as-of semantics and a log format are **definitions**,
not abstractions. A second surface can adapt to them; it cannot negotiate with them.

## Order: constraints from the hardest case, implementation from the easiest

There is a counter-intuitive arrangement here: **the forty-millisecond surface ships last, and it decides
the shape of the base.**

The reason is the feature store. A store designed for T+1 batch cannot be back-filled into a
point-lookup path — back-filling is rewriting, and rewriting is exactly what the base exists to prevent.

So the order is:

1. constraints fixed by the strictest use case (in-flight: point lookups, replayable, with a degradation
   path);
2. implementation starting from the easiest (post-hoc: cheapest labels, cheapest mistakes, easiest to
   debug);
3. in-flight wired in last, against a base that has already survived one surface.

## When this chapter is finished

When the second surface actually runs and `git diff` is empty. Until then every sentence here is an
**unverified claim**, not a conclusion. That is also why prose in this book gets labelled as judgement
while code gets a test.
