# Lab 06 · measured result

One run on 2026-12-10, on the second surface. Reproduce with `python3 -m admission`; the run directory
is named from the dataset hash, so an identical run lands in an identical path.

| | |
|---|---|
| dataset | D2, `accepted_2007_to_2018Q4.csv`, sha256 `3eae03c28fd9d2e8…`, 1,675,133,810 bytes |
| rows | 2,260,701 applications, 151 columns, 2007-06 to 2018-12 |
| loaded | 2,260,668 (33 rows with an unparseable issue date, reported rather than guessed) |
| matured | 453,809 before 2015-01, 894,290 after |
| bad rate | 0.1925 in the fit window, 0.2148 in the test window |
| runtime | 16 s load, 40 s as-of pass, 2 s fit |
| **base edits** | **none** — `git diff rcf/` is empty |

## The scorecard

| metric | value |
|---|---|
| KS | 0.300 |
| Brier | 0.1544 (0.1687 for a constant base-rate prediction) |
| score PSI, train vs test | 0.024 |

IV by feature: `rate` 0.537, `term` 0.239, `grade` 0.116, `fico` 0.102, `dti` 0.089, everything else
under 0.06.

`rate` dominating is worth stating rather than tuning away: the interest rate was set by the lender
*using* its own risk assessment, so the strongest input to the model is a previous scoring decision.
That is legitimate for a model of "who defaults among those accepted" and useless for a model of "who
should be accepted" — it encodes a decision the model is supposed to make.

## Calibration, and what the error actually is

| band | loans | predicted | actual |
|---|---|---|---|
| 0.020-0.048 | 89,429 | 0.0375 | 0.0448 |
| 0.048-0.075 | 89,429 | 0.0617 | 0.0842 |
| 0.075-0.097 | 89,429 | 0.0864 | 0.1176 |
| 0.097-0.119 | 89,429 | 0.1081 | 0.1487 |
| 0.119-0.145 | 89,429 | 0.1312 | 0.1792 |
| 0.145-0.179 | 89,429 | 0.1609 | 0.2107 |
| 0.179-0.225 | 89,429 | 0.2008 | 0.2476 |
| 0.225-0.285 | 89,429 | 0.2533 | 0.2940 |
| 0.285-0.376 | 89,429 | 0.3271 | 0.3550 |
| 0.376-0.628 | 89,429 | 0.4511 | 0.4662 |

Worst band error 0.0498, mean 0.033 — **every band under-predicts**, and the reason is one number
above: the bad rate moved from 0.1925 to 0.2148 between the two windows. The model is not
mis-specified; the world moved. Which is exactly why calibration is a monitoring number rather than a
one-off validation, and why evaluating a vintage-sensitive scorecard on a single held-out slice
understates the problem.

## The as-of pass, and the three things it caught

**The endogeneity trap that measured itself.** `member_id` is blank throughout this export, so there
is no borrower to hang history on. The pass was keyed on `addr_state` instead — 49 values, all
repeating. That works mechanically and produces a feature that is partly a clock, because a state
accumulates loans monotonically over 11 years. The per-feature PSI says so:

| feature | PSI train vs test |
|---|---|
| `prior_bad` | **0.855** |
| `prior_loans` | **0.837** |
| `utilisation` | 0.058 |
| `rate` | 0.047 |
| `fico` | 0.020 |
| everything else | under 0.01 |

Two features sit 14 to 40 times above the next worst. A score-level PSI of 0.024 would have hidden
them completely.

**The ordering trap.** The export is sorted newest-first. The first version of the as-of pass walked
the file order, which means every application was read *after* the loans that came later were written
into the store, so "prior activity" meant "all activity". The numbers still looked plausible. The fix
is a named `chronological_order()` with its own test, because the defect is invisible in the output.

**The label vocabulary.** 2,749 rows carry `Does not meet the credit policy. Status:Charged Off` and
`… Status:Fully Paid`. Read as unrecognised strings they become immature, which silently drops the
only funded-but-policy-rejected slice in the dataset. Read by substring they are the best proxy this
export offers for the population the model never sees.

## Vintages, with the matured share beside the rate

| cohort | loans | matured | matured share | bad rate |
|---|---|---|---|---|
| 2014Q2 | 55,349 | 52,456 | 94.8% | 0.186 |
| 2016Q2 | 97,854 | 62,949 | 64.3% | 0.254 |
| 2017Q2 | 105,451 | 44,492 | 42.2% | 0.238 |
| 2018Q2 | 130,772 | 18,449 | 14.1% | 0.181 |
| 2018Q3 | 128,194 | 10,309 | 8.0% | 0.099 |
| 2018Q4 | 128,412 | 5,030 | 3.9% | 0.024 |

