#!/usr/bin/env python3
"""Record three decisions, replay them, then back-date an observation and watch replay fail."""
from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from rcf.decisions import Decision, DecisionLog, feature_digest, replay  # noqa: E402
from rcf.events import Event, parse_time  # noqa: E402
from rcf.features import MISSING, SqliteFeatureStore  # noqa: E402

T0 = parse_time("2026-03-01T00:00:00Z")
NAMES = ["velocity_6h", "new_device"]


def policy(event, features):
    velocity = features.get("velocity_6h")
    new_device = features.get("new_device")
    score = 0.0
    if velocity is not MISSING:
        score += float(velocity)
    if new_device is True:
        score += 2.0
    return ("block" if score >= 3 else "allow", score)


def main() -> int:
    store = SqliteFeatureStore(":memory:")
    store.put("acct-1", "velocity_6h", T0, 1.0)
    store.put("acct-1", "new_device", T0, False)

    events = {}
    log = DecisionLog()
    for index, hours in enumerate((1, 2, 3), start=1):
        decided_at = T0 + timedelta(hours=hours)
        event = Event(f"e{index}", decided_at, "acct-1", 100.0 * index, "usd", "card")
        events[event.event_id] = event
        snapshot = store.snapshot(event.subject, NAMES, decided_at)
        outcome, score = policy(event, snapshot)
        log.append(
            Decision(f"d{index}", event.event_id, outcome, score, ("velocity_6h",), feature_digest(snapshot), "policy@1", decided_at)
        )

    print("1) first replay:")
    print("  ", replay(events=events, store=store, policy=policy, log=log, features_for=NAMES))
    print("2) replay again:")
    print("  ", replay(events=events, store=store, policy=policy, log=log, features_for=NAMES))

    print("\n3) back-date one observation, 30 minutes before the first decision:")
    store.put("acct-1", "velocity_6h", T0 + timedelta(minutes=30), 9.0)
    report = replay(events=events, store=store, policy=policy, log=log, features_for=NAMES)
    print("  ", report)
    if report.ok:
        print("\nReplay did not notice the back-dating, which means the checker is broken, not the data.")
        return 1
    print("\nThree decisions are now unexplainable, and not one line of code changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
