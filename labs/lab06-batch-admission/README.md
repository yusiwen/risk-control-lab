# Lab 06 · Point-in-time features, a scorecard, and why calibration outranks AUC

**The question**: what does a batch admission model look like when the time axis is treated as a
constraint rather than as a column?

```bash
python3 scripts/fetch_datasets.py d2      # 1.6 GB, anonymous
python3 labs/lab06-batch-admission/run.py # about five minutes on the full ledger
```

## What it runs

1. **A chronological as-of pass.** For each application, the store is asked what it knew at that
   instant, and only then is the loan written into it. Reversing those two lines produces a feature
   that knows about the loan it is predicting.
2. **A scorecard.** Quantile bins, weight of evidence, then Newton-Raphson on the binned design.
3. **Calibration, KS, PSI and vintages.** Not AUC: a scorecard can rank well and be calibrated badly,
   and the second fact misprices every loan and misstates the provision.
4. **The base's own consistency check**, unchanged, on a sample of the same observations.

## The two things this dataset teaches by refusing to cooperate

- **The export is sorted newest-first.** An as-of pass walking the file order reads every application
  after writing the loans that came later, so "prior activity" silently becomes "all activity". The
  feature still produces plausible numbers, which is why the ordering lives in its own function.
- **`member_id` is blank throughout.** There is no borrower key, so borrower-level history does not
  exist here. The pass is keyed on `addr_state` instead, which works — and produces a feature that is
  partly a clock, because a state accumulates loans monotonically. Watch the per-feature PSI in the
  bundle: that drift is the honest result, not a tuning problem.

## What to look at

- `calibration.json` — predicted against realised per band. The worst band error is the number a
  pricing meeting needs.
- `vintage.json` — bad rate by origination quarter, with the caveat that cohorts are not compared at
  equal age: the export carries a terminal status, not a payment history, so later vintages look
  better partly because their losses have not happened yet.
- `metrics.json` — `psi_by_feature`, which is where a feature that is secretly a clock shows up.

## What it cannot say

The export contains approved loans only. The rejected population is absent by construction, so this
models who defaulted among those already accepted — never who should be accepted. Reject inference is
a separate mechanism, and on this data it can be implemented but not validated.
