# Chapter 7 · Batch: as-of semantics and scorecards

> **Status**: written. Every number below comes from `labs/lab06-batch-admission/report.md`, on the
> full Lending Club export (2,260,701 applications, 2007–2018).

## The question it answers

Why does the same model look excellent offline and behave like a different model in production?

The usual answer is "the data drifted". That sentence is true and useless. This chapter is about the
three mechanisms that produce it, in the order they bite: the as-of join, the entity key, and the
label vocabulary. All three were found by building the second decision surface, not by reasoning
about it.

## What as-of means

Every feature answers one question: **what was this value at the instant the decision was made**.
Not "what is it now", not "what is it in the table that gets refreshed nightly".

The implementation has two halves that must agree:

- **Offline**, observations are append-only. Each row carries the instant it became true.
- **Online**, the same observations are preloaded and read as a point lookup at the decision instant.

The contract is not "both implementations exist". It is "both answer identically", and that is
checkable: feed both the same observations, then ask both the same questions and compare. On this
surface, 3,000 as-of reads across 50 subjects and 20 instants produced zero mismatches — using the
base's checker unchanged, on a surface that did not exist when the checker was written.

The pass itself is three lines of discipline:

```python
snapshot = store.snapshot(event.subject, AS_OF_FEATURES, event.event_time)  # read
frame.prior_loans[row] = loans                                              # use
store.put(event.subject, "prior_loans", event.event_time, loans + 1)        # then write
```

Reverse the first and last line and the feature knows about the loan it is predicting. The offline
numbers become excellent for a reason nobody can reproduce in production, and the code still looks
like feature engineering.

## Trap 1 · the file order is not chronological

The first version of this pass walked the export row by row. The export is sorted **newest-first**:
row one is `Dec-2015`. So every application was read *after* the loans that came later had been
written into the store, and "prior activity" quietly meant "all activity".

Nothing about the output looked wrong. The feature had a plausible distribution, the model fit, the
KS was respectable. This is the worst kind of defect — one that leaves a number where it should
leave a hole — and it is why the ordering lives in a named function with its own test:

```python
def chronological_order(apps):
    """Row indices in issue order — which is not file order."""
    return sorted(range(apps.rows), key=lambda index: (apps.issue_month[index], index))
```

A test asserts the sequence on a fixture whose rows are deliberately out of order. The test is not
checking arithmetic; it is checking that the pass never assumes the file was nice.

## Trap 2 · the entity key may not exist

An as-of feature needs something to hang history on. On this export, `member_id` — the obvious
candidate — is **blank for every row**. There is no borrower key, so borrower-level history cannot be
computed at all.

The pass was re-keyed on `addr_state`: 49 values, all repeating, so the mechanism runs. And it
produces a feature that is partly a clock, because a state accumulates loans monotonically across
eleven years. The model then learns "later" while believing it learned "riskier".

Per-feature population stability index, fit window (2007–2014) against test window (2015–2018):

| feature | PSI |
|---|---|
| `prior_bad` | **0.855** |
| `prior_loans` | **0.837** |
| `utilisation` | 0.058 |
| `rate` | 0.047 |
| `fico` | 0.020 |
| everything else | under 0.01 |

Two features sit 14 to 40 times above the next worst. A single score-level PSI of 0.024 would have
hidden both completely — which is the practical argument for attributing drift per feature rather
than per score.

The lesson is not "key on geography". It is that **the value of an as-of feature is bounded by the
quality of its entity key**, and that a key which exists but does not mean what you want produces a
feature that passes every mechanical check. If this dataset had carried `member_id`, the same pass
would have produced a genuinely useful feature. It did not, and the honest move is to publish the
PSI table rather than quietly drop the column and claim the mechanism works.

## Trap 3 · the label vocabulary hides rows

2,749 rows carry `Does not meet the credit policy. Status:Charged Off` and
`… Status:Fully Paid`. Matched against a list of exact statuses they become "unknown" and are
dropped. They are in fact the only funded-but-policy-rejected slice in the export — the nearest
thing to a reject sample this data contains, and the only rows that say anything about the
population the model never sees.

Reading the label by substring keeps them. Thirty-three rows with an unparseable issue date are
counted and reported, not silently repaired.

## The scorecard, and the strongest feature being a decision

Quantile bins, then weight of evidence, then Newton–Raphson on the binned design. On the fit window:

| metric | value |
|---|---|
| matured applications | 453,809 fit / 894,290 test |
| KS | 0.300 |
| Brier | 0.1544 (0.1687 for a constant base-rate prediction) |
| score PSI | 0.024 |