The fall after 2016 is not a policy success, and the `matured share` column is the reason. Only 3.9% of
the 2018Q4 book has resolved, and the loans that resolve first are the ones that end early — repaid
ahead of schedule, or charged off in the first few months. The cohort's 2.4% is a rate computed on the
fastest 3.9%, not on the cohort.

The first version of this table listed only resolved loans, which made the same number look like a
cohort rather than like a censored sample. Adding the share is the fix, and it costs one column.

## Per-cohort monitoring: the average hides the collapse

The same effect, measured on the score rather than on the outcome:

| cohort | loans | bad rate | predicted | KS | worst band error |
|---|---|---|---|---|---|
| 2015Q1 | 76,803 | 0.201 | 0.188 | 0.321 | 0.020 |
| 2016Q2 | 62,949 | 0.254 | 0.236 | 0.301 | 0.038 |
| 2018Q2 | 18,449 | 0.181 | 0.182 | 0.278 | 0.100 |
| 2018Q3 | 10,309 | 0.099 | 0.189 | 0.265 | 0.278 |
| 2018Q4 | 5,030 | 0.024 | 0.182 | 0.089 | 0.416 |

The whole-test calibration figure is a 0.0498 worst band error. Inside 2018Q4 it is 0.416, and the KS
falls from 0.321 to 0.089. A dashboard reporting only the aggregate would call this model stable.

Neither number is model decay. The score is fine; the cohorts have not finished. But that is exactly
the point of computing the metrics per cohort: the aggregate cannot distinguish "the model broke" from
"the book has not resolved", and those two need opposite responses.

## The strategy matrix: a decision that lives in a document

`config/strategy-matrix.json` turns a probability into approve, review or decline, with an amount
ceiling and a rate multiplier. On the 894,290 test loans:

| | |
|---|---|
| approve | 559,015 (62.5%) |
| review | 293,212 (32.8%) |
| decline | 42,063 (4.7%) |
| approved volume | 6,268,566,625 |
| expected default among approvals | 0.1019 |
| expected default of the whole test book | 0.2148 |

The approvals carry half the risk of the book they came from, which is what a matrix is for. Four
reasons account for every decision, in this order: the core book band (233,349), the marginal band
(197,203), one override (183,990) and the lowest-risk band (128,463).

That third entry is worth pausing on. A single override — *long tenor at elevated risk* — moves 20.6% of
the book from approve to review. One line of JSON with that much leverage is the argument for treating
the matrix as a reviewed artefact with a version and a replay, not as a setting somebody edits on a
Friday.

And the boundary: the operator vocabulary is closed, at `pd`/`amount` with comparisons and
`grade`/`purpose`/`term` with membership. A new operator is a change to `admission/policy.py`, reviewed
as code. The milestone's falsifier was "the matrix cannot express a decision without a code path" — so
the test asserts the opposite of a leak: an unknown operator and an unknown field are **load errors**,
which is what keeps a policy from silently not applying.

## Reject inference: two things can be measured, one cannot

**Measured, 1.** 2,749 loans were funded with `Does not meet the credit policy. Status:...` — the
lender's own policy said no and someone overrode it. Among the resolved ones the bad rate is 0.2768
against 0.1996 for the standard book, a ratio of 1.39. That is a real sample of a policy-refused
population, with outcomes, and it says the refused book is worse — though not randomly worse: an
override usually exists because someone thought the loan was better than its score.

**Measured, 2.** Every funded loan has an outcome, so a stricter cut-off can be simulated with results
attached. At `pd > 0.20` the policy would refuse 35.1% of the book, and those loans' realised bad rate
is 0.3551 against 0.3248 predicted. That gap is the bias a refit on the retained 64.9% would inherit:
measured, not assumed.

**Not measurable.** The applicants who were never funded. `conditional_rate()` will compute a blended
rate for them, but it has no default for the assumption and it returns `"conditional": true` plus a
note saying the number must never be quoted as portfolio risk. On this dataset that is where reject
inference has to stop, and stopping there is the finding.


## What this run cannot say

Approved loans only: the rejected population is absent by construction, so this models who defaulted
among those already accepted, never who should be accepted. Reject inference is implemented nowhere
yet, and on this data it could be demonstrated but not validated. There is also no reviewer and no
production traffic, so nothing here speaks to how the score behaves on applicants the policy would
refuse.
