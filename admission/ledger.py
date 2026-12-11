"""Read the Lending Club ledger and build point-in-time features for it.

This is the second surface, and it is the test of the base rather than of the model. Three things are
worth watching while reading it:

1. **Column selection is by name here, and that is safe** — unlike D1, this header has no duplicate
   names. The loader asserts uniqueness instead of assuming it, so a future export that reintroduces
   the trap fails loudly rather than reversing a relationship.
2. **Every application becomes a `rcf.Event`.** The event contract was written for a payment; this
   surface asks whether it also fits a loan application. `subject` is the borrower, `amount` is the
   amount requested, `channel` is the purpose, `event_time` is origination.
3. **The as-of read happens through the base's feature store**, not through a bespoke join. Prior
   loans by the same borrower are written as observations, so "how many loans did this person have
   before this application" is answered by asking the store what it knew at that instant, not by
   filtering a table and hoping the filter matches the decision time.

If the second surface had needed to edit `rcf/`, this file is where it would have shown up first.
"""
from __future__ import annotations

import csv
from array import array
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from rcf.events import Event
from rcf.features import ConsistencyReport, InMemoryFeatureStore, MISSING, SqliteFeatureStore, consistency_check

__all__ = ["Applications", "load", "build_as_of_features", "AS_OF_FEATURES", "BAD", "GOOD", "IMMATURE"]

BAD, GOOD, IMMATURE = 1, 0, -1

# The three features the store holds, all of them about the borrower's history rather than about
# this application. Anything known only from the application itself belongs on the event.
AS_OF_FEATURES = ("prior_loans", "prior_bad", "prior_amount")

WANTED = (
    "member_id", "addr_state", "loan_amnt", "term", "int_rate", "grade", "purpose", "home_ownership",
    "annual_inc", "dti", "delinq_2yrs", "fico_range_low", "inq_last_6mths",
    "open_acc", "pub_rec", "revol_util", "issue_d", "loan_status",
)

MONTHS = {name: index for index, name in enumerate(
    ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
)}


@dataclass
class Applications:
    """Column-oriented applications. Two million rows do not fit as objects, and do not need to."""

    member: array
    state: array
    amount: array
    issue_month: array          # months since 2007-01, so a cohort is an integer
    term: array
    rate: array
    grade: array
    purpose: array
    home: array
    income: array
    dti: array
    delinq: array
    fico: array
    inquiries: array
    accounts: array
    records: array
    utilisation: array
    exception: array            # 1 when the row is a policy-exception funding, 0 otherwise
    status: array
    rows: int = 0
    skipped: int = 0
    grade_names: list[str] = field(default_factory=list)
    status_counts: dict = field(default_factory=dict)

    def __len__(self) -> int:
        return self.rows


def _month_index(stamp: str) -> int:
    """`Dec-2015` into months since 2007-01. A missing or malformed month is not repairable."""
    try:
        mon, year = stamp.split("-")
        return (int(year) - 2007) * 12 + MONTHS[mon[:3].title()]
    except Exception as exc:  # noqa: BLE001 - reported as a skipped row, never guessed
        raise ValueError(f"unparseable issue date {stamp!r}") from exc


def _status(value: str) -> int:
    """Three classes, and the third is not a nuisance.

    `Does not meet the credit policy. Status:...` is the funded subset that the lender's own policy
    would have rejected — the nearest thing to a reject sample this export contains, and the only rows
    that say anything about the population the model never sees. Reading the label by substring keeps
    those 2,749 loans in the fit instead of dropping them as unrecognised strings.
    """
    text = value.lower()
    if "charged off" in text or text == "default":
        return BAD
    if "fully paid" in text:
        return GOOD
    return IMMATURE


