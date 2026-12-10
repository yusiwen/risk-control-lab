# Chapter 8 · Post-hoc: ranking is the scarce resource

A reviewer can clear about forty cases a day. Out of half a million accounts, finding ten thousand
suspicious ones and finding ten produce the same output. **The engineering work is the ordering, not
the discovery.**

This is the first chapter in the book backed by a run rather than by a design. The numbers come from
`labs/lab04-discovery/`, on the AMLworld ledger: 5.08 million transfers over eighteen days, 515,080
accounts, 5,177 transfers marked as laundering, touching 6,357 accounts — 1.23% of the population.

## Two ways to find

The repository runs two families and treats them differently on purpose.

**Rule signals** describe behaviour: money in roughly equals money out across many counterparties; an
account pays ten or more distinct parties; it collects from ten or more; it touches three currencies in
both directions; twenty transfers per active day; a flow above the 99.9th percentile.

**Graph signals** describe position: how many counterparties send money back, and how many of this
account's payees are themselves collection hubs. An account can be unremarkable on every behavioural
measure and obvious once you notice it is the only route between two clusters.

On this ledger the rules flagged 9,912 accounts and the graph signals 22,538. Both non-empty is the
minimum bar: one family producing nothing means the plumbing is broken, not that the data is clean.

Two further methods from the plan — unsupervised anomaly detection and sequence patterns — are not in
this run. Saying so is part of the result: a chapter that lists four methods and shows two is honest; a
chapter that shows two and implies four is not.

## The queue, measured

| queue size | ranked by signals | sorted by money | random |
|---|---|---|---|
| 100 | **0.470** | 0.090 | 0.0123 |
| 500 | **0.204** | 0.044 | 0.0123 |
| 2000 | **0.088** | 0.034 | 0.0123 |

At the top of the queue the signals are five times better than ordering by money and thirty-eight times
better than picking at random. That is the number that matters, because a reviewer sees the top of the
queue and nothing else.

**And the tie-break is deliberately not monetary impact.** Ordering by amount is the mistake this
chapter would otherwise have to assert; here it was measured instead. Money-ordering is not useless —
0.090 is seven times the base rate — but it concentrates on large accounts, and a large account is
usually large because it is a bank, a processor or a busy merchant.

## Two numbers worth distrusting

**Recall is 0.0074 at a queue of a hundred.** Out of 6,357 positive accounts, one morning's work touches
seven. The queue is not a detector, and quoting recall from a queue of a hundred is quoting a number
nobody can act on. Coverage accumulates across weeks of work, not across one review session.

**Graph-only cases are not monotonic in rank.** They are 18% of the top 100, 3.6% of the top 500 and
31.5% of the top 2000. A case surfaced only by structure — no rule fires — is the interesting one,
because the rules are what an opponent already knows. That population sits in the middle band: real
enough to matter, rarely large enough to reach the top. A queue ordered by impact would never reach it.

## What the queue cannot do yet

Three things are designed and not built, and they are exactly the three that make this a workbench
rather than a spreadsheet:

- **The case object.** One screen with the entity, its graph, the timeline, the key transfers, the reason
  it surfaced and similar historical cases. Today the row carries the reason and nothing else.
- **The label return path.** Reviewer conclusions become the training labels the other two surfaces live
  on. Nothing in this repository produces one yet, which means the stack currently has no way to learn
  from its own work.
- **The miss rate.** Cases found later that had earlier entered the queue and were never worked. It is
  the only metric that measures what the queue does badly, and it needs history this dataset lacks.

## What this chapter cannot claim

The labels are generous: an account counts as positive if it appears on either side of a laundering
transfer, so the figure means "touched a laundering transfer", not "is a mule". There is no reviewer, so
nothing here measures whether a human would agree. And the parameters were fixed from the shape of the
data before anything was scored — none of them tuned against the labels — which keeps the numbers honest
and also means they are a starting point, not a tuned policy.

One more: this is a synthetic ledger that contains the methods it labels. The queue is good at finding
what the generator put there. Whether it would find a method nobody has documented is the question
chapter 9 refuses to answer with a number.
