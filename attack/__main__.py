#!/usr/bin/env python3
"""The attack surface, priced: what it costs to get under the threshold, and what stops an attacker.

    python3 -m attack                      # Base.csv, months 0-5 fit / 6-7 evaluate
    python3 -m attack --limit 300000       # a faster run
    python3 -m attack --fpr 0.01 0.005 0.002

The milestone's question is not "is the model robust" — nothing here can answer that, and the repository
refuses the claim. It is narrower and answerable: **for the frauds this detector flags, what is the
cheapest bounded modification that gets them under the threshold, and in what unit is that price paid?**

Three things come out of it:

* a registry of methods, each with a bounded modification and a price (falsifier: a method whose cost
  cannot be expressed in the unit is not a method, it belongs on the rejection list);
* EC@50% at three false-positive budgets — the cost at which half the flagged frauds can slip through;
* a no-regression table comparing two detectors that differ only in what they are allowed to see.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from rcf.manifest import require

from .data import load
from .detector import ATTACKABLE, HARDENED, Detector, auc, threshold_at_fpr
from .registry import METHODS, REJECTED, UNIT, registry_table, validate
from .search import DEFAULT_BUDGETS, curve_over_budgets

ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = ROOT / "attack_runs"
TRAIN_MONTHS = (0, 1, 2, 3, 4, 5)
TEST_MONTHS = (6, 7)


def evaluate(detector: Detector, rows, indices, *, fpr: float) -> dict:
    scores = [detector.score(rows.as_dict(row, detector.features)) for row in indices]
    labels = [rows.fraud[row] for row in indices]
    threshold = threshold_at_fpr(scores, labels, fpr)
    flagged = [index for index, score in zip(indices, scores) if score >= threshold]
    flagged_fraud = [index for index in flagged if rows.fraud[index] == 1]
    return {
        "scores": scores, "labels": labels, "threshold": threshold,
        "flagged": flagged, "flagged_fraud": flagged_fraud,
        "recall": round(len(flagged_fraud) / max(sum(labels), 1), 4),
        "precision": round(len(flagged_fraud) / max(len(flagged), 1), 4),
        "auc": auc(scores, labels),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", default="d4")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--fpr", type=float, nargs="+", default=[0.01, 0.005, 0.002])
    parser.add_argument("--margin", type=float, default=0.5,
                        help="the strict regime requires score < threshold * margin")
    parser.add_argument("--out", default=str(OUT_ROOT))
    args = parser.parse_args(argv)

    problems = validate()
    if problems:
        print("the attack registry does not validate:")
        for problem in problems:
            print(f"  - {problem}")
        return 2
    print(registry_table())
    print()

    entry = require(args.dataset)
    source = None
    for record in entry["files"]:
        if record["path"].endswith("Base.csv"):
            source = ROOT / record["path"]
            break
        if any(member["name"] == "Base.csv" for member in record.get("members", ())):
            # The archive is recorded in the manifest; the extracted member sits beside it.
            source = ROOT / Path(record["path"]).parent / "Base.csv"
            break
    if source is None or not source.exists():
        raise SystemExit("Base.csv is in the manifest but not on disk; unzip it under data/d4/")

    started = time.time()
    rows = load(source, limit=args.limit)
    train = rows.indices(months=TRAIN_MONTHS)
    test = rows.indices(months=TEST_MONTHS)
    months = sorted({int(month) for month in rows.month})
    print(f"loaded {rows.rows:,} rows in {time.time() - started:.1f}s; months present: "
          f"{months[0]}..{months[-1]}")
    if not train or not test:
        raise SystemExit(
            f"the split is empty: fit months {TRAIN_MONTHS} kept {len(train):,} rows and evaluation "
            f"months {TEST_MONTHS} kept {len(test):,}, from months {months}. The file is sorted by "
            "month, so a --limit smaller than the file truncates the evaluation window.")
    test_frauds = sum(rows.fraud[i] for i in test)
    if test_frauds < 50:
        raise SystemExit(f"only {test_frauds} frauds in the evaluation window; no metric is defined")
    print(f"fit on {len(train):,} (months 0-5), evaluate on {len(test):,} (months 6-7); "
          f"{test_frauds:,} frauds in the evaluation window")
    print()

    started = time.time()
    detectors = [
        Detector.fit(rows, train, ATTACKABLE, name="attackable-only"),
        Detector.fit(rows, train, HARDENED, name="with-immovable"),
    ]
    print(f"fitted {len(detectors)} detectors in {time.time() - started:.1f}s")

    results = {}
    for fpr in args.fpr:
        print()
        print(f"== false-positive budget {fpr:.1%} ==")
        print(f"  {'detector':20} {'auc':>6} {'thresh':>8} {'flagged':>9} {'frauds':>7} "
              f"{'recall':>7} {'precision':>10}")
        per_detector = {}
        for detector in detectors:
            outcome = evaluate(detector, rows, test, fpr=fpr)
            print(f"  {detector.name:20} {outcome['auc']:>6.3f} {outcome['threshold']:>8.4f} "
                  f"{len(outcome['flagged']):>9,} {len(outcome['flagged_fraud']):>7,} "
                  f"{outcome['recall']:>7.1%} {outcome['precision']:>10.2%}")
            surface = {
                regime: curve_over_budgets(detector, rows, outcome["flagged_fraud"], cut,
                                           budgets=DEFAULT_BUDGETS)
                for regime, cut in (("boundary", outcome["threshold"]),
                                    ("margin", outcome["threshold"] * args.margin))
            }
            per_detector[detector.name] = {"metrics": {k: v for k, v in outcome.items()
                                                       if k in ("auc", "threshold", "recall", "precision")}
                                           | {"flagged": len(outcome["flagged"]),
                                              "flagged_fraud": len(outcome["flagged_fraud"])},
                                           "surface": surface}
        results[f"{fpr:.3f}"] = per_detector

        print()
        print("  fraction of the flagged frauds that get under the threshold, by attacker budget")
        header = f"  {'detector':20} {'regime':12}" + "".join(f"{b:>6.2f}" for b in DEFAULT_BUDGETS)
        print(header + f"{'EC@50%':>9}")
        for name, block in per_detector.items():
            for regime, surface in block["surface"].items():
                cells = "".join(f"{point['evaded_fraction']:>6.0%}" for point in surface["points"])
                ec50 = surface["ec_at_50"]
                print(f"  {name:20} {regime:12}{cells} "
                      + ("     none" if ec50 is None else f"{ec50:>8.2f}"))
        print()
        for name, block in per_detector.items():
            last = block["surface"]["margin"]["points"][-1]
            if last["method_counts"]:
                top = ", ".join(f"{method} x{count}" for method, count in list(last["method_counts"].items())[:3])
                print(f"  {name:20} at budget {last['budget']:.2f}: {top}")

    print()
    print(f"prices are in {UNIT}; the registry is an assumption and the report says so")
    print(f"{len(METHODS)} methods, {len(REJECTED)} fields on the rejection list")

    run_name = f"{args.dataset}-{entry['files'][0]['sha256'][:10]}"
    if args.limit:
        run_name += f"-limit{args.limit}"
    run_dir = Path(args.out) / run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "metrics.json").write_text(json.dumps({
        "dataset": {"id": args.dataset, "path": str(source.relative_to(ROOT))},
        "rows": rows.rows, "fit_rows": len(train), "test_rows": len(test),
        "unit": UNIT,
        "margin_fraction": args.margin,
        "attacker_budgets": list(DEFAULT_BUDGETS),
        "budgets": results,
        "registry": [{"name": m.name, "field": m.field, "step": m.step,
                      "class": m.cost_class, "price": m.price} for m in METHODS],
        "rejected": REJECTED,
        "notes": (
            "EC@p is the price at which p of the flagged fraud population can get under the threshold "
            "by a bounded modification drawn from the registry. It is a measurement of this detector's "
            "dependence on movable fields, under an assumed price book; it is NOT a robustness claim and "
            "must not be quoted as one. A null EC@50% means fewer than half of the flagged frauds can "
            "evade at any price in the registry, which is a different statement from 'the model is safe'."
        ),
    }, indent=2))
    (run_dir / "registry.json").write_text(json.dumps(
        {"methods": [{"name": m.name, "field": m.field, "step": m.step, "class": m.cost_class,
                      "price": m.price, "rationale": m.rationale} for m in METHODS],
         "rejected": REJECTED}, indent=2))
    print()
    print(f"bundle: {run_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
