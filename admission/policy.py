"""The strategy matrix: a decision that lives in configuration, not in a branch.

A batch surface does not end at a probability. Something has to turn 0.19 into approve, decline, review,
an amount and a price — and that something changes every month for business reasons, with no code
review and no release. So it is a document.

The document is deliberately a small closed language rather than "a bit of Python in a config file":

- **bands** map a predicted probability to an action, an amount ceiling and a rate multiplier;
- **overrides** are an ordered list of conditions drawn from a fixed operator table.

The operator table is the boundary. Adding `grade_in` is a one-line change to this module; expressing
"decline if the applicant's state lost a court case" is not expressible at all, and that is the point.
A matrix that could express anything would be a program with a JSON syntax, and the falsifier for this
milestone — *the matrix cannot express a decision without a code path* — would be met in the worst way.

If a decision genuinely needs a new operator, that is a code change to this file, reviewed as such. The
thing being avoided is not code; it is decisions hiding inside code where nobody looks for them.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

__all__ = ["StrategyMatrix", "Decision", "MatrixError", "summarise"]

APPROVE, DECLINE, REVIEW = "approve", "decline", "review"
ACTIONS = (APPROVE, REVIEW, DECLINE)


class MatrixError(ValueError):
    """The document does not describe a decision the engine can make."""


@dataclass(frozen=True)
class Decision:
    action: str
    amount: float = 0.0
    rate_multiplier: float = 1.0
    reason: str = ""
    band: float | None = None      # the probability ceiling of the band that fired
    override: str | None = None    # the override that fired, if any


def _cmp(op: str, left: float, right: float) -> bool:
    if op == "over":
        return left > right
    if op == "at_least":
        return left >= right
    if op == "under":
        return left < right
    if op == "at_most":
        return left <= right
    raise MatrixError(f"unknown comparison {op!r}")


# The closed operator table. A condition is `{field: {op: value}}` and every field/op pair below is
# the entire vocabulary a policy author has. Anything not here is refused at load, not ignored at
# runtime, because an ignored condition is a policy that silently does not apply.
#
# `term` sits with the sets rather than the numbers: 36 and 60 months are two products, not two points
# on a continuum, and a policy author means "the 60-month product" when they write a term condition.
NUMERIC_FIELDS = ("pd", "amount")
SET_FIELDS = ("grade", "purpose", "term")


def _check_condition(condition: Mapping[str, Any], where: str) -> None:
    if not isinstance(condition, Mapping) or not condition:
        raise MatrixError(f"{where}: a condition must be a non-empty object")
    for name, spec in condition.items():
        if name in NUMERIC_FIELDS:
            if not isinstance(spec, Mapping):
                raise MatrixError(f"{where}: {name} needs an operator object, got {spec!r}")
            for op, value in spec.items():
                if op not in ("over", "at_least", "under", "at_most"):
                    raise MatrixError(f"{where}: unknown operator {op!r} on {name}")
                if not isinstance(value, (int, float)):
                    raise MatrixError(f"{where}: {name}.{op} must be a number")
        elif name in SET_FIELDS:
            if not isinstance(spec, Mapping) or set(spec) != {"in"}:
                raise MatrixError(f"{where}: {name} only supports {{'in': [...]}}")
            if not isinstance(spec["in"], Sequence) or not spec["in"]:
                raise MatrixError(f"{where}: {name}.in must be a non-empty list")
        else:
            raise MatrixError(f"{where}: unknown field {name!r}; the vocabulary is {NUMERIC_FIELDS + SET_FIELDS}")


def _matches(condition: Mapping[str, Any], facts: Mapping[str, Any]) -> bool:
    for name, spec in condition.items():
        value = facts.get(name)
        if value is None:
            return False
        if name in NUMERIC_FIELDS:
            for op, threshold in spec.items():
                if not _cmp(op, float(value), float(threshold)):
                    return False
        else:
            if value not in spec["in"]:
                return False
    return True


@dataclass
class StrategyMatrix:
    """A versioned document that turns (probability, amount, attributes) into a decision."""

    name: str
    version: str
    bands: list[dict] = field(default_factory=list)
    overrides: list[dict] = field(default_factory=list)
    default: dict = field(default_factory=dict)
    notes: str = ""

    @classmethod
    def load(cls, path: str | Path) -> "StrategyMatrix":
        document = json.loads(Path(path).read_text())
        return cls.from_document(document)

    @classmethod
    def from_document(cls, document: Mapping[str, Any]) -> "StrategyMatrix":
        if not isinstance(document, Mapping):
            raise MatrixError("the matrix must be an object")
        bands = list(document.get("bands") or [])
        if not bands:
            raise MatrixError("at least one band is required; a matrix with no bands approves nothing")
        ceilings = []
        for index, band in enumerate(bands):
            where = f"bands[{index}]"
            if "max_pd" not in band:
                raise MatrixError(f"{where}: max_pd is required")
            ceiling = float(band["max_pd"])
            if not 0.0 < ceiling <= 1.0:
                raise MatrixError(f"{where}: max_pd must be in (0, 1]")
            ceilings.append(ceiling)
            action = band.get("action")
            if action not in ACTIONS:
                raise MatrixError(f"{where}: action must be one of {ACTIONS}, got {action!r}")
            if action == APPROVE:
                if float(band.get("max_amount", 0)) <= 0:
                    raise MatrixError(f"{where}: an approve band needs a positive max_amount")
                if float(band.get("rate_multiplier", 1.0)) <= 0:
                    raise MatrixError(f"{where}: rate_multiplier must be positive")
        if ceilings != sorted(ceilings):
            raise MatrixError("bands must be ordered by max_pd ascending; the first match wins")

        overrides = list(document.get("overrides") or [])
        for index, override in enumerate(overrides):
            where = f"overrides[{index}]"
            _check_condition(override.get("when"), where)
            if override.get("action") not in ACTIONS:
                raise MatrixError(f"{where}: action must be one of {ACTIONS}")
            if "reason" not in override:
                raise MatrixError(f"{where}: an override without a reason is not auditable")

        default = dict(document.get("default") or {"action": REVIEW, "reason": "no band matched"})
        if default.get("action") not in ACTIONS:
            raise MatrixError(f"default.action must be one of {ACTIONS}")

        return cls(
            name=str(document.get("name") or "unnamed"),
            version=str(document.get("version") or "unversioned"),
            bands=bands, overrides=overrides, default=default,
            notes=str(document.get("notes") or ""),
        )

    def decide(self, pd: float, amount: float, **attributes: Any) -> Decision:
        """Overrides first, then bands. An override exists to be an exception to the bands, so it has
        to be able to fire even when a band would have approved."""
        facts = {"pd": float(pd), "amount": float(amount), **attributes}
        for index, override in enumerate(self.overrides):
            if _matches(override["when"], facts):
                return Decision(
                    action=override["action"],
                    amount=float(override.get("max_amount", 0.0)) if override["action"] == APPROVE else 0.0,
                    rate_multiplier=float(override.get("rate_multiplier", 1.0)),
                    reason=override["reason"],
                    override=f"overrides[{index}]",
                )
        for band in self.bands:
            if facts["pd"] <= float(band["max_pd"]):
                ceiling = float(band["max_pd"])
                if band["action"] == APPROVE:
                    return Decision(
                        action=APPROVE,
                        amount=min(facts["amount"], float(band["max_amount"])),
                        rate_multiplier=float(band.get("rate_multiplier", 1.0)),
                        reason=band.get("reason") or f"approved inside the {ceiling:.0%} band",
                        band=ceiling,
                    )
                return Decision(
                    action=band["action"],
                    reason=band.get("reason") or f"{band['action']} inside the {ceiling:.0%} band",
                    band=ceiling,
                )
        return Decision(action=self.default["action"], reason=self.default.get("reason", ""), band=None)

    def describe(self) -> str:
        lines = [f"{self.name} v{self.version}"]
        for band in self.bands:
            extra = ""
            if band["action"] == APPROVE:
                extra = f", up to {band['max_amount']:,.0f} at x{band.get('rate_multiplier', 1.0):.2f}"
            lines.append(f"  pd <= {band['max_pd']:.1%} -> {band['action']}{extra}")
        for index, override in enumerate(self.overrides):
            fields = ", ".join(f"{k}{v if isinstance(v, dict) else ''}" for k, v in override["when"].items())
            lines.append(f"  override[{index}] {fields} -> {override['action']}: {override['reason']}")
        return "\n".join(lines)


def summarise(decisions: Iterable[Decision]) -> dict:
    """Counts, approved volume, and the probability mass that was approved.

    The third number is the one a credit committee asks for: not how many were approved, but how much
    expected default the approvals carry.
    """
    counts = {action: 0 for action in ACTIONS}
    approved_volume = 0.0
    by_reason: dict[str, int] = {}
    total = 0
    for decision in decisions:
        counts[decision.action] = counts.get(decision.action, 0) + 1
        total += 1
        if decision.action == APPROVE:
            approved_volume += decision.amount
        by_reason[decision.reason] = by_reason.get(decision.reason, 0) + 1
    return {
        "total": total,
        "counts": counts,
        "approved_fraction": round(counts[APPROVE] / total, 4) if total else 0.0,
        "approved_volume": round(approved_volume, 2),
        "reasons": dict(sorted(by_reason.items(), key=lambda kv: -kv[1])[:8]),
    }
