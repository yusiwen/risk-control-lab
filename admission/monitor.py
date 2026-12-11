"""Monitoring: bands, KS, PSI and vintage. The three numbers a batch model is judged on.

AUC is not here on purpose. A scorecard can rank well and be calibrated badly, and the second fact
misprices every loan and misstates the provision. What is measured instead:

* **Calibration** — predicted against realised, per score band. This is the number a pricing meeting
  actually needs, and the one AUC hides.
* **KS** — the largest gap between the bad and good score distributions. Reported as a diagnostic.
* **PSI** — how far the score distribution moved between two populations. Not a quality metric; a
  warning that the population changed and the score may no longer mean what it meant.
* **Vintage** — bad rate by origination cohort, at equal age where the data allows it, which it does
  not here; the caveat travels with the number.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

__all__ = ["bands", "brier", "ks", "psi", "vintage", "Band"]


@dataclass(frozen=True)
class Band:
    lo: float
    hi: float
    count: int
    predicted: float
    actual: float

    @property
    def error(self) -> float:
        return abs(self.actual - self.predicted)


def bands(predictions: Sequence[float], labels: Sequence[int], *, bins: int = 10) -> list[Band]:
    """Equal-count bands by predicted risk, low to high.

    Equal-count rather than equal-width because predicted probabilities cluster: ten equal-width
    bands over 0 to 1 put almost every loan in the first band and answer nothing.
    """
    pairs = sorted(zip(predictions, labels))
    if not pairs:
        return []
    out: list[Band] = []
    for index in range(bins):
        start = round(index * len(pairs) / bins)
        stop = round((index + 1) * len(pairs) / bins)
        chunk = pairs[start:stop]
        if not chunk:
            continue
        predicted = sum(p for p, _ in chunk) / len(chunk)
        actual = sum(y for _, y in chunk) / len(chunk)
        out.append(Band(lo=chunk[0][0], hi=chunk[-1][0], count=len(chunk),
                        predicted=round(predicted, 4), actual=round(actual, 4)))
    return out


def brier(predictions: Sequence[float], labels: Sequence[int]) -> float:
    if not predictions:
        return 0.0
    return round(sum((p - y) ** 2 for p, y in zip(predictions, labels)) / len(predictions), 6)


def ks(predictions: Sequence[float], labels: Sequence[int]) -> float:
    """Largest vertical gap between the two cumulative distributions.

    Ties are consumed as one block. Walking row by row through equal scores produces a gap that
    depends on the order the labels happen to arrive in, which is how a model that separates nothing
    reports a KS of one.
    """
    pairs = sorted(zip(predictions, labels))
    total_bad = sum(labels) or 1
    total_good = len(labels) - sum(labels) or 1
    bad_seen = good_seen = 0
    best = 0.0
    index = 0
    while index < len(pairs):
        score = pairs[index][0]
        while index < len(pairs) and pairs[index][0] == score:
            if pairs[index][1] == 1:
                bad_seen += 1
            else:
                good_seen += 1
            index += 1
        best = max(best, abs(bad_seen / total_bad - good_seen / total_good))
    return round(best, 4)


def psi(expected: Sequence[float], actual: Sequence[float], *, bins: int = 10) -> float:
    """Population stability, bucketed on the expected distribution's quantiles.

    The rule of thumb everyone quotes (below 0.1 stable, above 0.25 investigate) is a convention, not
    a finding; it is printed as a convention in the report rather than as a verdict.
    """
    if not expected or not actual:
        return 0.0
    edges = sorted(expected)
    cuts = [edges[min(len(edges) - 1, round(i / bins * (len(edges) - 1)))] for i in range(1, bins)]

    def share(values: Sequence[float]) -> list[float]:
        counts = [0] * bins
        for value in values:
            position = 0
            while position < len(cuts) and value > cuts[position]:
                position += 1
            counts[position] += 1
        total = len(values)
        return [c / total for c in counts]

    left, right = share(expected), share(actual)
    return round(sum((r - l) * ((r - l) / l if l else 0.0) for l, r in zip(left, right)), 6)


def vintage(issue_month: Sequence[int], labels: Sequence[int], *, months_per_quarter: int = 3,
            immature: int = -1) -> list[dict]:
    """Bad rate by origination quarter, with the matured share beside it.

    `labels` may contain the immature marker, and must, or this table lies. A cohort that is 30%
    matured has a bad rate computed on 30% of its loans: the ones that resolve first are the ones that
    end early, so the rate is computed on a biased subset and later cohorts look good mostly because
    their losses have not happened yet. Reporting the rate without the matured share beside it is how a
    vintage chart becomes an argument for loosening policy at exactly the wrong moment.
    """
    buckets: dict[int, list[int]] = {}
    for month, label in zip(issue_month, labels):
        quarter = (month // months_per_quarter) * months_per_quarter
        buckets.setdefault(quarter, []).append(label)

    out = []
    for quarter in sorted(buckets):
        members = buckets[quarter]
        matured = [label for label in members if label != immature]
        bad = sum(1 for label in matured if label == 1)
        year, month = 2007 + quarter // 12, quarter % 12 + 1
        out.append({
            "cohort": f"{year}Q{(month - 1) // 3 + 1}",
            "loans": len(members),
            "matured": len(matured),
            "matured_share": round(len(matured) / len(members), 4) if members else 0.0,
            "bad": bad,
            "bad_rate": round(bad / len(matured), 4) if matured else None,
        })
    return out


def cohort_metrics(predictions: Sequence[float], labels: Sequence[int], cohorts: Sequence[str],
                   *, bins: int = 10) -> list[dict]:
    """KS, calibration and PSI computed *within* each cohort.

    A single PSI for the whole test window is an average over populations that are not the same
    population: 2015 originations and 2018 originations are different books. Per-cohort numbers are
    what a monitoring dashboard actually shows, because the question is never "did the score drift"
    but "which vintage drifted".
    """
    grouped: dict[str, list[int]] = {}
    for index, cohort in enumerate(cohorts):
        grouped.setdefault(cohort, []).append(index)

    out = []
    for cohort in sorted(grouped):
        member = grouped[cohort]
        scores = [predictions[i] for i in member]
        actual = [labels[i] for i in member]
        table = bands(scores, actual, bins=bins)
        out.append({
            "cohort": cohort,
            "loans": len(member),
            "bad_rate": round(sum(actual) / len(actual), 4) if actual else 0.0,
            "predicted_bad_rate": round(sum(scores) / len(scores), 4) if scores else 0.0,
            "ks": ks(scores, actual),
            "brier": brier(scores, actual),
            "calibration_worst_band_error": round(max(b.error for b in table), 4) if table else 0.0,
            "psi_vs_test_population": psi(list(predictions), scores),
        })
    return out
