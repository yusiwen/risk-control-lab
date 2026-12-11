"""Two detectors on the same data, differing only in what they are allowed to look at.

The comparison is the milestone's point. Variant A sees only fields that appear in the attack registry —
everything it depends on, an attacker can move. Variant B adds three that cannot be moved at application
time: a bureau score, a verified age, a verified income.

Both are the same model class, fitted the same way, on the same rows. So any difference in evadability
is a property of *provenance*, not of accuracy — which is what makes the result worth reporting.

The logistic is imported from `online/`, not copied. That is the third use of the same twenty lines of
gradient descent, and by this repository's own rule a third use is when something belongs in the base.
Moving it is recorded in `10` as scheduled work rather than mixed into this milestone's numbers.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from online.model import Logistic

__all__ = ["Detector", "ATTACKABLE", "HARDENED", "auc", "threshold_at_fpr"]

# Every field any registry method touches. If a detector sees only these, evasion is a matter of price.
ATTACKABLE = (
    "name_email_similarity", "date_of_birth_distinct_emails_4w", "device_distinct_emails_8w",
    "email_is_free", "phone_mobile_valid", "bank_months_count", "current_address_months_count",
    "zip_count_4w", "velocity_6h", "velocity_24h", "bank_branch_count_8w",
    "session_length_in_minutes", "keep_alive_session",
)

# Added for variant B: verified or bureau-computed, so an application-time modification cannot move them.
HARDENED = ATTACKABLE + ("credit_risk_score", "customer_age", "income")


@dataclass(frozen=True)
class Detector:
    model: Logistic
    features: tuple[str, ...]
    name: str

    def score(self, values: Mapping[str, float]) -> float:
        return self.model.score(values)

    @classmethod
    def fit(cls, rows, indices: Sequence[int], features: Sequence[str], *, name: str,
            cap: int = 60000, iterations: int = 50) -> "Detector":
        stride = max(1, len(indices) // cap)
        sample = indices[::stride]
        design = [rows.as_dict(row, tuple(features)) for row in sample]
        labels = [rows.fraud[row] for row in sample]
        model = Logistic.fit(design, labels, features, iterations=iterations)
        return cls(model=model, features=tuple(features), name=name)


def auc(scores: Sequence[float], labels: Sequence[int]) -> float:
    """Rank-based AUC. Ties get the average rank, which matters here: scores repeat at the tails."""
    pairs = sorted(zip(scores, labels), key=lambda item: item[0])
    ranks = [0.0] * len(pairs)
    index = 0
    while index < len(pairs):
        stop = index
        while stop + 1 < len(pairs) and pairs[stop + 1][0] == pairs[index][0]:
            stop += 1
        average = (index + stop) / 2.0 + 1.0
        for position in range(index, stop + 1):
            ranks[position] = average
        index = stop + 1
    positives = sum(labels)
    negatives = len(labels) - positives
    if not positives or not negatives:
        raise ValueError(
            f"auc is undefined on {positives} positives and {negatives} negatives; "
            "an empty evaluation window is a split bug, not a score of zero")
    rank_sum = sum(rank for rank, (_, label) in zip(ranks, pairs) if label == 1)
    return round((rank_sum - positives * (positives + 1) / 2.0) / (positives * negatives), 4)


def threshold_at_fpr(scores: Sequence[float], labels: Sequence[int], fpr: float) -> float:
    """The threshold that flags at most `fpr` of the legitimate population.

    A false-positive budget rather than a probability cut-off, because the queue length is what the
    operator actually controls and because the three budgets in the report are three queue lengths.
    """
    negatives = sorted((s for s, label in zip(scores, labels) if label == 0), reverse=True)
    if not negatives:
        return 1.0
    allowed = max(1, int(len(negatives) * fpr))
    return float(negatives[allowed - 1])
