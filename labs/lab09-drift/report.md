# Lab 09 · measured result

One run on 2026-12-11 on D2 (2,260,668 applications, issues 2007-06 to 2018-12). Reproduce with
`python3 -m drift`.

| | |
|---|---|
| dataset | D2 Lending Club, sha256 `3eae03c2…`, 1,675,133,810 bytes |
| matured applications | 1,348,099 carry a resolved label |
| versions | cuts at 2012Q1, 2013Q1, 2014Q1, 2015Q1 |
| runtime | 1 min 40 s (16 s load, 17 s as-of, 4 fits, 88 cohort scorings) |
| half-lives estimated | **0** |

## What the series say

KS by version against the cohort it scores, selected points:

| version | first | +1 | +2 | +6 | +11 | +16 | 2nd last | last |
|---|---|---|---|---|---|---|---|---|
| 2013Q1 | 0.259 | 0.273 | 0.266 | 0.298 | 0.322 | 0.263 | 0.237 (2018Q3) | **0.081** (2018Q4) |
| 2014Q1 | 0.271 | 0.296 | 0.304 | 0.330 | 0.247 | 0.284 | 0.243 | **0.099** |
| 2015Q1 | 0.321 | 0.323 | 0.340 | 0.251 | 0.276 | — | 0.265 | **0.088** |

Three versions, twenty-four to sixteen cohorts each, and the shape is the same every time: flat or
slightly rising for the whole window, then a cliff in the final cohort.

## The two answers, and why only one of them counts

| version | cohorts | halved at (all cohorts) | halved at (last cohort removed) |
|---|---|---|---|
| 2013Q1 | 24 | +23 quarters | never (censored at 22) |
| 2014Q1 | 20 | +19 quarters | never (censored at 18) |
| 2015Q1 | 16 | +15 quarters | never (censored at 14) |

The full-series reading is the flattering one: a median half-life of 19 quarters, range 15–23, which
would justify a refit every four to five years. It is manufactured by a single cohort.

**Remove 2018Q4 and no version halves at all**, in any window up to 22 quarters. The series does not
decay; it ends.

## Why the final cohort is not a measurement

| cohort | matured share | KS |
|---|---|---|
| 2018Q3 | 8.0% | 0.24–0.27 |
| 2018Q4 | **3.9%** | 0.08–0.10 |

A loan issued in 2018Q4 that has already resolved by the end of the sample is the fastest-resolving
3.9% of that quarter — early charge-offs and quick payoffs. The labelled subset is not a sample of the
cohort, it is the tail of it, and the scorecard's discrimination against that tail is a different
quantity from its discrimination against the population.

The same cohort was already flagged in M4: the vintage table showed a 2.43% bad rate for 2018Q4, and
adding `matured_share` showed it was a 3.9% slice, not a policy success. M7 finds the same artefact
wearing a different hat: this time it presents as a decay rate.

## The exponential is the wrong model, and the fit says so

For the 2013Q1 version the series halves at +23 quarters, and an exponential through the same points
implies a half-life of 40.4 quarters with R² 0.18. Reporting "half-life 40 quarters" would be a
forty-quarter claim supported by an eighteen-percent fit; reporting nothing would discard a real
observation. The run reports the crossing as measured, keeps the fitted parameter beside it, and marks
the shape as not exponential. All three measurable versions carry that mark.

## The version that could not be fitted

2012Q1 is refused: the fit returns an all-zero coefficient vector, because the normal equations are
singular on that window. The guard exists because the failure is otherwise silent and plausible — an
all-zero scorecard predicts a constant 0.5, which comes out as **KS exactly 0.00 and Brier exactly
0.25**, a perfect-looking "this model never worked" series that is really "this model was never fitted".
The run says so and skips the version instead of plotting the zeros.

## What the falsifier caught

`09` predicted this milestone might end with the half-life unresolved because the evaluation window is
short. It did, by a route the plan did not anticipate: the window is long enough (24 quarters) and the
decay still is not identified, because it is one censored cohort rather than a rate.

The output therefore leads with a censored bound, not a number. Anyone who wants "refit every N
quarters" from this data has to say which cohort they are willing to call a model failure, and defend
that 3.9% slice as representative. It is not.

## What this run cannot say

- It cannot say the model is stable. A flat KS to 2018 is compatible with a population that shifted and
  a model that tracked it by accident, and one dataset cannot separate those.
- It cannot say refits are unnecessary. It says the *evidence* for a refit cadence is not here, which is
  a different statement and the only one the data supports.
- It cannot measure drift on D2's censored tail at all. The mature answer needs a cohort that is mature
  at the end of the window, and this export ends eight months before its loans resolve.
