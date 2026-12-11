"""The feature frame both the batch surface and its drift measurement must agree on.

A drift measurement that used a different feature set would be measuring a different model, so the
feature list and the row builder live here rather than in either entry point.
"""
from __future__ import annotations

import math

from .ledger import IMMATURE, Applications

__all__ = ["FEATURES", "SPLIT_MONTH", "rows"]

FEATURES = (
    "fico", "dti", "log_income", "amount", "rate", "term", "grade",
    "delinq", "inquiries", "utilisation", "prior_loans", "prior_bad",
)

SPLIT_MONTH = 96  # 2015-01, expressed as months since 2007-01


def rows(apps: Applications, as_of, indices) -> dict[int, dict[str, float]]:
    """Matured applications only: an immature loan has no label to learn from or score against."""
    out = {}
    for index in indices:
        if apps.status[index] == IMMATURE:
            continue
        out[index] = {
            "fico": float(apps.fico[index]),
            "dti": apps.dti[index],
            "log_income": math.log1p(max(apps.income[index], 0.0)),
            "amount": apps.amount[index],
            "rate": apps.rate[index],
            "term": float(apps.term[index]),
            "grade": float(apps.grade[index]),
            "delinq": float(apps.delinq[index]),
            "inquiries": float(apps.inquiries[index]),
            "utilisation": apps.utilisation[index],
            "prior_loans": float(as_of.prior_loans[index]),
            "prior_bad": float(as_of.prior_bad[index]),
        }
    return out
