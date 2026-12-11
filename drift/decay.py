"""How fast a policy version stops working, measured instead of asserted.

The unit of measurement is a **version**: the scorecard as fitted at one point in time, scored against
cohorts that arrive later. A version's discrimination on the cohort it was fitted for is not the
interesting number — the interesting number is how far into the future that discrimination survives.

Two rules keep this from becoming curve-fitting theatre:

1. **Only matured cohorts count.** A cohort whose loans have not resolved has a bad rate that is
   censored, not good. Including one produces a decay curve with a jump at the end that looks like a
   policy success and is an accounting artefact.
2. **A half-life that has not happened is reported as censored, not extrapolated.** With a short window
   you can fit an exponential to anything; saying "half-life 11 quarters" from three points that never
   halved is a fabrication with a confidence interval attached.
"""
from __future__ import annotations

import math
from typing import Sequence

__all__ = ["fit_decay", "quarter_label", "aggregate"]


def quarter_label(month_index: int) -> str:
    """Months since 2007-01 into `2015Q3`."""
    year = 2007 + month_index // 12
    return f"{year}Q{month_index % 12 // 3 + 1}"


def _log_linear(points: Sequence[dict]) -> tuple[float, float, float]:
    """Least squares on log(ks) against distance. Returns (slope, intercept, r2)."""
    xs = [float(point["distance"]) for point in points]
    ys = [math.log(point["ks"]) for point in points]
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    covariance = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    variance = sum((x - mean_x) ** 2 for x in xs)
    if variance == 0:
        return 0.0, mean_y, 0.0
    slope = covariance / variance
    intercept = mean_y - slope * mean_x
    predicted = [intercept + slope * x for x in xs]
    ss_total = sum((y - mean_y) ** 2 for y in ys)
    ss_residual = sum((y - p) ** 2 for y, p in zip(ys, predicted))
    r2 = 0.0 if ss_total == 0 else 1.0 - ss_residual / ss_total
    return slope, intercept, r2


