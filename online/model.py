"""Two logistic models, fitted on the first part of the stream and used on the rest.

Light and heavy are the same model with different feature counts, which is the point: the funnel's
second layer exists to be *skipped* for most traffic, so what matters about it is its cost, not its
architecture. The light model sees six components and the short window; the heavy one sees all
twenty-eight components and both windows.

Fitted by full-batch gradient descent on standardised features rather than Newton-Raphson. That is a
deliberate downgrade: Newton on a 32-column design over 30,000 rows is minutes of pure Python per
iteration, and this model exists to price a funnel, not to win a leaderboard. The consequence — a
coefficient that is close rather than converged — is stated in the report rather than hidden behind an
iteration count.

Nothing here is imported from `admission/`. Two surfaces needing a logistic is not yet three, and a
shared `fit_logistic` in the base would be an abstraction chosen by the second caller.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Sequence

__all__ = ["Logistic", "LIGHT_FEATURES", "HEAVY_FEATURES"]

LIGHT_FEATURES = ("v1", "v2", "v3", "v4", "v5", "v6", "count_5m", "amount_5m")
HEAVY_FEATURES = tuple(f"v{i}" for i in range(1, 29)) + ("count_1m", "amount_1m", "count_5m", "amount_5m")


def _sigmoid(value: float) -> float:
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    scale = math.exp(value)
    return scale / (1.0 + scale)


@dataclass(frozen=True)
class Logistic:
    names: tuple[str, ...]
    mean: tuple[float, ...]
    scale: tuple[float, ...]
    beta: tuple[float, ...]

    @classmethod
    def fit(cls, rows: Sequence[Mapping[str, float]], labels: Sequence[int],
            names: Sequence[str], *, l2: float = 1.0, iterations: int = 90,
            learning_rate: float = 0.6) -> "Logistic":
        n, k = len(rows), len(names)
        if n == 0:
            raise ValueError("no rows to fit on")
        mean = tuple(sum(row[name] for row in rows) / n for name in names)
        scale = []
        for name, centre in zip(names, mean):
            variance = sum((row[name] - centre) ** 2 for row in rows) / n
            scale.append(math.sqrt(variance) or 1.0)

        design = [[(row[name] - centre) / spread for name, centre, spread in zip(names, mean, scale)]
                  for row in rows]
        beta = [0.0] * (k + 1)
        for _ in range(iterations):
            gradient = [0.0] * (k + 1)
            for features, label in zip(design, labels):
                prediction = _sigmoid(beta[0] + sum(b * x for b, x in zip(beta[1:], features)))
                error = prediction - label
                gradient[0] += error
                for index in range(k):
                    gradient[index + 1] += error * features[index]
            step = learning_rate / n
            beta[0] -= step * gradient[0]
            for index in range(k):
                beta[index + 1] -= step * (gradient[index + 1] + l2 * beta[index + 1])
        return cls(names=tuple(names), mean=mean, scale=tuple(scale), beta=tuple(beta))

    def score(self, features: Mapping[str, float]) -> float:
        total = self.beta[0]
        for name, centre, spread, weight in zip(self.names, self.mean, self.scale, self.beta[1:]):
            total += weight * ((features[name] - centre) / spread)
        return _sigmoid(total)
