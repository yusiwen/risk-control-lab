"""The canonical event: one record shape for "something happened".

Three surfaces read this record. The online surface reads it once, the batch surface
aggregates it, the review surface reconstructs a timeline from it. If each of them
defined its own record, the "one base" claim would be false before a single model was
written — so the shape is frozen here and everything else adapts to it.

The two properties that matter downstream: `event_time` is a timezone-aware instant
(not a naive string), and `to_record()` is canonical, so two equal events digest equal.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

__all__ = ["Event", "EventError", "parse_time"]


class EventError(ValueError):
    """An event that cannot be trusted to mean what it says."""


def parse_time(value: str | datetime) -> datetime:
    """Coerce to a timezone-aware UTC datetime. A naive timestamp is not a point in time."""
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise EventError("event_time must be timezone-aware; a naive timestamp is not a point in time")
    return dt.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class Event:
    event_id: str
    event_time: datetime
    subject: str
    amount: float
    currency: str
    channel: str
    counterparty: str | None = None
    raw: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.event_id:
            raise EventError("event_id is required")
        object.__setattr__(self, "event_time", parse_time(self.event_time))
        if not self.subject:
            raise EventError("subject is required")
        if isinstance(self.amount, bool) or not isinstance(self.amount, (int, float)):
            raise EventError(f"amount must be a number, got {type(self.amount).__name__}")
        if not math.isfinite(float(self.amount)):
            raise EventError(f"amount must be finite, got {self.amount!r}")
        object.__setattr__(self, "amount", float(self.amount))
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise EventError(f"currency must be a three-letter code, got {self.currency!r}")
        object.__setattr__(self, "currency", self.currency.upper())
        if not self.channel:
            raise EventError("channel is required; an event with no channel cannot be replayed")
        try:
            json.dumps(dict(self.raw), sort_keys=True)
        except TypeError as exc:
            raise EventError(f"raw payload must be JSON-serialisable: {exc}") from exc

    def to_record(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_time": self.event_time.isoformat(),
            "subject": self.subject,
            "counterparty": self.counterparty,
            "amount": self.amount,
            "currency": self.currency,
            "channel": self.channel,
            "raw": dict(self.raw),
        }

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> "Event":
        return cls(**dict(record))

    @classmethod
    def from_row(cls, row: Mapping[str, Any], *, mapping: Mapping[str, str]) -> "Event":
        """Build from a source row, e.g. a CSV line from a dataset.

        `mapping` names the source column for each required field, which is what keeps the
        dataset adapter separate from the event contract: D1's header has two columns both
        called `Account`, so a mapping by position is the only correct way to read it.
        """
        fields: dict[str, Any] = {}
        for target in ("event_id", "event_time", "subject", "amount", "currency", "channel"):
            column = mapping.get(target)
            if column is None:
                raise EventError(f"mapping is missing {target!r}")
            fields[target] = row[column]
        # A CSV cell is text; the contract is typed. Coercion lives here, at the one boundary
        # where untyped input enters, rather than being spread through the callers.
        fields["amount"] = float(fields["amount"])
        for text_field in ("event_id", "subject", "currency", "channel"):
            fields[text_field] = str(fields[text_field])
        return cls(counterparty=row.get(mapping["counterparty"]) if "counterparty" in mapping else None,
                   raw=dict(row), **fields)

    def digest(self) -> str:
        canonical = json.dumps(self.to_record(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()