def fit_decay(points: Sequence[dict], *, minimum_points: int = 3, minimum_loans: int = 200) -> dict:
    """Half-life of discrimination, or the honest statement that it is not resolved.

    `points` are ordered observations of one version, each `{"distance": quarters, "ks": float,
    "loans": int}`. Distance 0 is the version's own fit window and is not used: the model is defined
    there, and including it would flatter the fit without measuring anything.

    Status values, and what a reader should take from each:

    * `estimated` — the series crossed half of its first observed value and a log-linear fit has a
      positive slope. The half-life and its R² are reported together; a high half-life with a low R² is
      a series that wobbles, and the report says so instead of picking the flattering endpoint.
    * `censored` — the series never halved inside the observed window. `lower_bound` is how far it got,
      and the half-life is reported as *greater than* that, never as an extrapolation.
    * `no-decay` — the later cohorts score better than the earlier ones. That happens, it is usually a
      base-rate effect rather than a resilient model, and fitting it would produce a negative half-life.
    * `insufficient` — fewer than `minimum_points` usable observations. Says nothing about the model.
    """
    usable = [point for point in points
              if point["distance"] > 0 and point["ks"] > 0 and point["loans"] >= minimum_loans]
    usable.sort(key=lambda point: point["distance"])
    if len(usable) < minimum_points:
        return {"status": "insufficient", "observed": len(usable), "half_life_quarters": None,
                "required": minimum_points}

    baseline = usable[0]["ks"]
    target = baseline / 2.0
    crossed = [point for point in usable if point["ks"] <= target]
    trough = min(usable, key=lambda point: point["ks"])

    result = {
        "baseline_ks": round(baseline, 4),
        "target_ks": round(target, 4),
        "observed": len(usable),
        "trough_ks": round(trough["ks"], 4),
        "trough_at_quarters": trough["distance"],
        "first_below_target_at_quarters": crossed[0]["distance"] if crossed else None,
    }

    slope, _, r2 = _log_linear(usable)
    if slope >= 0:
        # The trend is flat or upward: there is nothing whose half-life could be quoted, and calling
        # this "censored" would say "longer than N quarters" about a series that is getting better.
        result.update({
            "status": "no-decay",
            "half_life_quarters": None,
            "r2": round(r2, 3),
            "note": ("later cohorts discriminate at least as well as earlier ones; a half-life here "
                     "would be a negative number reported as a duration"),
        })
        return result

    if not crossed:
        result.update({
            "status": "censored",
            "half_life_quarters": None,
            "lower_bound_quarters": usable[-1]["distance"],
            "r2": round(r2, 3),
            "note": ("the series never reached half of its first observed value; the half-life is "
                     f"greater than {usable[-1]['distance']} quarters and is not extrapolated"),
        })
        return result

    half_life = math.log(2) / -slope
    observed_half = crossed[0]["distance"]
    # A series can cross half of its baseline and still not be exponential: a flat stretch followed by a
    # cliff halves the observed value while the log-linear slope stays shallow. Quoting only the fitted
    # parameter then reports a half-life four times longer than the crossing the reader can see, with an
    # R2 that quietly says the model is wrong. Both numbers go in the result, and a disagreement is
    # named rather than resolved in favour of the flattering one.
    ratio = half_life / observed_half if observed_half else None
    exponential = r2 >= 0.7 and (ratio is None or ratio <= 2.0)
    result.update({
        "quarters_to_half": observed_half,
        "r2": round(r2, 3),
        "shape_mismatch": not exponential,
    })
    if exponential:
        result.update({
            "status": "exponential",
            "half_life_quarters": round(half_life, 2),
        })
        return result

    # The series halved, but not the way an exponential does. The measured crossing is the number that
    # can be defended; the fitted parameter is the one that flatters (40 quarters for a series that
    # halved in 23) or deflates it, and it exists only because a curve was imposed on the data.
    result.update({
        "status": "observed-crossing",
        "half_life_quarters": round(half_life, 2),
        "note": (
            f"the series crossed half of its baseline at +{observed_half} quarters, but an exponential "
            f"through the same points implies {half_life:.1f} quarters (R2 {r2:.2f}). The crossing is "
            "measured; the parameter is an artefact of the assumed shape and is not quoted as the "
            "half-life"),
    })
    return result


def aggregate(versions: Sequence[dict]) -> dict:
    """What the set of versions says together, including how many are unresolved."""
    scored = [v for v in versions if "decay" in v]
    exponential = [v["decay"]["half_life_quarters"] for v in scored
                   if v["decay"]["status"] == "exponential"]
    crossings = [v["decay"]["quarters_to_half"] for v in scored
                 if v["decay"].get("quarters_to_half")]
    mismatched = [v["version"] for v in scored if v["decay"].get("shape_mismatch")]
    censored = [v["decay"]["lower_bound_quarters"] for v in scored
                if v["decay"]["status"] == "censored"]
    out = {
        "versions": len(versions),
        "measured": len(scored),
        "exponential": len(exponential),
        "observed_crossing": len(crossings) - len(exponential),
        "censored": len(censored),
        "unresolved": len(scored) - len(crossings) - len(censored),
        "median_quarters_to_half": None,
        "range_quarters_to_half": None,
        "median_half_life_quarters": None,
        "censored_lower_bounds": sorted(censored),
        "shape_mismatch": mismatched,
    }
    if crossings:
        ordered = sorted(crossings)
        middle = len(ordered) // 2
        median = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
        out["median_quarters_to_half"] = round(median, 2)
        out["range_quarters_to_half"] = [ordered[0], ordered[-1]]
    if exponential:
        ordered = sorted(exponential)
        middle = len(ordered) // 2
        out["median_half_life_quarters"] = round(
            ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2, 2)
    return out
