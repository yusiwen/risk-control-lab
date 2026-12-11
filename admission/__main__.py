#!/usr/bin/env python3
"""Batch admission on the second surface: as-of features, a scorecard, calibration, vintages, a
strategy matrix and the reject-inference boundary.

    python3 -m admission                    # full ledger
    python3 -m admission --limit 200000     # smoke run
    python3 -m admission --train-cap 80000  # how many matured rows the Newton step sees
    python3 -m admission --policy config/strategy-matrix.json

The surface exists to answer one question about the base: **does building it require editing `rcf/`?**
Everything the base provides is used as-is — the manifest gate, the event contract, both feature-store
implementations and their consistency check, the decision log, the evidence bundle. What is new here is
only what is specific to batch admission: WOE bins, a logistic fit, calibration bands, vintages, the
matrix and the measurement of what the missing rejected population would cost.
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
from .monitor import bands, brier, cohort_metrics, ks, psi, vintage
from .policy import StrategyMatrix, summarise
from .reject import conditional_rate, exception_anchor, tightening_experiment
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
    parser.add_argument("--policy", default=str(ROOT / "config" / "strategy-matrix.json"),
                        help="the strategy matrix; without it the run produces scores but no decisions")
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

    # Vintages include the immature rows, because the matured share is a column of the table and not a
    # footnote to it. Filtering them out first is how a cohort with 15% resolved loans reports a bad
    # rate that looks like the start of a policy success.
    vintage_table = vintage([apps.issue_month[i] for i in range(apps.rows)],
                            [apps.status[i] for i in range(apps.rows)])
    if vintage_table:
        metrics["least_matured_cohort"] = min(vintage_table, key=lambda row: row["matured_share"])["cohort"]

    # Per-cohort monitoring: the question is never "did the score drift" but "which vintage drifted",
    # and a single PSI over a four-year test window averages populations that are different books.
    quarter_of = {}
    for index, _ in test_items:
        month = apps.issue_month[index]
        quarter_of[index] = f"{2007 + month // 12}Q{(month % 12) // 3 + 1}"
    cohort_table = cohort_metrics(predictions, actual, [quarter_of[i] for i, _ in test_items])
    metrics["cohort_metrics"] = cohort_table

    # The strategy matrix. This is the milestone's falsifier in executable form: if a decision needed a
    # code path, it would have to be added to policy.py, and the matrix would not be a policy asset.
    policy_path = Path(args.policy)
    policy_summary = None
    policy_meta = {"path": args.policy, "name": None, "version": None}
    sample = []
    if policy_path.exists():
        matrix = StrategyMatrix.load(policy_path)
        print()
        print(matrix.describe())
        decisions = []
        for (index, _), pd_value in zip(test_items, predictions):
            decisions.append(matrix.decide(
                pd_value, apps.amount[index],
                grade=apps.grade_names[apps.grade[index]] if apps.grade_names else str(apps.grade[index]),
                term=int(apps.term[index]),
            ))
        policy_summary = summarise(decisions)
        policy_meta = {"name": matrix.name, "version": matrix.version,
                       "path": str(policy_path.relative_to(ROOT))}
        policy_summary["matrix"] = policy_meta
        approved_scores = [p for p, d in zip(predictions, decisions) if d.action == "approve"]
        policy_summary["approved_expected_default"] = (
            round(sum(approved_scores) / len(approved_scores), 4) if approved_scores else 0.0
        )
        metrics["policy"] = policy_summary
        # A sample, not the book: 894,290 decision objects in a bundle is a log pretending to be
        # evidence, and the summary above is the artefact a committee reads.
        step = max(1, len(decisions) // 200)
        sample = []
        for (index, _), pd_value, decision in list(zip(test_items, predictions, decisions))[::step][:200]:
            sample.append({
                "loan": index, "pd": round(pd_value, 4), "amount": apps.amount[index],
                "grade": apps.grade_names[apps.grade[index]] if apps.grade_names else "",
                "term": int(apps.term[index]), "action": decision.action,
                "approved_amount": decision.amount, "rate_multiplier": decision.rate_multiplier,
                "reason": decision.reason, "band": decision.band, "override": decision.override,
            })
    else:
        print(f"no strategy matrix at {policy_path}: scores were produced, decisions were not")

    # Reject inference: measured where this data allows it, conditional everywhere else.
    anchor = exception_anchor(apps)
    tightening = tightening_experiment(predictions, actual)
    accepted_rate = sum(actual) / len(actual)
    exception_rate = anchor["exception"]["bad_rate"] or accepted_rate
    metrics["reject"] = {
        "exception_anchor": anchor,
        "tightening": tightening,
        "conditional": [
            conditional_rate(accepted_rate, exception_rate, refused_multiple=1.0, refused_share=share)
            for share in (0.2, 0.35, 0.5)
        ],
    }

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
                "as_of_features": ["prior_loans", "prior_bad", "prior_amount"],
                "policy": policy_meta},
        metrics=metrics,
        notes=(
            "Approved loans only: the rejected population is absent by construction, so this is a "
            "model of who defaulted among those already accepted, never of who should be accepted. "
            "Immature loans are excluded from fitting and from the test labels, and the vintage table "
            "carries the matured share because a cohort that has resolved 15% of its loans reports a "
            "bad rate computed on the loans that ended early. member_id is blank throughout this "
            "export, so borrower-level history does not exist: the as-of features are keyed on "
            "addr_state, which accumulates loans monotonically and therefore doubles as a clock. The "
            "mechanism is exercised correctly; the feature is confounded, and that is the honest "
            "result rather than a tuning problem. The strategy matrix is a document, and every "
            "threshold in it is provisional. Everything in the `conditional` block under `reject` is "
            "arithmetic on a stated assumption and must never be quoted as portfolio risk."
        ),
    )
    (run_dir / "calibration.json").write_text(json.dumps([b.__dict__ for b in band_table], indent=2))
    (run_dir / "vintage.json").write_text(json.dumps(vintage_table, indent=2))
    (run_dir / "cohorts.json").write_text(json.dumps(cohort_table, indent=2))
    (run_dir / "reject.json").write_text(json.dumps(metrics["reject"], indent=2))
    (run_dir / "decisions.json").write_text(json.dumps(sample, indent=2))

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

    if policy_summary is not None:
        summary = policy_summary
        print()
        print(f"  policy {summary['matrix']['name']} v{summary['matrix']['version']}")
        print(f"    approve {summary['counts']['approve']:>8,d}   review {summary['counts']['review']:>8,d}"
              f"   decline {summary['counts']['decline']:>8,d}")
        print(f"    approved volume {summary['approved_volume']:,.0f}"
              f"   expected default among approvals {summary['approved_expected_default']:.4f}")
        for reason, count in list(summary["reasons"].items())[:4]:
            print(f"    {count:>8,d}  {reason}")

    print()
    print("  vintage            loans   matured  share   bad rate")
    for row in vintage_table[:: max(1, len(vintage_table) // 10)]:
        rate = "     n/a" if row["bad_rate"] is None else f"{row['bad_rate']:8.4f}"
        print(f"  {row['cohort']:<16} {row['loans']:7,d} {row['matured']:9,d} {row['matured_share']:6.1%}  {rate}")

    print()
    print(f"  policy-exception fundings: {anchor['exception']['matured']:,} resolved,"
          f" bad rate {anchor['exception']['bad_rate']} against {anchor['standard']['bad_rate']}"
          f" for the standard book (x{anchor['ratio']})")
    print("  a tighter cut-off would hide, from the next refit:")
    for row in tightening:
        print(f"    pd > {row['cutoff']:.2f}: refuses {row['refused_share']:6.1%} of the book;"
              f" their realised bad rate {row['refused_actual_bad_rate']:.4f} against"
              f" {row['refused_predicted_bad_rate']:.4f} predicted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
