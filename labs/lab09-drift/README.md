# Lab 09 · Drift and the half-life that is not there

**The question**: how long does a scorecard version stay useful, and can that be measured on this data?

```bash
python3 scripts/fetch_datasets.py d2    # 1.7 GB
python3 labs/lab09-drift/run.py         # about 2 minutes
```

## What it runs

1. **Four versions**, each a scorecard fitted on every matured application before its cut
   (2012Q1, 2013Q1, 2014Q1, 2015Q1).
2. **Every matured cohort after the cut**, scored by that version, with KS, Brier, worst calibration
   band and the cohort's matured share.
3. **A decay estimate per version**, plus the same estimate with the final cohort removed — because a
   decay that exists only when one cohort is included is that cohort's artefact.
4. **A refusal**: a version whose design is singular is reported as unfitted rather than as a series of
   zeros.

## What to look at

- The two decay numbers per version: the crossing the series shows, and the exponential parameter the
  same points imply. They disagree by a factor of two and the R² says why.
- `matured_share` on the last two cohorts before reading any decay at all. That column is the whole
  finding.
- `decay_without_tail` against `decay`. In this run one of them halves and the other does not, and the
  difference is a single cohort measured on 3.9% of its loans.

## What it cannot say

Nothing here establishes a half-life. With the censored tail removed, no version halves inside its
window, so the honest output is a censored bound and a shape warning — not a number to plan a refit
cadence around. That is the falsifier in `09` doing its job: the resolution is not there, so it is
reported as unresolved instead of fitted anyway.
