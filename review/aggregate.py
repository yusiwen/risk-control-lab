"""Stream a transaction ledger into an account-level view, once.

This is the first thing the review surface needs and the first thing that goes wrong: the
source file has **two columns named `Account`** (payer and payee), so anything that reads by
name silently keeps one of them and throws the other away. `csv.DictReader` on D1 produces a
single `Account` key holding the *payee*, which is how a graph ends up with every edge
reversed and still looks plausible. Every read here is positional for that reason.

The pass is a single streaming read. It keeps five parallel arrays rather than a list of
objects: on D1 that is 5.08 million rows in about 90 MB, which is the difference between a
lab a reader can run and one that needs a cluster.

Memory layout is deliberate. `array` types cost roughly a tenth of a list of Python tuples,
and the only structure that genuinely needs hashing is the edge set, which is packed into
single integers so Python's set overhead applies once per edge rather than per field.
"""
from __future__ import annotations

import csv
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator

__all__ = ["Dataset", "AccountIndex", "load", "COLUMNS"]

# Positional, because the header repeats "Account". Order verified against D1 on 2026-12-10.
COLUMNS = (
    "timestamp",
    "from_bank",
    "from_account",
    "to_bank",
    "to_account",
    "amount_received",
    "receiving_currency",
    "amount_paid",
    "payment_currency",
    "payment_format",
    "is_laundering",
)
IDX_TS, IDX_SRC, IDX_DST, IDX_PAID, IDX_CUR, IDX_FMT, IDX_LABEL = 0, 2, 4, 7, 8, 9, 10


@dataclass
class Dataset:
    """A ledger in column form.

    `src`, `dst` are interned account ids; `day` is days since the first timestamp; `label`
    is the transaction-level laundering flag. `names` and `index` are the interning tables.
    """

    src: array
    dst: array
    amount: array
    day: array
    label: array
    names: list[str]
    index: dict[str, int]
    currency: array
    payment_format: array
    currency_names: list[str]
    format_names: list[str]
    rows: int = 0

    def __len__(self) -> int:
        return self.rows

    def account(self, row: int) -> tuple[str, str]:
        return self.names[self.src[row]], self.names[self.dst[row]]


def _intern(table: dict[str, int], names: list[str], value: str) -> int:
    got = table.get(value)
    if got is None:
        got = table[value] = len(names)
        names.append(value)
    return got


def load(path: str | Path, limit: int | None = None) -> Dataset:
    """Read the ledger once. `limit` exists so a reader can smoke-test without the full file."""
    src, dst, amount, day, label = array("i"), array("i"), array("d"), array("b"), array("b")
    currency, payment_format = array("b"), array("b")
    names: list[str] = []
    index: dict[str, int] = {}
    cur_names: list[str] = []
    cur_index: dict[str, int] = {}
    fmt_names: list[str] = []
    fmt_index: dict[str, int] = {}
    first_day: str | None = None

    with open(path, newline="", encoding="utf-8", errors="replace") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        if len(header) != len(COLUMNS):
            raise ValueError(f"expected {len(COLUMNS)} columns, header has {len(header)}: {header}")
        if header[IDX_SRC] != header[IDX_DST]:
            raise ValueError("this loader is written for a header that repeats the account column")

        for n, row in enumerate(reader):
            if limit is not None and n >= limit:
                break
            stamp = row[IDX_TS]
            if first_day is None:
                first_day = stamp[:10]
            src.append(_intern(index, names, row[IDX_SRC]))
            dst.append(_intern(index, names, row[IDX_DST]))
            amount.append(float(row[IDX_PAID]))
            day.append(int(stamp[8:10]) - int(first_day[8:10]))
            label.append(1 if row[IDX_LABEL] == "1" else 0)
            currency.append(_intern(cur_index, cur_names, row[IDX_CUR]))
            payment_format.append(_intern(fmt_index, fmt_names, row[IDX_FMT]))

    return Dataset(
        src=src, dst=dst, amount=amount, day=day, label=label,
        names=names, index=index, currency=currency, payment_format=payment_format,
        currency_names=cur_names, format_names=fmt_names, rows=len(src),
    )


@dataclass
class AccountIndex:
    """Per-account structure, derived from one pass over the edge set.

    Deliberately counts *distinct* neighbours rather than transactions: a fan-out of ten
    payments to the same account is one relationship, and treating it as ten inflates every
    ring signal.
    """

    n_accounts: int
    out_count: list[int] = field(default_factory=list)
    in_count: list[int] = field(default_factory=list)
    out_amount: list[float] = field(default_factory=list)
    in_amount: list[float] = field(default_factory=list)
    out_distinct: list[int] = field(default_factory=list)
    in_distinct: list[int] = field(default_factory=list)
    active_days: list[int] = field(default_factory=list)
    reciprocity: list[int] = field(default_factory=list)
    hub_fan: list[int] = field(default_factory=list)
    currencies: list[int] = field(default_factory=list)
    is_laundering: list[int] = field(default_factory=list)
    laundering_rows: int = 0

    def velocity(self, account: int) -> float:
        span = bin(self.active_days[account]).count("1") or 1
        return (self.out_count[account] + self.in_count[account]) / span

    def ratio(self, account: int) -> float:
        """How close the money out is to the money in. Near 1.0 is a pass-through account."""
        out, inn = self.out_amount[account], self.in_amount[account]
        if out <= 0 or inn <= 0:
            return 0.0
        return min(out, inn) / max(out, inn)


def build_index(dataset: Dataset, *, hub_threshold: int = 20) -> AccountIndex:
    """One pass over the edges: degrees, amounts, distinct neighbours, reciprocity, hub fan."""
    n = len(dataset.names)
    idx = AccountIndex(n_accounts=n)
    idx.out_count = [0] * n
    idx.in_count = [0] * n
    idx.out_amount = [0.0] * n
    idx.in_amount = [0.0] * n
    idx.active_days = [0] * n
    idx.reciprocity = [0] * n
    idx.hub_fan = [0] * n
    idx.is_laundering = [0] * n

    out_neighbours: list[set[int]] = [set() for _ in range(n)]
    in_neighbours: list[set[int]] = [set() for _ in range(n)]
    currency_sets: list[set[int]] = [set() for _ in range(n)]
    edges: set[int] = set()

    src, dst, amount, day, label = dataset.src, dataset.dst, dataset.amount, dataset.day, dataset.label
    currency = dataset.currency

    for i in range(dataset.rows):
        u, v = src[i], dst[i]
        out_neighbours[u].add(v)
        in_neighbours[v].add(u)
        currency_sets[u].add(currency[i])
        currency_sets[v].add(currency[i])
        idx.out_count[u] += 1
        idx.in_count[v] += 1
        idx.out_amount[u] += amount[i]
        idx.in_amount[v] += amount[i]
        idx.active_days[u] |= 1 << (day[i] & 31)
        idx.active_days[v] |= 1 << (day[i] & 31)
        edges.add((u << 32) | v)
        if label[i]:
            idx.is_laundering[u] = 1
            idx.is_laundering[v] = 1
            idx.laundering_rows += 1

    idx.out_distinct = [len(s) for s in out_neighbours]
    idx.in_distinct = [len(s) for s in in_neighbours]
    idx.currencies = [len(s) for s in currency_sets]

    for packed in edges:
        u, v = packed >> 32, packed & 0xFFFFFFFF
        if ((v << 32) | u) in edges:
            idx.reciprocity[u] += 1
    for packed in edges:
        u, v = packed >> 32, packed & 0xFFFFFFFF
        if idx.in_count[v] >= hub_threshold:
            idx.hub_fan[u] += 1

    return idx
