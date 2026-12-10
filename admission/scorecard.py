"""A scorecard: WOE bins plus logistic regression, in the standard library.

Why a scorecard and not a gradient booster. Two of the four variables in chapter 3 point here: the
label arrives after the loan matures, and the decision has to be explainable to whoever asks. A
monotone, binned, additive score answers both, and a booster answers neither without a second model
bolted on to explain the first.

The implementation is deliberately small. `fit_binning` cuts quantiles and measures the weight of
evidence per bin; `fit_logistic` runs Newton-Raphson on the binned design. Nothing here is new
statistics — the point is that the numbers are reproducible from a clone, with no wheel to install.
"""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass
from typing import Sequence

__all__ = ["Binning", "fit_binning", "design", "fit_logistic", "predict", "sigmoid", "Scorecard"]


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


@dataclass(frozen=True)
class Binning:
    name: str
    edges: tuple[float, ...]
    woe: tuple[float, ...]
    iv: float

    def bin_of(self, value: float) -> int:
        return bisect.bisect_right(self.edges, value)

    def transform(self, value: float) -> float:
        return self.woe[self.bin_of(value)]


def fit_binning(values: Sequence[float], labels: Sequence[int], *, name: str, bins: int = 8) -> Binning:
    """Quantile cuts, then the weight of evidence of each bin.

    Quantiles rather than equal-width bins: `annual_inc` has a tail long enough that equal-width
    bins put 99% of the population in the first bin and the resulting WOE is noise.
    """
    ordered = sorted(values)
    if not ordered:
        return Binning(name=name, edges=(), woe=(0.0,), iv=0.0)
    edges = tuple(
        ordered[min(len(ordered) - 1, round(i / bins * (len(ordered) - 1)))] for i in range(1, bins)
    )
    bad = [0] * bins
    good = [0] * bins
    for value, label in zip(values, labels):
        position = bisect.bisect_right(edges, value)
        if label == 1:
            bad[position] += 1
        else:
            good[position] += 1

    total_bad = sum(bad) or 1
    total_good = sum(good) or 1
    woe, iv = [], 0.0
    for index in range(bins):
        # Smoothing keeps a bin with no bads from sending its weight to infinity, which would make
        # the score unusable in production the first time a new segment appears.
        b = (bad[index] + 0.5) / total_bad
        g = (good[index] + 0.5) / total_good
        value = math.log(b / g)
        woe.append(value)
        iv += (b - g) * value
    return Binning(name=name, edges=edges, woe=tuple(woe), iv=iv)


def design(columns: dict[str, Sequence[float]]) -> list[list[float]]:
    """Column-major design matrix, intercept first. Rows are built on demand by `fit_logistic`."""
    return [list(column) for column in columns.values()]


def fit_logistic(
    columns: list[list[float]],
    labels: Sequence[int],
    *,
    iterations: int = 8,
    l2: float = 1e-6,
) -> list[float]:
    """Newton-Raphson on the binned design. Returns coefficients with the intercept first.

    A small L2 term is not a tuning choice: without it a bin with no positive labels drives its
    coefficient to infinity and the fit never terminates. The value is large enough to keep the
    Hessian invertible and small enough not to move a coefficient that the data supports.
    """
    n = len(labels)
    k = len(columns) + 1
    if any(len(column) != n for column in columns):
        raise ValueError("columns must be column-major: one list per feature, each of length len(labels)")
    beta = [0.0] * k
    rows = [[1.0] + [column[i] for column in columns] for i in range(n)]

    for _ in range(iterations):
        gradient = [0.0] * k
        hessian = [[0.0] * k for _ in range(k)]
        for row, label in zip(rows, labels):
            eta = 0.0
            for j in range(k):
                eta += beta[j] * row[j]
            p = sigmoid(eta)
            weight = max(p * (1.0 - p), 1e-9)
            residual = label - p
            for j in range(k):
                rj = row[j]
                gradient[j] += residual * rj
                wrj = weight * rj
                for m in range(j, k):
                    hessian[j][m] += wrj * row[m]
        for j in range(k):
            for m in range(j):
                hessian[j][m] = hessian[m][j]
            hessian[j][j] -= l2 * (0.0 if j == 0 else beta[j])
        step = _solve(hessian, gradient)
        if step is None:
            break
        beta = [beta[j] + step[j] for j in range(k)]
    return beta


def _solve(matrix: list[list[float]], vector: list[float]) -> list[float] | None:
    """Gaussian elimination with partial pivoting; `None` when the system is singular."""
    k = len(vector)
    augmented = [row[:] + [vector[i]] for i, row in enumerate(matrix)]
    for column in range(k):
        pivot = max(range(column, k), key=lambda r: abs(augmented[r][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            return None
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        lead = augmented[column][column]
        for j in range(column, k + 1):
            augmented[column][j] /= lead
        for row in range(k):
            if row == column:
                continue
            factor = augmented[row][column]
            if factor:
                for j in range(column, k + 1):
                    augmented[row][j] -= factor * augmented[column][j]
    return [augmented[i][k] for i in range(k)]


def predict(beta: Sequence[float], row: Sequence[float]) -> float:
    eta = beta[0]
    for j, value in enumerate(row, start=1):
        eta += beta[j] * value
    return sigmoid(eta)


@dataclass
class Scorecard:
    binnings: dict[str, Binning]
    beta: list[float]

    def score(self, features: dict[str, float]) -> float:
        row = [self.binnings[name].transform(features[name]) for name in self.binnings]
        return predict(self.beta, row)

    @property
    def iv_table(self) -> dict[str, float]:
        return {name: round(binning.iv, 4) for name, binning in self.binnings.items()}
