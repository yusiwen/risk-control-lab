"""Decision log and deterministic replay.

A decision that cannot be replayed is not a decision, it is an opinion with a timestamp.
Replay means: feed the logged event and the logged instant back through the same policy and
the same store, and get the same outcome, the same score and the same feature digest.

Three things can make replay fail, and they are distinguishable on purpose:

  * the policy version changed (an intended change, so the log must be re-baselined),
  * a late observation was back-dated under the decision instant (a data defect, and the
    reason `decided_at` is logged rather than inferred),
  * the decision was never reproducible to begin with (an LLM in the path, an unseeded
    random draw, a wall-clock read) — which is why none of those belong on a decision path.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping, Sequence

from .events import Event, parse_time
from .features import MISSING, FeatureStore

__all__ = ["Decision", "DecisionLog", "ReplayReport", "feature_digest", "replay"]

Policy = Callable[[Event, Mapping[str, Any]], "tuple[str, float]"]


@dataclass(frozen=True, slots=True)
class Decision:
    decision_id: str
    event_id: str
    outcome: str
    score: float
    reasons: tuple[str, ...]
    feature_digest: str
    policy_version: str
    decided_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "decided_at", parse_time(self.decided_at))
        if not self.decision_id:
            raise ValueError("decision_id is required")
        if not self.policy_version:
            raise ValueError("policy_version is required; an unattributed decision cannot be replayed")

    def to_record(self) -> dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "event_id": self.event_id,
            "outcome": self.outcome,
            "score": self.score,
            "reasons": list(self.reasons),
            "feature_digest": self.feature_digest,
            "policy_version": self.policy_version,
            "decided_at": self.decided_at.isoformat(),
        }

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> "Decision":
        data = dict(record)
        data["reasons"] = tuple(data.get("reasons", ()))
        return cls(**data)


class DecisionLog:
    def __init__(self, decisions: Sequence[Decision] = ()) -> None:
        self._rows: list[Decision] = list(decisions)

    def append(self, decision: Decision) -> None:
        self._rows.append(decision)

    def __len__(self) -> int:
        return len(self._rows)

    def __iter__(self) -> Iterator[Decision]:
        return iter(self._rows)

    def write(self, path: str | Path) -> Path:
        target = Path(path)
        target.write_text("".join(json.dumps(d.to_record(), sort_keys=True) + "\n" for d in self._rows))
        return target

    @classmethod
    def read(cls, path: str | Path) -> "DecisionLog":
        lines = Path(path).read_text().splitlines()
        return cls([Decision.from_record(json.loads(line)) for line in lines if line.strip()])


def feature_digest(features: Mapping[str, Any]) -> str:
    """Canonical digest of a feature snapshot. MISSING stays distinguishable from None."""
    payload = {name: ("<missing>" if value is MISSING else value) for name, value in sorted(features.items())}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class ReplayReport:
    total: int
    matched: int
    details: tuple[str, ...]

    @property
    def mismatched(self) -> int:
        return self.total - self.matched

    @property
    def ok(self) -> bool:
        return self.mismatched == 0

    def __str__(self) -> str:
        if self.ok:
            return f"replayed {self.total} decisions, all identical"
        lines = [f"replayed {self.total} decisions, {self.mismatched} differ"]
        lines += [f"  {line}" for line in self.details[:10]]
        return "\n".join(lines)


def replay(
    *,
    events: Mapping[str, Event],
    store: FeatureStore,
    policy: Policy,
    log: DecisionLog,
    features_for: Sequence[str],
) -> ReplayReport:
    """Recompute every logged decision from the event, the instant and the store."""
    details: list[str] = []
    matched = 0
    for decision in log:
        event = events.get(decision.event_id)
        if event is None:
            details.append(f"{decision.decision_id}: event {decision.event_id} is not in the replay set")
            continue
        features = store.snapshot(event.subject, features_for, decision.decided_at)
        problems: list[str] = []
        if feature_digest(features) != decision.feature_digest:
            problems.append("features differ from the logged snapshot")
        outcome, score = policy(event, features)
        if outcome != decision.outcome:
            problems.append(f"outcome {decision.outcome!r} became {outcome!r}")
        if abs(float(score) - decision.score) > 1e-9:
            problems.append(f"score {decision.score} became {score}")
        if problems:
            details.append(f"{decision.decision_id}: " + "; ".join(problems))
        else:
            matched += 1
    return ReplayReport(total=len(log), matched=matched, details=tuple(details))
