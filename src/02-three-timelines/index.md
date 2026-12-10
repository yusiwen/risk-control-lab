# Chapter 2 · Three timelines: pre, in, post

Pre-decision, in-decision and post-decision are routinely treated as three pages of one system. They are
three systems. Their technology has almost no overlap; the only thing they share is the kind of risk
they manage.

## Three systems, one table

| | Pre (admission, credit, approval) | In (block, limit, step-up) | Post (audit, investigation, recovery) |
|---|---|---|---|
| input | application, external data, history | real-time event stream | full ledger, relationship graph |
| latency | seconds to minutes; throughput first | under a hundred milliseconds; tail first | hours to days; a human sets the pace |
| output | a score, a limit, a strategy matrix | allow / challenge / block / review | **a case** |
| shape | batch scoring, policy tables | low-latency decision service, feature store | graph analysis, sequence backtracking, workbench |
| dominant cost | bad debt, plus the cost of explaining | false declines, which hit revenue directly | reviewer capacity, plus the misses |

The column easiest to misread is the last one. The first two produce *a judgement*; the last produces *a
case* — with evidence, an action and a signature. Built as one more scoring service, that layer never
carries its real function.

## The post layer is where labels are made

This is the relationship most often missed, and the most consequential: **labels are only produced after
the fact.**

- The in-flight layer emits declines and challenges. A decline is not a label; a chargeback and a
  complaint are, and they arrive weeks later.
- The batch layer emits approval decisions. Whether the loan defaults takes six to twelve months to know.
- The post layer emits reviewer conclusions — confirmed, dismissed, escalated. It is the only stable,
  timely, structured source of labels among the three.

One engineering consequence follows: **without the post layer, the other two decay within a quarter.**
Models are not defeated by opponents; they starve because no new labels arrive. It is also why the
shipping order in this book is post, then batch, then in: start where labels are cheapest, finish where
they are most expensive.

## What each timeline is allowed to get away with

- **Pre** can be slow, therefore it can explain, review and be signed. The price is that the explanation
  has to genuinely exist, not be reconstructed afterwards.
- **In** can be inaccurate, but it cannot be slow and it cannot be down. So it accepts degrading to
  rules, accepts challenging anything suspicious, and accepts a model that only sees five percent of
  traffic.
- **Post** can be coarse, but it cannot miss. Its headline metric is therefore not accuracy but "were the
  cases we later found ever in the queue at the time".

In one line: **pre buys explanation, in buys speed, post buys coverage.** The three conflict, which is
why there are three systems.

## Two traps at the boundary

**The first trap: using a post-hoc label as if it were real-time.** A field that settles at T+1 is
treated as a live feature, and the offline numbers become beautiful. Chapter 7 exists to prevent this.

**The second trap: holding post to an in-flight metric.** The in-flight KPI is loss reduction at a fixed
false-decline rate; the post KPI is queue precision and miss rate. Average them into one "risk accuracy"
and you get a number that guides neither policy nor staffing.

The next part goes back to classification: what actually decides what a risk-control system looks like.
