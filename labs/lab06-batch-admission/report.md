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

## Vintages

| cohort | loans | bad rate |
|---|---|---|
| 2010Q2 | 3,006 | 0.147 |
| 2012Q2 | 10,447 | 0.170 |
| 2014Q2 | 52,456 | 0.186 |
| 2016Q2 | 62,949 | 0.254 |
| 2018Q2 | 18,449 | 0.181 |
| 2018Q4 | 5,030 | 0.024 |

The fall after 2016 is not a policy success. Those cohorts are the least matured, so their losses have
not happened yet — and the export carries a terminal status rather than a payment history, so cohorts
cannot be compared at equal age. The last row is the sharpest form of the warning: 5,030 loans in
2018Q4 have reached a terminal status at all, and only the fast-resolving ones have, which is why the
cohort reads 2.4% instead of something near 20%. That caveat is in `metrics.json`, in the bundle
notes, and here, because a vintage chart read without it is an argument for loosening policy at
exactly the wrong moment.

## What this run cannot say

Approved loans only: the rejected population is absent by construction, so this models who defaulted
among those already accepted, never who should be accepted. Reject inference is implemented nowhere
yet, and on this data it could be demonstrated but not validated. There is also no reviewer and no
production traffic, so nothing here speaks to how the score behaves on applicants the policy would
refuse.
