"""Constrained evasion under a budget: an attacker who spends, not one who teleports.

The attacker here is greedy and myopic. Given a budget in attacker-credits, it repeatedly applies the
registered modification that reduces its score the most among those it can still afford, and stops when
it is under the threshold, out of money, or out of moves that help. It has no model of the detector, no
query budget and no adaptation.

Two properties of that design matter for reading the numbers:

* **Any evasion found is real.** The search only applies registered modifications within the field's
  observed domain, so a success is a success. The cost attached is the price of *that* path, not the
  minimum over all paths — the greedy search is a lower bound on what an attacker would pay, and
  therefore an upper bound on the detector's deterrence.
* **Failure is a statement about the budget, not about safety.** "No evasion within 0.5 credits" means
  exactly that. The curve over budgets is the finding; a single point on it is a slogan.

Depth is capped because an attacker who needs twelve coordinated changes is not attacking this control
any more — it is running a different business, and pricing that is outside the registry.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from .registry import DOMAINS, METHODS, Method

__all__ = ["Evasion", "apply", "evade_within", "curve_over_budgets"]

EPSILON = 1e-9
DEFAULT_BUDGETS = (0.15, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0)


@dataclass(frozen=True)
class Evasion:
    price: float
    steps: tuple[str, ...]
    score: float

    @property
    def method(self) -> str:
        return " + ".join(self.steps)


def _clip(value: float, field: str) -> float:
    low, high = DOMAINS[field]
    return max(low, min(high, value))


def apply(row: Mapping[str, float], changes: Sequence[tuple[Method, float]]) -> dict[str, float]:
    """A copy of the row with the modifications applied, clipped to the observed domain."""
    mutated = dict(row)
    for method, delta in changes:
        mutated[method.field] = _clip(mutated[method.field] + delta, method.field)
    return mutated


def _moves(row: Mapping[str, float], spent: float, budget: float,
           used: set[str]) -> list[tuple[float, Method, float, dict]]:
    """Every registered move that changes the row, fits the budget, and has not been used already.

    A method is one action with a price, not a unit of volume. Allowing it to be bought twice lets a
    greedy search walk a categorical field one step at a time and report three cheap actions where a
    real attacker performs one — which understates the attacker's reach per credit and overstates the
    number of distinct decisions it has to make. The step sizes are set to span what one action can
    plausibly achieve, so one use is the whole of that action.
    """
    out = []
    for method in METHODS:
        if method.name in used:
            continue
        if spent + method.price > budget + EPSILON:
            continue
        for sign in (1.0, -1.0):
            delta = sign * method.step
            mutated = apply(row, ((method, delta),))
            if abs(mutated[method.field] - row[method.field]) < EPSILON:
                continue        # already at the domain boundary in that direction
            out.append((method.price, method, delta, mutated))
    return out


def evade_within(detector, row: Mapping[str, float], threshold: float, budget: float, *,
                 max_steps: int = 8) -> Evasion | None:
    """Greedy multi-step evasion that must stay inside `budget` of attacker-credits."""
    current = dict(row)
    spent = 0.0
    steps: list[str] = []
    score = detector.score(current)
    if score < threshold:
        raise ValueError(
            f"this row is already under the threshold ({score:.6f} < {threshold:.6f}); evading a "
            "decision that was not taken is a caller bug, and reporting it as a cheap evasion would "
            "inflate every number on the curve")
    for _ in range(max_steps):
        if score < threshold:
            return Evasion(price=round(spent, 2), steps=tuple(steps), score=round(score, 6))
        best: tuple[float, float, Method, dict] | None = None
        for price, method, delta, mutated in _moves(current, spent, budget, set(steps)):
            candidate = detector.score(mutated)
            if candidate < score - EPSILON and (best is None or candidate < best[0]):
                best = (candidate, price, method, mutated)
        if best is None:
            return None
        score, price, method, current = best
        spent += price
        steps.append(method.name)
    if score < threshold:
        return Evasion(price=round(spent, 2), steps=tuple(steps), score=round(score, 6))
    return None


def curve_over_budgets(detector, rows, indices: Sequence[int], threshold: float,
                       budgets: Sequence[float] = DEFAULT_BUDGETS) -> dict:
    """Fraction of the population that can get under the threshold at each attacker budget."""
    attempts = {budget: [] for budget in budgets}
    for row in indices:
        values = rows.as_dict(row, detector.features)
        for budget in budgets:
            attempts[budget].append(evade_within(detector, values, threshold, budget))
    points = []
    for budget in sorted(budgets):
        found = [a for a in attempts[budget] if a is not None]
        points.append({
            "budget": budget,
            "evaded": len(found),
            "population": len(indices),
            "evaded_fraction": round(len(found) / len(indices), 4) if indices else 0.0,
            "median_price_of_success": (
                round(sorted(a.price for a in found)[len(found) // 2], 2) if found else None
            ),
            "method_counts": _counts([a.method for a in found]),
        })
    return {
        "points": points,
        "ec_at_50": _reaching(points, 0.50),
        "ec_at_90": _reaching(points, 0.90),
        "note": (
            "A budget point reports what fraction of the flagged population can get under the threshold "
            "while spending at most that many attacker-credits. Failure at every budget is a statement "
            "about this registry and this search depth, never a robustness claim."
        ),
    }


def _reaching(points: Sequence[dict], target: float) -> float | None:
    for point in points:
        if point["evaded_fraction"] >= target:
            return point["budget"]
    return None


def _counts(methods: Sequence[str], limit: int = 5) -> dict[str, int]:
    counts: dict[str, int] = {}
    for name in methods:
        counts[name] = counts.get(name, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: -item[1])[:limit])