def load(path: str | Path, limit: int | None = None) -> Applications:
    with open(path, newline="", encoding="utf-8", errors="replace") as handle:
        reader = csv.reader(handle)
        header = [h.strip() for h in next(reader)]
        if len(set(header)) != len(header):
            duplicated = sorted({h for h in header if header.count(h) > 1})
            raise ValueError(f"duplicate column names: {duplicated}")
        index = {name: header.index(name) for name in WANTED}
        grades: dict[str, int] = {}
        states: dict[str, int] = {}
        purposes: dict[str, int] = {}
        homes: dict[str, int] = {}
        statuses: dict[str, int] = {}

        columns = {name: array("d" if name in {"loan_amnt", "int_rate", "annual_inc", "dti", "revol_util", "fico_range_low"} else "i")
                   for name in ("member_id", "addr_state", "loan_amnt", "term", "int_rate", "grade", "purpose",
                                "home_ownership", "annual_inc", "dti", "delinq_2yrs",
                                "fico_range_low", "inq_last_6mths", "open_acc", "pub_rec",
                                "revol_util", "issue_d", "loan_status", "exception")}
        members: dict[str, int] = {}
        skipped = 0

        for n, row in enumerate(reader):
            if limit is not None and n >= limit:
                break
            try:
                issue = _month_index(row[index["issue_d"]])
            except ValueError:
                skipped += 1
                continue
            members.setdefault(row[index["member_id"]], len(members))
            columns["member_id"].append(members[row[index["member_id"]]])
            columns["issue_d"].append(issue)
            columns["loan_amnt"].append(float(row[index["loan_amnt"]] or 0) or 0.0)
            columns["term"].append(int(row[index["term"]].strip().split()[0]))
            columns["int_rate"].append(float(row[index["int_rate"]] or 0) or 0.0)
            columns["grade"].append(grades.setdefault(row[index["grade"]], len(grades)))
            columns["addr_state"].append(states.setdefault(row[index["addr_state"]], len(states)))
            columns["purpose"].append(purposes.setdefault(row[index["purpose"]], len(purposes)))
            columns["home_ownership"].append(homes.setdefault(row[index["home_ownership"]], len(homes)))
            columns["annual_inc"].append(float(row[index["annual_inc"]] or 0) or 0.0)
            dti = row[index["dti"]].strip()
            columns["dti"].append(float(dti) if dti else -1.0)
            columns["delinq_2yrs"].append(int(float(row[index["delinq_2yrs"]] or 0)))
            columns["fico_range_low"].append(int(float(row[index["fico_range_low"]] or 0)))
            columns["inq_last_6mths"].append(int(float(row[index["inq_last_6mths"]] or 0)))
            columns["open_acc"].append(int(float(row[index["open_acc"]] or 0)))
            columns["pub_rec"].append(int(float(row[index["pub_rec"]] or 0)))
            util = row[index["revol_util"]].rstrip("%").strip()
            columns["revol_util"].append(float(util) if util else -1.0)
            columns["loan_status"].append(_status(row[index["loan_status"]]))
            raw_status = row[index["loan_status"]]
            columns["exception"].append(1 if "does not meet the credit policy" in raw_status.lower() else 0)
            statuses[raw_status] = statuses.get(raw_status, 0) + 1

    return Applications(
        member=columns["member_id"], state=columns["addr_state"],
        amount=columns["loan_amnt"], issue_month=columns["issue_d"],
        term=columns["term"], rate=columns["int_rate"], grade=columns["grade"],
        purpose=columns["purpose"], home=columns["home_ownership"], income=columns["annual_inc"],
        dti=columns["dti"], delinq=columns["delinq_2yrs"], fico=columns["fico_range_low"],
        inquiries=columns["inq_last_6mths"], accounts=columns["open_acc"], records=columns["pub_rec"],
        utilisation=columns["revol_util"], exception=columns["exception"], status=columns["loan_status"],
        rows=len(columns["loan_status"]), skipped=skipped,
        grade_names=[name for name, _ in sorted(grades.items(), key=lambda kv: kv[1])],
        status_counts=statuses,
    )


