#!/usr/bin/env python3
"""Batch admission on the second surface: as-of features, a scorecard, calibration, vintages.

    python3 -m admission                    # full ledger
    python3 -m admission --limit 200000     # smoke run
    python3 -m admission --train-cap 80000  # how many matured rows the Newton step sees

The surface exists to answer one question about the base: **does building it require editing `rcf/`?**
Everything the base provides is used as-is — the manifest gate, the event contract, both feature-store
implementations and their consistency check, the decision log, the evidence bundle. What is new here is
only what is specific to batch admission: WOE bins, a logistic fit, calibration bands, vintages.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

from rcf.evaluation import write_bundle
from rcf.manifest import require

from .ledger import IMMATURE, Applications, build_as_of_features, chronological_order, consistency_sample, load
from .monitor import bands, brier, ks, psi, vintage
from .scorecard import Scorecard, design, fit_binning, fit_logistic

ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = ROOT / "admission_runs"

# Application fields plus the three point-in-time history features. The split matters: the first
# group is known from the application, the second only from the store, and a model without the
# second group would be a model that cannot tell a first-time borrower from a returning one.
FEATURES = (
    "fico", "dti", "log_income", "amount", "rate", "term", "grade",
    "delinq", "inquiries", "utilisation", "prior_loans", "prior_bad",
)

SPLIT_MONTH = 96  # 2015-01, expressed as months since 2007-01


def _rows(apps: Applications, as_of, indices):
    out = {}
    for index in indices:
        if apps.status[index] == IMMATURE:
            continue
        out[index] = {
            "fico": float(apps.fico[index]),
            "dti": apps.dti[index],
            "log_income": math.log1p(max(apps.income[index], 0.0)),
            "amount": apps.amount[index],
            "rate": apps.rate[index],
            "term": float(apps.term[index]),
            "grade": float(apps.grade[index]),
            "delinq": float(apps.delinq[index]),
            "inquiries": float(apps.inquiries[index]),
            "utilisation": apps.utilisation[index],
            "prior_loans": float(as_of.prior_loans[index]),
            "prior_bad": float(as_of.prior_bad[index]),
        }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", default="d2")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--train-cap", type=int, default=80000)
    parser.add_argument("--iterations", type=int, default=6)
    parser.add_argument("--out", default=str(OUT_ROOT))
    args = parser.parse_args(argv)

    entry = require(args.dataset)
    record = next((f for f in entry["files"] if f["path"].endswith(".csv")), None)
    if record is None:
        raise SystemExit("the manifest entry for d2 has no csv")
    source = ROOT / record["path"]
    if not source.exists():
        raise SystemExit(f"{source} is in the manifest but not on disk; fetch it first")

    started = time.time()
    apps = load(source, limit=args.limit)
    print(f"loaded {len(apps):,} applications over {len(apps.grade_names)} grades "
          f"in {time.time() - started:.1f}s (skipped {apps.skipped} unparseable dates)")
    print("statuses:", ", ".join(f"{k}={v:,}" for k, v in sorted(apps.status_counts.items(), key=lambda kv: -kv[1])))

    # The export is sorted newest-first, so the pass needs an explicit chronological order. This is
    # not a detail: walking the file order turns "prior loans" into "all loans" and every number
    # downstream inherits the mistake.
    order = chronological_order(apps)
    started = time.time()
    as_of = build_as_of_features(apps, order)
    print(f"as-of features in {time.time() - started:.1f}s; "
          f"{sum(1 for v in as_of.prior_loans if v):,} applications had prior activity in their state")

    checked = consistency_sample(apps, order)
    print("online/offline consistency:", checked)

    train_idx = [i for i in range(apps.rows) if apps.issue_month[i] < SPLIT_MONTH]
    test_idx = [i for i in range(apps.rows) if apps.issue_month[i] >= SPLIT_MONTH]
    train = _rows(apps, as_of, train_idx)
    test = _rows(apps, as_of, test_idx)
    print(f"train {len(train):,} matured applications, test {len(test):,} matured applications")

    if len(train) < 1000 or len(test) < 100:
        raise SystemExit("not enough matured loans on one side of the split; use the full ledger")

    train_items = sorted(train.items())[: args.train_cap]
    labels = [apps.status[i] for i, _ in train_items]
    binnings = {name: fit_binning([row[name] for _, row in train_items], labels, name=name) for name in FEATURES}
    columns = [[binning.transform(row[name]) for _, row in train_items] for name, binning in binnings.items()]

    started = time.time()
    beta = fit_logistic(columns, labels, iterations=args.iterations)
    print(f"scorecard fitted on {len(train_items):,} rows in {time.time() - started:.1f}s")

    card = Scorecard(binnings=binnings, beta=beta)
    test_items = sorted(test.items())
    predictions = [card.score(row) for _, row in test_items]
    actual = [apps.status[i] for i, _ in test_items]

    train_predictions = [card.score(row) for _, row in train_items]
    metrics = {
        "applications": apps.rows,
        "matured_train": len(train),
        "matured_test": len(test),
        "train_bad_rate": round(sum(labels) / len(labels), 4),
        "test_bad_rate": round(sum(actual) / len(actual), 4),
        "ks": ks(predictions, actual),
        "brier": brier(predictions, actual),
        "brier_of_base_rate": brier([sum(actual) / len(actual)] * len(actual), actual),
        "psi_train_vs_test": psi(train_predictions, predictions),
        "iv": card.iv_table,
        "coefficients": {name: round(value, 4) for name, value in zip(("intercept",) + FEATURES, beta)},
        "consistency_comparisons": checked.comparisons,
        "consistency_mismatches": len(checked.mismatches),
    }
    band_table = bands(predictions, actual)
    # Per-feature PSI, because a single score PSI hides which feature moved. The point-in-time
    # features on this dataset are expected to move a lot: their entity is geography, and geography
    # accumulates loans monotonically, so the feature is partly a clock. That is a finding, not a
    # bug, and it is only visible when the drift is attributed per feature.
    metrics["psi_by_feature"] = {
        name: psi([row[name] for _, row in train_items], [row[name] for _, row in test_items])
        for name in FEATURES
    }
    metrics["calibration_worst_band_error"] = round(max(b.error for b in band_table), 4)
    metrics["calibration_mean_error"] = round(sum(b.error for b in band_table) / len(band_table), 4)
    vintage_table = vintage([apps.issue_month[i] for i in range(apps.rows) if apps.status[i] != IMMATURE],
                            [apps.status[i] for i in range(apps.rows) if apps.status[i] != IMMATURE])

    run_name = f"{args.dataset}-{record['sha256'][:10]}"
    if args.limit:
        run_name += f"-limit{args.limit}"
    run_dir = Path(args.out) / run_name
    write_bundle(
        run_dir,
        dataset={"id": args.dataset, "sha256": record["sha256"], "path": record["path"],
                 "rows": record.get("rows")},
        config={"run": run_name, "features": list(FEATURES), "split_month": SPLIT_MONTH,
                "train_cap": args.train_cap, "iterations": args.iterations,
                "as_of_features": ["prior_loans", "prior_bad", "prior_amount"]},
        metrics=metrics,
        notes=(
            "Approved loans only: the rejected population is absent by construction, so this is a "
            "model of who defaulted among those already accepted, never of who should be accepted. "
            "Immature loans are excluded from fitting and from the test labels. Cohorts are not "
            "compared at equal age because the export carries a terminal status rather than a "
            "payment history, so later vintages look better partly because their losses have not "
            "happened yet. member_id is blank throughout this export, so borrower-level history does "
            "not exist: the as-of features are keyed on addr_state, which accumulates loans "
            "monotonically and therefore doubles as a clock. The mechanism is exercised correctly; "
            "the feature is confounded, and that is the honest result rather than a tuning problem."
        ),
    )
    (run_dir / "calibration.json").write_text(json.dumps([b.__dict__ for b in band_table], indent=2))
    (run_dir / "vintage.json").write_text(json.dumps(vintage_table, indent=2))

    print()
    print(f"bundle: {run_dir}")
    print(f"  KS {metrics['ks']}   brier {metrics['brier']} (base rate {metrics['brier_of_base_rate']})"
          f"   PSI {metrics['psi_train_vs_test']}")
    print(f"  calibration: worst band error {metrics['calibration_worst_band_error']},"
          f" mean {metrics['calibration_mean_error']}")
    print("  IV:", ", ".join(f"{name} {value}" for name, value in sorted(card.iv_table.items(), key=lambda kv: -kv[1])[:5]))
    print()
    print("  band     loans   predicted   actual")
    for band in band_table:
        print(f"  {band.lo:.3f}-{band.hi:.3f} {band.count:8,d}   {band.predicted:8.4f}  {band.actual:7.4f}")
    print()
    print("  vintage            loans     bad rate")
    for row in vintage_table[:: max(1, len(vintage_table) // 10)]:
        print(f"  {row['cohort']:<16} {row['loans']:7,d}     {row['bad_rate']:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
