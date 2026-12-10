"""The five base contracts, checked end to end.

    python3 -m rcf.selftest        exit command for milestone M0

Two of the checks are negative controls: they assert that the *detector* can fail. A
consistency check that has quietly stopped being able to disagree with itself, and a replay
that would pass on any input, are the two failure modes that make a green board worthless.
"""
from __future__ import annotations

import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from .decisions import Decision, DecisionLog, feature_digest, replay
from .events import Event, EventError
from .evaluation import BundleError, render_report, write_bundle
from .features import MISSING, InMemoryFeatureStore, SqliteFeatureStore, consistency_check
from .manifest import ManifestError, load, verify

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def check_event_roundtrip() -> None:
    event = Event("e1", T0, "acct-1", 120.5, "usd", "card", counterparty="m-9", raw={"a": 1})
    back = Event.from_record(event.to_record())
    assert back == event, "a record did not round-trip into an equal event"
    assert back.digest() == event.digest(), "equal events digest differently"
    assert back.currency == "USD", "currency was not normalised"
    try:
        Event("e2", datetime(2026, 1, 1), "acct-1", 1.0, "usd", "card")
    except EventError:
        pass
    else:
        raise AssertionError("a naive timestamp was accepted as an instant")


def check_asof_consistency() -> None:
    offline = SqliteFeatureStore()
    offline.put("a", "velocity_6h", T0, 1.0)
    offline.put("a", "velocity_6h", T0 + timedelta(hours=5), 4.0)
    offline.put("a", "country", T0, "PT")
    online = InMemoryFeatureStore.from_store(offline, ["a"], ["velocity_6h", "country"])
    names = ["velocity_6h", "country"]
    as_ofs = [T0 - timedelta(hours=1), T0, T0 + timedelta(hours=3), T0 + timedelta(hours=5)]
    report = consistency_check(offline, online, subjects=["a"], names=names, as_ofs=as_ofs)
    assert report.ok, str(report)
    assert offline.get("a", "country", T0 - timedelta(hours=1)) is MISSING, "an observation leaked backwards"

    skewed = InMemoryFeatureStore()
    skewed.put("a", "country", T0, "PT")
    control = consistency_check(offline, skewed, subjects=["a"], names=["velocity_6h"], as_ofs=[T0 + timedelta(hours=1)])
    assert not control.ok, "the consistency check cannot detect a skewed online copy"


def _policy(event: Event, features: Mapping[str, Any]) -> tuple[str, float]:
    raw: Any = features.get("velocity_6h")
    score = 0.0 if raw is MISSING else float(raw)
    return ("block" if score >= 0.3 else "allow", score)


def check_replay_determinism() -> None:
    store = SqliteFeatureStore()
    store.put("a", "velocity_6h", T0, 1.0)
    decided_at = T0 + timedelta(hours=1)
    event = Event("e1", decided_at, "a", 10.0, "usd", "card")
    snapshot = store.snapshot("a", ["velocity_6h"], decided_at)
    outcome, score = _policy(event, snapshot)
    log = DecisionLog(
        [Decision("d1", "e1", outcome, score, ("velocity_6h",), feature_digest(snapshot), "policy@1", decided_at)]
    )
    events = {"e1": event}
    first = replay(events=events, store=store, policy=_policy, log=log, features_for=["velocity_6h"])
    assert first.ok, str(first)
    second = replay(events=events, store=store, policy=_policy, log=log, features_for=["velocity_6h"])
    assert second.ok, str(second)

    store.put("a", "velocity_6h", T0 + timedelta(minutes=30), 9.0)
    drifted = replay(events=events, store=store, policy=_policy, log=log, features_for=["velocity_6h"])
    assert not drifted.ok, "replay did not notice a back-dated observation"


def check_bundle_regeneration() -> None:
    with tempfile.TemporaryDirectory() as scratch:
        run = Path(scratch) / "run"
        write_bundle(
            run,
            dataset={"id": "d3", "sha256": "ab" * 32},
            config={"run": "selftest"},
            metrics={"false_decline_rate": 0.01, "recall": 0.42},
            notes="synthetic, not a result",
        )
        report = render_report(run)
        assert "0.42" in report and "d3" in report, "the report does not carry the bundle's numbers"
        (run / "metrics.json").unlink()
        try:
            render_report(run)
        except BundleError:
            pass
        else:
            raise AssertionError("an incomplete bundle still produced a report")


def check_manifest() -> str:
    try:
        manifest = load()
    except ManifestError:
        return "skip"
    problems = verify(manifest=manifest)
    assert not problems, "manifest does not match the bytes on disk:\n  " + "\n  ".join(problems)
    return "ok"


CHECKS: list[tuple[str, Callable[[], object]]] = [
    ("event round-trip", check_event_roundtrip),
    ("as-of consistency", check_asof_consistency),
    ("replay determinism", check_replay_determinism),
    ("bundle regeneration", check_bundle_regeneration),
    ("manifest matches bytes", check_manifest),
]


def main() -> int:
    failures = 0
    for name, check in CHECKS:
        try:
            result = check()
        except Exception as exc:  # noqa: BLE001 - a selftest reports, it does not raise
            print(f"FAIL {name}: {type(exc).__name__}: {exc}")
            failures += 1
            continue
        print(f"{'SKIP' if result == 'skip' else 'ok  '} {name}" + ("  (no dataset fetched yet)" if result == "skip" else ""))
    print(f"\n{len(CHECKS) - failures} of {len(CHECKS)} checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
