# Lab 04 · measured result

Everything below came out of one run on 2026-12-10. Reproduce with `python3 -m review --dataset d1`;
the run directory is named from the dataset hash and a hash of the parameters, so an identical run
lands in an identical path.

| | |
|---|---|
| dataset | D1, `HI-Small_Trans.csv`, sha256 `b19d39f515523373…`, 475,664,283 bytes |
| rows | 5,078,345 transfers over 18 days (2022-09-01 to 2022-09-18) |
| accounts | 515,080 |
| laundering transfers | 5,177 (0.10%) touching 6,357 accounts (1.23%) |
| attempt blocks | 370, over eight kinds, involving 3,170 accounts |
| load + index | 6.8 s + 5.8 s, single pass, standard library |
| candidates | 25,826 (rule 9,912, graph 22,538) |
| summaries | 25 of 25 displayable, pointer coverage 1.00, 0 findings |

## The queue actually ranks

| queue size | combined | rule-only queue | graph-only queue | sort by money | random |
|---|---|---|---|---|---|
| 100 | **0.470** | 0.430 | 0.470 | 0.090 | 0.0123 |
| 500 | **0.204** | 0.204 | 0.204 | 0.044 | 0.0123 |
| 2000 | **0.088** | 0.091 | 0.086 | 0.034 | 0.0123 |

Read the rule-only column before the others. **The rules carry most of the queue.** The graph signals
add 0.04 of precision at the top and nothing measurable at 500. What they add is not precision but a
different population: cases with no rule signal at all, which are the ones an opponent has not already
learned to avoid.

Against money-ordering the combination is five times better at the top; against random, thirty-eight.
That is the number that matters, because a reviewer sees the top of the queue and nothing else.

## Attempts, not rows

The ledger's flag answers "is this transfer part of an attempt". A queue is asked "did you surface this
scheme". Counted in attempts, with one node being enough to pull the thread:

| queue size | attempts covered | strict (every node) |
|---|---|---|
| 100 | **0.1595** | 0.0 |
| 500 | 0.2649 | 0.0 |
| 2000 | 0.3216 | 0.0 |

The strict reading is zero at every size, and that is not a bug: a queue of two thousand out of a
population where each attempt has roughly nine accounts cannot hold whole rings. "Found the scheme"
and "understood the scheme" are different achievements, and only the first is a queue's job.

**The kind breakdown at a queue of 100 is the most useful number in this file:**

| kind | covered at 100 |
|---|---|
| GATHER-SCATTER | 24 / 51 |
| FAN-IN | 6 / 40 |
| CYCLE | 6 / 54 |
| STACK | 6 / 43 |
| FAN-OUT | 5 / 48 |
| BIPARTITE | 4 / 49 |
| SCATTER-GATHER | 4 / 44 |
| RANDOM | 4 / 41 |

One kind is found four to six times more often than the others, and the reason is structural:
gather-scatter creates a node with an unusual number of counterparties, which is exactly what the
degree and pass-through signals measure. A cycle, a stack and a bipartite split are all *locally
ordinary* — every account in them has a plausible degree — so no threshold on degree will find them.
That is not a tuning problem, and the next iteration should say so rather than lower a threshold.

## Two readings worth keeping

- **Account recall is tiny** — 0.0074 at a queue of 100, out of 6,357 positive accounts.
- **Novel cases are not monotonic in rank**: 18% of the top 100 are graph-only, 3.6% of the top 500,
  31.5% of the top 2000. They cluster in the middle band: structurally interesting, rarely the largest
  accounts, and therefore invisible to a money-ordered queue.

## What chapter 8 claims, and where it was measured

`08-ranking-is-scarce` argues that ordering by impact is the characteristic mistake. Here that holds:
0.470 against 0.090 at the top. It was measured on this data rather than asserted, and a different
dataset could overturn it.

The same chapter's provisional bar of 0.50 at a queue of 100 was **not met** (0.470), and the
provisional attempt-recall bar of 0.60 was missed by a wide margin (0.1595). Both were written before
any run existed. Recording them as missed is the point of having written them down.

## What this run cannot say

The labels are generous (either side of a laundering transfer), there is no reviewer, and the miss rate
cannot be computed without a second pass over the cases nobody worked. The dataset is synthetic and
contains the methods it labels, so every figure here is a bound. All of it is printed in the bundle's
`notes.md` and `metrics.json` rather than in a footnote.
