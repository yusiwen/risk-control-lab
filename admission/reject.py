"""Reject inference, measured as far as this data allows and no further.

The classic problem: a scorecard is fitted on loans that were funded, so it never sees the applicants
the policy refused, and any refit inherits that blind spot. The standard fixes (parceling,
augmentation, fuzzy augmentation) all require an assumption about the missing outcomes. This export
contains **no** refused applicants at all, so nothing here can validate an assumption about them.

Two things it does contain, and both are worth measuring:

1. **Policy-exception fundings.** 2,749 loans carry `Does not meet the credit policy. Status:...` —
   they were funded even though the lender's own policy said no. That is a real sample of a
   policy-refused-looking population *with outcomes*, and its bad rate is a measured anchor rather
   than an assumption.

2. **A counterfactual for a tighter policy.** Every funded loan has an outcome, so imposing a stricter
   cut-off on the funded population tells you exactly what a refit would be missing — the bad rate of
   the loans it would now refuse, and the bias that follows from dropping them.

What neither gives you is the population that was never funded. That number stays conditional, and
`conditional_rate()` is written so it has to name its assumption in the signature rather than hide it in
a default.
"""
from __future__ import annotations

from typing import Any, Iterable, Sequence

from .ledger import BAD, GOOD, Applications

__all__ = ["exception_anchor", "tightening_experiment", "conditional_rate"]


def exception_anchor(apps: Applications) -> dict:
    """Bad rate of the funded-but-policy-refused loans against the rest, among matured rows.

    This is the one place in the export where the lender's own refusal shows up with an outcome
    attached, so it is a measurement and not an estimate.
    """
    groups = {"exception": [0, 0], "standard": [0, 0]}   # [matured, bad]
    for row in range(apps.rows):
        status = apps.status[row]
        if status not in (BAD, GOOD):
            continue
        key = "exception" if apps.exception[row] else "standard"
        groups[key][0] += 1
        groups[key][1] += 1 if status == BAD else 0

    result: dict[str, Any] = {}
    for key, (matured, bad) in groups.items():
        result[key] = {
            "matured": matured,
            "bad": bad,
            "bad_rate": round(bad / matured, 4) if matured else None,
        }
    exception_rate = result["exception"]["bad_rate"]
    standard_rate = result["standard"]["bad_rate"]
    result["ratio"] = (
        round(exception_rate / standard_rate, 3) if exception_rate and standard_rate else None
    )
    result["note"] = (
        "Policy-exception fundings are a sample of the population the policy would have refused, and "
        "they resolved worse than the standard book by the ratio above. They are not a random sample "
        "of refused applicants: someone overrode the policy for a reason, which is usually a reason "
        "the loan was better than its score."
    )
    return result


def tightening_experiment(scores: Sequence[float], labels: Sequence[int],
                          cutoffs: Iterable[float] = (0.10, 0.15, 0.20, 0.25, 0.30)) -> list[dict]:
    """What a tighter cut-off would hide from the next refit.

    Every row here was funded and has an outcome, so the loans a stricter policy would now refuse can
    be scored *with* their results. The gap between their predicted and actual bad rate is the bias a
    refit on the retained population would carry — measured, not assumed.
    """
    rows = list(zip(scores, labels))
    if not rows:
        return []
    total = len(rows)
    population_rate = sum(labels) / total
    output = []
    for cutoff in sorted(cutoffs):
        refused = [(score, label) for score, label in rows if score > cutoff]
        retained = [(score, label) for score, label in rows if score <= cutoff]
        if not refused or not retained:
            continue
        refused_actual = sum(label for _, label in refused) / len(refused)
        refused_predicted = sum(score for score, _ in refused) / len(refused)
        retained_actual = sum(label for _, label in retained) / len(retained)
        output.append({
            "cutoff": round(float(cutoff), 4),
            "refused": len(refused),
            "refused_share": round(len(refused) / total, 4),
            "refused_actual_bad_rate": round(refused_actual, 4),
            "refused_predicted_bad_rate": round(refused_predicted, 4),
            "refused_understatement": round(refused_actual - refused_predicted, 4),
            "retained_actual_bad_rate": round(retained_actual, 4),
            "population_bad_rate": round(population_rate, 4),
            "refit_optimism": round(population_rate - retained_actual, 4),
        })
    return output


def conditional_rate(accepted_bad_rate: float, exception_bad_rate: float, *,
                     refused_multiple: float, refused_share: float) -> dict:
    """The whole-population bad rate, under a stated and named assumption.

    `refused_multiple` says the never-funded applicants default at this multiple of the
    policy-exception rate. It has no default on purpose: the caller has to write the assumption down,
    and every number returned is labelled conditional because nothing in this data can check it.
    """
    if not 0.0 <= refused_share < 1.0:
        raise ValueError("refused_share must be in [0, 1)")
    if refused_multiple <= 0:
        raise ValueError("refused_multiple must be positive")
    refused_rate = min(exception_bad_rate * refused_multiple, 1.0)
    blended = accepted_bad_rate * (1.0 - refused_share) + refused_rate * refused_share
    return {
        "conditional": True,
        "assumption": f"never-funded applicants default at {refused_multiple:g}x the policy-exception rate",
        "refused_bad_rate": round(refused_rate, 4),
        "refused_share": refused_share,
        "accepted_bad_rate": round(accepted_bad_rate, 4),
        "whole_population_bad_rate": round(blended, 4),
        "uplift_vs_accepted_only": round(blended - accepted_bad_rate, 4),
        "note": (
            "This is arithmetic on an assumption, not a measurement. It is reported only to show the "
            "size of the correction a reject-inference method would need to justify; it must never be "
            "quoted as an estimate of portfolio risk."
        ),
    }
