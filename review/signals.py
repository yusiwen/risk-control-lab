"""Named signals, each one a sentence a reviewer could read.

A discovery layer is not a model. It is a set of statements of the form "this account did X,
therefore look at it" — and the value of the queue is that every entry carries the sentence.
Two families:

* **rule** signals are the methods everyone already knows. They are cheap, they are what the
  first version of any such system contains, and an opponent who has done this before already
  avoids them.
* **graph** signals describe position in the relationship network rather than behaviour. They
  are what a rule cannot see: an account can be unremarkable on its own and obvious once you
  notice it is the only route between two clusters.

The split matters for ranking, not for scoring: a case surfaced *only* by a graph signal is
novel by construction, and novelty is what a review queue is short of.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .aggregate import AccountIndex

__all__ = ["Signal", "SIGNALS", "DEFAULT_PARAMS", "fired", "percentile_threshold"]

Predicate = Callable[[AccountIndex, int, dict], bool]
Reason = Callable[[AccountIndex, int, dict], str]


@dataclass(frozen=True)
class Signal:
    name: str
    family: str  # "rule" or "graph"
    test: Predicate
    reason: Reason


def _pass_through(i: AccountIndex, a: int, p: dict) -> bool:
    return (
        i.in_count[a] >= p["pass_through_min_side"]
        and i.out_count[a] >= p["pass_through_min_side"]
        and i.in_distinct[a] >= p["pass_through_min_distinct"]
        and i.out_distinct[a] >= p["pass_through_min_distinct"]
        and i.ratio(a) >= p["pass_through_ratio"]
    )


def _fan_out(i: AccountIndex, a: int, p: dict) -> bool:
    return i.out_distinct[a] >= p["fan_out_min"] and i.out_count[a] >= p["fan_out_min"]


def _fan_in(i: AccountIndex, a: int, p: dict) -> bool:
    return i.in_distinct[a] >= p["fan_in_min"] and i.in_count[a] >= p["fan_in_min"]


def _currency_switch(i: AccountIndex, a: int, p: dict) -> bool:
    return (
        i.currencies[a] >= p["currency_min"]
        and i.out_count[a] >= p["pass_through_min_side"]
        and i.in_count[a] >= p["pass_through_min_side"]
    )


def _velocity_spike(i: AccountIndex, a: int, p: dict) -> bool:
    return i.velocity(a) >= p["velocity_min"]


def _large_flow(i: AccountIndex, a: int, p: dict) -> bool:
    return i.out_amount[a] >= p["large_flow_min"] and i.out_count[a] >= p["large_flow_min_txns"]


def _reciprocal(i: AccountIndex, a: int, p: dict) -> bool:
    return i.reciprocity[a] >= p["reciprocal_min"]


def _fan_to_hubs(i: AccountIndex, a: int, p: dict) -> bool:
    return i.hub_fan[a] >= p["hub_fan_min"]


SIGNALS: tuple[Signal, ...] = (
    Signal("pass_through", "rule", _pass_through,
           lambda i, a, p: f"money in {i.in_amount[a]:,.0f} vs out {i.out_amount[a]:,.0f} "
                           f"across {i.in_distinct[a]}/{i.out_distinct[a]} counterparties"),
    Signal("fan_out", "rule", _fan_out,
           lambda i, a, p: f"pays {i.out_distinct[a]} distinct counterparties in {i.out_count[a]} transfers"),
    Signal("fan_in", "rule", _fan_in,
           lambda i, a, p: f"collects from {i.in_distinct[a]} distinct counterparties in {i.in_count[a]} transfers"),
    Signal("currency_switch", "rule", _currency_switch,
           lambda i, a, p: f"touches {i.currencies[a]} currencies in both directions"),
    Signal("velocity_spike", "rule", _velocity_spike,
           lambda i, a, p: f"{i.velocity(a):.1f} transfers per active day"),
    Signal("large_flow", "rule", _large_flow,
           lambda i, a, p: f"sends {i.out_amount[a]:,.0f} in {i.out_count[a]} transfers"),
    Signal("reciprocal", "graph", _reciprocal,
           lambda i, a, p: f"{i.reciprocity[a]} counterparties send money back"),
    Signal("fan_to_hubs", "graph", _fan_to_hubs,
           lambda i, a, p: f"pays {i.hub_fan[a]} counterparties that are themselves collection hubs"),
)

# Every number here is a policy choice, recorded in the run bundle so a result can be argued
# with. None of them was tuned on the evaluation labels; they were set from the shape of the
# data (18 days, 5.08 million transfers) before anything was scored.
DEFAULT_PARAMS: dict = {
    "pass_through_min_side": 5,
    "pass_through_min_distinct": 5,
    "pass_through_ratio": 0.80,
    "fan_out_min": 10,
    "fan_in_min": 10,
    "currency_min": 3,
    "velocity_min": 20.0,
    "large_flow_min": 0.0,  # replaced at run time by a percentile of out_amount
    "large_flow_min_txns": 10,
    "reciprocal_min": 2,
    "hub_fan_min": 5,
}


def percentile_threshold(values: list[float], percentile: float) -> float:
    """Nearest-rank, same convention as `rcf.evaluation.percentiles`."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = round(percentile / 100 * (len(ordered) - 1))
    return ordered[max(0, min(len(ordered) - 1, index))]


def fired(index: AccountIndex, account: int, params: dict) -> list[Signal]:
    """Every signal that fires for this account, in registry order."""
    return [signal for signal in SIGNALS if signal.test(index, account, params)]
