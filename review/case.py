"""A case: the evidence for one account, addressed so a sentence can cite it.

The difference between a queue row and a case is that a case can be argued with. Every fact in it
gets a stable reference — `agg:out_count`, `tx:4127`, `attempt:16` — and a summary written from the
case must cite those references. That is the whole mechanism behind "the reviewer can check it":
a sentence without a reference is not displayed, and a number that does not match its reference
fails the case.

`ref` values are stable across runs for the same dataset and parameters, because they are derived
from row positions and field names rather than from iteration order.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .aggregate import AccountIndex, Dataset
from .patterns import Attempt
from .queue import Ranked

__all__ = ["Evidence", "Case", "build", "UNKNOWN"]

UNKNOWN = "unknown"


@dataclass(frozen=True)
class Evidence:
    ref: str
    kind: str  # "aggregate" | "transaction" | "signal" | "attempt"
    label: str
    value: Any

    def describe(self) -> str:
        return f"{self.label}: {self.value}"


@dataclass
class Case:
    account: int
    name: str
    score: float
    novel: bool
    evidence: list[Evidence] = field(default_factory=list)
    # Strings that look like numbers but are identifiers. The verifier masks these before it looks
    # for quantities, or an account id like `8041DB9C0` would be read as three numbers.
    identifiers: set[str] = field(default_factory=set)

    def by_ref(self, ref: str) -> Evidence | None:
        for entry in self.evidence:
            if entry.ref == ref:
                return entry
        return None

    def value(self, ref: str) -> Any:
        found = self.by_ref(ref)
        return found.value if found else UNKNOWN


def build(
    ranked: Ranked,
    dataset: Dataset,
    index: AccountIndex,
    *,
    transfers: int = 5,
    attempts: list[Attempt] | None = None,
) -> Case:
    """Assemble the evidence for one account: aggregates, its largest transfers, its attempts."""
    account = ranked.account
    name = dataset.names[account]
    case = Case(account=account, name=name, score=ranked.score, novel=ranked.novel)
    case.identifiers.add(name)

    aggregates = {
        "agg:out_count": ("outgoing transfers", index.out_count[account]),
        "agg:in_count": ("incoming transfers", index.in_count[account]),
        "agg:out_distinct": ("distinct payees", index.out_distinct[account]),
        "agg:in_distinct": ("distinct payers", index.in_distinct[account]),
        "agg:out_amount": ("total sent", round(index.out_amount[account], 2)),
        "agg:in_amount": ("total received", round(index.in_amount[account], 2)),
        "agg:ratio": ("pass-through ratio", round(index.ratio(account), 3)),
        "agg:velocity": ("transfers per active day", round(index.velocity(account), 1)),
        "agg:currencies": ("currencies touched", index.currencies[account]),
        "agg:reciprocity": ("counterparties that pay back", index.reciprocity[account]),
        "agg:hub_fan": ("payees that are collection hubs", index.hub_fan[account]),
        # Present precisely so a summary can abstain with a pointer instead of inventing a value.
        "agg:counterparty_sector": ("counterparty sector", UNKNOWN),
    }
    for ref, (label, value) in aggregates.items():
        case.evidence.append(Evidence(ref=ref, kind="aggregate", label=label, value=value))

    for signal in ranked.rule_signals:
        case.evidence.append(Evidence(f"signal:{signal}", "signal", f"rule signal {signal}", True))
    for signal in ranked.graph_signals:
        case.evidence.append(Evidence(f"signal:{signal}", "signal", f"graph signal {signal}", True))

    # The largest transfers in each direction, cited by row position so the reference is stable.
    outgoing = [i for i in range(dataset.rows) if dataset.src[i] == account]
    incoming = [i for i in range(dataset.rows) if dataset.dst[i] == account]
    outgoing.sort(key=lambda i: (-dataset.amount[i], i))
    incoming.sort(key=lambda i: (-dataset.amount[i], i))
    for direction, rows in (("out", outgoing[:transfers]), ("in", incoming[:transfers])):
        for row in rows:
            other = dataset.names[dataset.dst[row] if direction == "out" else dataset.src[row]]
            case.identifiers.add(other)
            case.evidence.append(
                Evidence(
                    ref=f"tx:{row}",
                    kind="transaction",
                    label=f"{direction}going transfer to {other}" if direction == "out" else f"incoming transfer from {other}",
                    value=round(dataset.amount[row], 2),
                )
            )

    if attempts:
        involved = [i for i, attempt in enumerate(attempts) if name in attempt.accounts]
        for position in involved:
            attempt = attempts[position]
            case.evidence.append(
                Evidence(
                    ref=f"attempt:{position}",
                    kind="attempt",
                    label=f"{attempt.kind.lower()} attempt of {len(attempt.accounts)} accounts",
                    value=attempt.transactions,
                )
            )

    return case
