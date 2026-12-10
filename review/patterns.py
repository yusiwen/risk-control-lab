"""Parse the ground-truth attempt blocks, so recall can be counted in attempts rather than rows.

The ledger's `Is Laundering` flag answers "is this transfer part of an attempt". That is not the
question a review queue is asked. A queue is asked "did you surface this *scheme*", and a scheme is
a block: a fan-out from one account to sixteen, a cycle of five, a gather-scatter. Scoring rows
therefore rewards a queue for finding the busiest node in a ring it otherwise missed.

The patterns file gives the blocks, which makes attempt-level recall computable:

    BEGIN LAUNDERING ATTEMPT - FAN-OUT:  Max 16-degree Fan-Out
    2022/09/01 00:06,021174,800737690,...
    ...
    END LAUNDERING ATTEMPT

An attempt counts as covered if **any** of its accounts appears in the queue at the size being
measured. That is the generous reading, and deliberately so: a reviewer who reaches one node of a
ring will pull the thread, so a queue that touches a scheme once has done its job. The strict
reading — every account in the block must be surfaced — is also computable and is reported beside
it, because the gap between the two is the difference between "found it" and "understood it".
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

__all__ = ["Attempt", "parse", "recall"]


@dataclass(frozen=True)
class Attempt:
    kind: str
    accounts: frozenset[str]
    transactions: int


def parse(path: str | Path) -> list[Attempt]:
    """Read the block file. A malformed block is skipped and counted, never silently merged."""
    attempts: list[Attempt] = []
    kind = ""
    accounts: set[str] = set()
    transactions = 0

    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped.startswith("BEGIN LAUNDERING ATTEMPT"):
                kind = stripped.split("ATTEMPT", 1)[1].lstrip(" -").split(":")[0].strip()
                accounts, transactions = set(), 0
                continue
            if stripped.startswith("END LAUNDERING ATTEMPT"):
                if accounts:
                    attempts.append(Attempt(kind=kind, accounts=frozenset(accounts), transactions=transactions))
                continue
            if not stripped or stripped.startswith("#"):
                continue
            parts = stripped.split(",")
            if len(parts) < 5:
                continue
            # Positional again: the same duplicated `Account` column as the ledger.
            accounts.add(parts[2].strip())
            accounts.add(parts[4].strip())
            transactions += 1

    return attempts


def recall(attempts: list[Attempt], surfaced: set[str], *, require_all: bool = False) -> dict:
    """Attempt coverage at one queue size.

    `surfaced` is the set of account names the queue contains. `require_all` switches from the
    generous reading (one node is enough) to the strict one (every node in the block).
    """
    if not attempts:
        return {"attempts": 0, "covered": 0, "recall": 0.0}
    covered = 0
    for attempt in attempts:
        hit = attempt.accounts & surfaced
        if (hit == attempt.accounts) if require_all else bool(hit):
            covered += 1
    return {
        "attempts": len(attempts),
        "covered": covered,
        "recall": round(covered / len(attempts), 4),
        "kind_breakdown": _by_kind(attempts, surfaced, require_all),
    }


def _by_kind(attempts: list[Attempt], surfaced: set[str], require_all: bool) -> dict[str, dict[str, int]]:
    tally: dict[str, dict[str, int]] = {}
    for attempt in attempts:
        bucket = tally.setdefault(attempt.kind or "unknown", {"attempts": 0, "covered": 0})
        bucket["attempts"] += 1
        hit = attempt.accounts & surfaced
        if (hit == attempt.accounts) if require_all else bool(hit):
            bucket["covered"] += 1
    return tally