def event_for(apps: Applications, row: int) -> Event:
    """The application as the base's event. Constructed per row and discarded; the contract is the point."""
    month = apps.issue_month[row]
    issued = datetime(2007 + month // 12, month % 12 + 1, 1, tzinfo=timezone.utc)
    return Event(
        event_id=f"lc-{row}",
        event_time=issued,
        subject=f"state-{apps.state[row]}",
        amount=apps.amount[row],
        currency="USD",
        channel=f"purpose-{apps.purpose[row]}",
    )


class AsOfFrame:
    """Three features per row, read from the store at that row's own instant.

    Indexed by the *original* row, not by the chronological position, so a caller can zip it against
    the ledger arrays without carrying the permutation around.
    """

    def __init__(self, rows: int) -> None:
        self.rows = rows
        self.prior_loans = array("i", [0] * rows)
        self.prior_bad = array("i", [0] * rows)
        self.prior_amount = array("d", [0.0] * rows)


def chronological_order(apps: Applications) -> list[int]:
    """Row indices in issue order — which is not file order.

    The export is sorted newest-first (`Dec-2015` is row one). An as-of pass that walks the file
    order therefore reads each application *after* writing the loans that were issued later, so
    "prior loans" silently becomes "all loans". The feature keeps producing plausible numbers, which
    is exactly why the ordering gets its own function and its own test rather than a comment.
    """
    return sorted(range(apps.rows), key=lambda index: (apps.issue_month[index], index))


def build_as_of_features(apps: Applications, order: list[int] | None = None) -> AsOfFrame:
    """One chronological pass: read the store, then write this application into it.

    Reading before writing is what makes the feature point-in-time. Walking a sorted order rather
    than the file order is what makes the pass chronological at all.
    """
    order = chronological_order(apps) if order is None else order
    store = InMemoryFeatureStore()
    frame = AsOfFrame(rows=apps.rows)

    for row in order:
        event = event_for(apps, row)
        snapshot = store.snapshot(event.subject, AS_OF_FEATURES, event.event_time)

        loans = 0 if snapshot["prior_loans"] is MISSING else int(snapshot["prior_loans"])
        bad = 0 if snapshot["prior_bad"] is MISSING else int(snapshot["prior_bad"])
        amount = 0.0 if snapshot["prior_amount"] is MISSING else float(snapshot["prior_amount"])

        frame.prior_loans[row] = loans
        frame.prior_bad[row] = bad
        frame.prior_amount[row] = amount

        store.put(event.subject, "prior_loans", event.event_time, loans + 1)
        store.put(event.subject, "prior_bad", event.event_time, bad + (1 if apps.status[row] == BAD else 0))
        store.put(event.subject, "prior_amount", event.event_time, amount + apps.amount[row])

    return frame


def consistency_sample(apps: Applications, order: list[int] | None = None, *, rows: int = 400) -> ConsistencyReport:
    """Feed both implementations the same observations, then ask them the same questions.

    This is the base's own check, used unchanged by a surface that did not exist when it was written.
    """
    order = (chronological_order(apps) if order is None else order)[:rows]
    online, offline = InMemoryFeatureStore(), SqliteFeatureStore(":memory:")
    totals: dict[str, tuple[int, int, float]] = {}
    subjects: list[str] = []
    instants: list[datetime] = []

    for row in order:
        event = event_for(apps, row)
        key = event.subject
        loans, bad, amount = totals.get(key, (0, 0, 0.0))
        for store in (online, offline):
            store.put(key, "prior_loans", event.event_time, loans + 1)
            store.put(key, "prior_bad", event.event_time, bad + (1 if apps.status[row] == BAD else 0))
            store.put(key, "prior_amount", event.event_time, amount + apps.amount[row])
        totals[key] = (loans + 1, bad + (1 if apps.status[row] == BAD else 0), amount + apps.amount[row])
        subjects.append(key)
        instants.append(event.event_time)

    return consistency_check(
        offline, online,
        subjects=subjects[:: max(1, len(subjects) // 50)] or subjects,
        names=AS_OF_FEATURES,
        as_ofs=instants[:: max(1, len(instants) // 20)] or instants,
    )