IV by feature: `rate` 0.537, `term` 0.239, `grade` 0.116, `fico` 0.102, `dti` 0.089, everything else
under 0.06.

`rate` dominating is worth stating rather than tuning away. The interest rate was set by the lender
*using its own risk assessment*, so the strongest input to this model is a previous scoring decision.
For a model of "who defaults among those accepted" that is legitimate. For a model of "who should be
accepted" it is circular — it encodes the very decision the model is supposed to inform.

## Calibration is the number that gets used

| band | loans | predicted | actual |
|---|---|---|---|
| 0.020–0.048 | 89,429 | 0.0375 | 0.0448 |
| 0.075–0.097 | 89,429 | 0.0864 | 0.1176 |
| 0.145–0.179 | 89,429 | 0.1609 | 0.2107 |
| 0.285–0.376 | 89,429 | 0.3271 | 0.3550 |
| 0.376–0.628 | 89,429 | 0.4511 | 0.4662 |

Worst band error 0.0498, mean 0.033 — and **every band under-predicts**. The cause is one number: the
bad rate moved from 0.1925 in the fit window to 0.2148 in the test window.

So the model is not mis-specified. The world moved between the two windows, and a scorecard fitted on
the earlier one will under-price the later one until it is recalibrated. That is why calibration is a
*monitoring* number rather than a one-off validation: it is the instrument that notices the
population changed, and it notices it long before ranking metrics do. A model can keep a KS of 0.30
for years while its calibration drifts past anything a pricing committee would accept.

Vintages make the same point from the other side:

| cohort | loans | bad rate |
|---|---|---|
| 2010Q2 | 3,006 | 0.147 |
| 2014Q2 | 52,456 | 0.186 |
| 2016Q2 | 62,949 | 0.254 |
| 2018Q2 | 18,449 | 0.181 |
| 2018Q4 | 5,030 | 0.024 |

The fall after 2016 is not a policy success. Those cohorts are the least matured, so their losses
have not happened yet — and because the export carries a terminal status rather than a payment
history, cohorts cannot be compared at equal age. The last row states the problem at its sharpest:
only 5,030 loans in 2018Q4 have resolved at all, and the ones that resolve first are the ones that end
early, so the cohort reads 2.4%. A vintage chart read without that caveat is an argument for
loosening policy at exactly the wrong moment.

## The strategy matrix

The output of a batch surface is not a cut-off. It is a matrix: risk grade crossed with customer
value and requested amount, each cell naming an approve/decline/review decision plus an amount and a
price. It is a configuration asset owned jointly by business and risk, versioned like code, and
replayed like a decision — because when someone asks in March why a February applicant was declined,
the answer has to be the matrix cell that was live in February, not the one that is live now.

## Reject inference

The export contains approved loans only: the rejected population has no outcome by construction. Any
model fitted on it learns who defaulted among those already accepted, which is a different question
from who should be accepted — and the difference grows as the policy tightens, because a tighter
policy puts more of the funded population exactly at the boundary the model cannot see.

Reject inference is a family of techniques for guessing at the missing outcomes. On this data it can
be implemented and demonstrated; it cannot be validated, because there is nothing to validate against.
That distinction belongs in the report, not in a footnote.

## What the base needed: nothing

The falsifier for this whole project was one command: `git diff rcf/` after the second surface went
green. It came back empty.

The manifest gate, the event contract, both feature-store implementations with their consistency
checker, the decision log and the evidence bundle were used as written. What was new — WOE bins, the
logistic fit, calibration bands, PSI, vintages — lives in `admission/monitor.py`, and that placement
is also part of the result: these are batch-surface metrics, not kernel. Putting them in the base
would have been the premature abstraction that a second surface is supposed to expose, not commit.

## The test for the chapter

You should finish able to write the line that answers *"how many delinquencies did this customer have
in the 90 days before 2025-03-01"* — and to say why the answer is not a join:

```sql
SELECT count(*) FROM delinquency_events
WHERE customer_id = :customer
  AND occurred_at >  :as_of - interval '90 days'
  AND occurred_at <= :as_of          -- both bounds, and the upper one is not optional
  AND recorded_at  <= :as_of         -- the row must have existed at decision time
```

The second bound stops the future leaking in. The third stops a backfill from rewriting the past.
Both are consequences of the same rule: a feature may only know what the system knew, and "what the
system knew" is a property of the timestamp, not of the table.
