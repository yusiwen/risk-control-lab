"""D4 as columns. The semantic dataset, which is the only one here that can host a cost function.

`Base.csv` is 1,000,000 rows of 31 fields over eight months. The BAF paper fits on months 0–5 and
evaluates on 6–7, and that split is used here unchanged so the numbers are comparable with the paper's
setting rather than with a split invented for this repository's convenience.

Two fields deserve a note up front. `device_fraud_count` is constant zero throughout the file — measured,
not assumed — so it cannot be a feature and cannot be evaded; it appears in `registry.REJECTED` with
that reason. And `month` is a calendar fact that the file is sorted by, which is why the split is by
month and not by row.
"""
from __future__ import annotations

import csv
from array import array
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["Rows", "load", "FIELDS"]

# Registry fields plus the three that make the detector's second variant hard to evade.
HARDENED = ("credit_risk_score", "customer_age", "income_bracket")

BASE_FIELDS = (
    "name_email_similarity", "prev_address_months_count", "current_address_months_count",
    "customer_age", "days_since_request", "intended_balcon_amount", "zip_count_4w",
    "velocity_6h", "velocity_24h", "velocity_4w", "bank_branch_count_8w",
    "date_of_birth_distinct_emails_4w", "credit_risk_score", "phone_home_valid",
    "phone_mobile_valid", "bank_months_count", "has_other_cards", "proposed_credit_limit",
    "foreign_request", "session_length_in_minutes", "keep_alive_session",
    "device_distinct_emails_8w", "device_fraud_count", "email_is_free", "income", "month",
)

FIELDS = BASE_FIELDS


@dataclass
class Rows:
    columns: dict[str, array]
    fraud: array
    month: array
    rows: int = 0

    def __len__(self) -> int:
        return self.rows

    def value(self, name: str, row: int) -> float:
        return self.columns[name][row]

    def as_dict(self, row: int, names: tuple[str, ...] | None = None) -> dict[str, float]:
        names = names or tuple(self.columns)
        return {name: self.columns[name][row] for name in names}

    def indices(self, *, months: tuple[int, ...]) -> list[int]:
        keep = set(months)
        return [row for row in range(self.rows) if int(self.month[row]) in keep]


def load(path: str | Path, limit: int | None = None) -> Rows:
    columns = {name: array("d") for name in BASE_FIELDS}
    fraud = array("i")
    month = array("i")
    with open(path, newline="", encoding="utf-8", errors="replace") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        index = {name: header.index(name) for name in BASE_FIELDS}
        if "fraud_bool" not in header:
            raise ValueError("the file has no fraud_bool column")
        target = header.index("fraud_bool")
        rows = 0
        for record in reader:
            if not record:
                continue
            for name, position in index.items():
                columns[name].append(float(record[position]))
            fraud.append(int(float(record[target])))
            month.append(int(float(record[index["month"]])))
            rows += 1
            if limit is not None and rows >= limit:
                break
    return Rows(columns=columns, fraud=fraud, month=month, rows=rows)
