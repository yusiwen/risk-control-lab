"""Drift replay: how long each policy version stays useful, on the batch surface.

    python3 -m drift                      # four versions, the default cuts
    python3 -m drift --cuts 60,84,96      # choose the fit cuts, in months since 2007-01
    python3 -m drift --limit 400000       # a smaller ledger, for a quick look

One *version* is a scorecard fitted on everything matured before its cut, then scored on every matured
cohort that arrives after it. The output is the decay of discrimination per version, and one half-life
per version — or the statement that the window was too short to resolve it.

This is the only milestone whose result can legitimately be "the data cannot answer this". The
falsifier is written into `09` for exactly that reason: two evaluation periods cannot separate decay
from noise, so the series is reported and the half-life is left unresolved rather than fitted to two
points.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from rcf.evaluation import write_bundle
from rcf.manifest import require

from drift.decay import aggregate, fit_decay, quarter_label
from admission.frame import FEATURES, rows as frame_rows
from admission.ledger import build_as_of_features, chronological_order, load
from admission.monitor import bands, brier, ks
from admission.scorecard import Scorecard, fit_binning, fit_logistic

ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = ROOT / "drift_runs"

DEFAULT_CUTS = (60, 72, 84, 96)     # 2012Q1, 2013Q1, 2014Q1, 2015Q1
MIN_COHORT = 200                    # a cohort thinner than this is not a measurement


def _fit(rows: dict[int, dict[str, float]], labels: dict[int, int], indices, *,
         cap: int, iterations: int) -> Scorecard:
    items = sorted(indices)[:cap]
    labels = [labels[i] for i in items]
    binnings = {name: fit_binning([rows[i][name] for i in items], labels, name=name)
                for name in FEATURES}
    columns = [[binning.transform(rows[i][name]) for i in items] for name, binning in binnings.items()]
    beta = fit_logistic(columns, labels, iterations=iterations)
    return Scorecard(binnings=binnings, beta=beta)


def evaluate_version(rows, labels, apps, cut: int, *, cap: int, iterations: int) -> dict:
    """Fit one version at `cut` and score every matured cohort after it."""
    train = [i for i in rows if apps.issue_month[i] < cut]
    if len(train) < 2000:
        return {"cut": cut, "skipped": "fewer than 2,000 matured applications before the cut"}

    # A feature that is constant inside the window makes the design singular, and a silent singular fit
    # comes back as a scorecard that predicts the same probability for every row — KS exactly 0.00,
    # Brier exactly 0.25, a perfectly plausible-looking "the model never worked" series. It is not a
    # measurement, so the version is refused with the fields that caused it.
    sample = sorted(train)[:cap]
    flat = [name for name in FEATURES if len({rows[i][name] for i in sample}) < 2]
    if flat:
        return {"cut": cut, "version": f"d2-scorecard@{quarter_label(cut)}",
                "skipped": f"no variance before the cut in {', '.join(flat)}; the design is singular "
                           "and a fitted scorecard would be a constant",
                "train_matured": len(train)}

    card = _fit(rows, labels, train, cap=cap, iterations=iterations)
    if not any(abs(value) > 1e-12 for value in card.beta[1:]):
        return {"cut": cut, "version": f"d2-scorecard@{quarter_label(cut)}",
                "skipped": "the fit returned an all-zero coefficient vector; refusing to score with it",
                "train_matured": len(train)}

    cohorts: dict[int, list[int]] = {}
    for index in rows:
        month = apps.issue_month[index]
        if month >= cut:
            cohorts.setdefault(month // 3, []).append(index)

    # Every loan in the quarter, matured or not: the ratio is what tells a reader whether a cohort's
    # measurement rests on the whole cohort or on the fraction of it that has already resolved.
    issued: dict[int, int] = {}
    for index in range(apps.rows):
        month = apps.issue_month[index]
        if month >= cut:
            quarter = month // 3
            issued[quarter] = issued.get(quarter, 0) + 1

    cut_quarter = cut // 3
    points, series = [], []
    for quarter in sorted(cohorts):
        indices = cohorts[quarter]
        if len(indices) < MIN_COHORT:
            continue
        predictions = [card.score(rows[i]) for i in indices]
        cohort_labels = [labels[i] for i in indices]
        measured = {
            "quarter": quarter_label(quarter * 3),
            "distance": quarter - cut_quarter,
            "loans": len(indices),
            "matured_share": round(len(indices) / issued.get(quarter, len(indices)), 4),
            "bad_rate": round(sum(cohort_labels) / len(cohort_labels), 4),
            "ks": ks(predictions, cohort_labels),
            "brier": round(brier(predictions, cohort_labels), 6),
            "worst_band_error": round(max(band.error for band in bands(predictions, cohort_labels)), 4),
        }
        series.append(measured)
        points.append({"distance": measured["distance"], "ks": measured["ks"], "loans": len(indices)})

    return {
        "cut_month": cut,
        "version": f"d2-scorecard@{quarter_label(cut)}",
        "train_matured": len(train),
        "scored_cohorts": len(series),
        "series": series,
        "decay": fit_decay(points),
        # The same measurement with the final cohort removed. Two versions of one number is not
        # indecision here: if the decay only exists when the least-matured cohort is included, the decay
        # is that cohort's selection artefact and must be reported as such.
        "decay_without_tail": fit_decay(points[:-1]) if len(points) > 1 else fit_decay([]),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", default="d2")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--cuts", default=",".join(str(cut) for cut in DEFAULT_CUTS),
                        help="fit cuts in months since 2007-01")
    parser.add_argument("--train-cap", type=int, default=80000)
    parser.add_argument("--iterations", type=int, default=60)
    parser.add_argument("--out", default=str(OUT_ROOT))
    args = parser.parse_args(argv)

    try:
        entry = require(args.dataset)
    except Exception as exc:  # noqa: BLE001 - a missing manifest entry is a refusal, not a fallback
        raise SystemExit(f"dataset {args.dataset!r} is not in the manifest: {exc}") from exc

    record = next((f for f in entry["files"] if f["path"].endswith(".csv")), None)
    if record is None:
        raise SystemExit(f"the manifest entry for {args.dataset} has no csv")
    source = ROOT / record["path"]
    if not source.exists():
        raise SystemExit(f"{source} is in the manifest but not on disk; fetch it first")

    started = time.time()
    apps = load(source, limit=args.limit)
    print(f"loaded {len(apps):,} applications in {time.time() - started:.1f}s")

    started = time.time()
    as_of = build_as_of_features(apps, chronological_order(apps))
    print(f"as-of features in {time.time() - started:.1f}s")

    rows = frame_rows(apps, as_of, range(apps.rows))
    labels = {index: apps.status[index] for index in rows}
    print(f"{len(rows):,} matured applications carry a label")

    cuts = sorted({int(value) for value in args.cuts.split(",") if value.strip()})
    versions = []
    for cut in cuts:
        started = time.time()
        version = evaluate_version(rows, labels, apps, cut, cap=args.train_cap,
                                   iterations=args.iterations)
        version["fit_seconds"] = round(time.time() - started, 1)
        versions.append(version)
        if "skipped" in version:
            print(f"  {quarter_label(cut):>8}  skipped: {version['skipped']}")
            continue
        decay_result = version["decay"]
        status = decay_result["status"]
        if status == "insufficient":
            print(f"  {version['version']:>22}  unresolved: {decay_result['observed']} usable "
                  f"cohorts out of {version['scored_cohorts']} scored")
            continue
        if status == "exponential":
            verdict = (f"halved at +{decay_result['quarters_to_half']}q; exponential half-life "
                       f"{decay_result['half_life_quarters']:.2f} quarters (R2 {decay_result['r2']:.2f})")
        elif status == "observed-crossing":
            verdict = (f"halved at +{decay_result['quarters_to_half']}q; an exponential would say "
                       f"{decay_result['half_life_quarters']:.1f}q (R2 {decay_result['r2']:.2f}, "
                       "[not exponential])")
        elif status == "censored":
            verdict = f"censored: >{decay_result['lower_bound_quarters']} quarters"
        else:
            verdict = (f"no decay: trough {decay_result['trough_ks']:.3f} at "
                       f"+{decay_result['trough_at_quarters']}q")
        print(f"  {version['version']:>22}  ks {decay_result['baseline_ks']:.3f} -> "
              f"{decay_result['trough_ks']:.3f} over {version['scored_cohorts']} cohorts; {verdict}")

    print()
    print("  the same series with the final cohort removed:")
    for version in versions:
        if "decay_without_tail" not in version:
            continue
        trimmed = version["decay_without_tail"]
        if trimmed["status"] == "censored":
            verdict = (f"censored: the series never halved inside {trimmed['lower_bound_quarters']} "
                       "quarters")
        elif trimmed["status"] == "exponential":
            verdict = f"halved at +{trimmed['quarters_to_half']}q"
        elif trimmed["status"] == "observed-crossing":
            verdict = f"halved at +{trimmed['quarters_to_half']}q"
        elif trimmed["status"] == "no-decay":
            verdict = "no decay"
        else:
            verdict = f"unresolved: {trimmed['observed']} usable cohorts"
        print(f"  {version['version']:>22}  {verdict}")

    summary = aggregate(versions)
    summary["without_tail"] = aggregate(
        [{"version": v["version"], "decay": v["decay_without_tail"]}
         for v in versions if "decay_without_tail" in v])
    print()
    print(f"  versions {summary['versions']}: measured {summary['measured']}, "
          f"censored {summary['censored']}, unresolved {summary['unresolved']}")
    if summary["median_quarters_to_half"] is not None:
        low, high = summary["range_quarters_to_half"]
        print(f"  median time to half the baseline: {summary['median_quarters_to_half']:.1f} quarters "
              f"(range {low}-{high}), measured as the crossing"
              + (f"; {summary['exponential']} of {summary['measured']} also fit an exponential"
                 if summary["exponential"] else ""))
    if summary["censored_lower_bounds"]:
        print(f"  censored below {summary['censored_lower_bounds']} quarters — reported as bounds, "
              "not extrapolated")
    if summary["shape_mismatch"]:
        print(f"  shape mismatch in {len(summary['shape_mismatch'])} of {summary['measured']} measured "
              "versions: the exponential parameter disagrees with the crossing the series shows")
    if summary["measured"] == 0:
        print("  => no version's half-life is resolved on this window; the requirement is a series, "
              "and a series is what this run produces")

    notes = (
        "# Drift replay\n\n"
        "Every version is a scorecard fitted on matured applications before its cut and scored on every\n"
        "matured cohort after it. Only matured loans are scored: an unresolved loan has no label, and\n"
        "including one puts a censored cohort at the end of the series where it reads as a policy\n"
        "success.\n\n"
        "A half-life is reported only when the series actually crossed half of its first observed value\n"
        "inside the window. Otherwise the result is a bound, because fitting an exponential to a series\n"
        "that never halved produces a confident number and no information.\n"
    )
    run_name = f"{args.dataset}-{record['sha256'][:10]}"
    bundle = write_bundle(
        Path(args.out) / run_name,
        dataset={"id": args.dataset, "path": record["path"], "sha256": record["sha256"],
                 "rows": apps.rows},
        config={"run": run_name, "cuts": cuts, "train_cap": args.train_cap,
                "iterations": args.iterations, "features": list(FEATURES), "min_cohort": MIN_COHORT},
        metrics={"versions": versions, "summary": summary},
        notes=notes,
    )
    print(f"\nbundle: {bundle}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
