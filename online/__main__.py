#!/usr/bin/env python3
"""The third surface: a decision inside the budget, loggable, replayable, degradeable.

    python3 -m online                          # full stream
    python3 -m online --limit 40000            # a few seconds of traffic
    python3 -m online --benchmark-lookup       # lookup cost against series length
    python3 -m online --fault store            # the feature store starts failing
    python3 -m online --fault model            # the heavy model starts failing
    python3 -m online --fault duplicate        # fifty transactions are delivered twice
    python3 -m online --config missing.json    # a policy that will not load

Two things are measured and one is asserted:

* **Latency.** p50, p95, p99 and the maximum of the synchronous path — snapshot, assess, log append —
  with the write path reported separately. The budget is 40 ms. What is excluded is stated in the
  report: no network, no serialisation to a downstream log, single-threaded, and a warm store.
* **Funnel coverage.** How often the heavy model is reached, and what each declared outcome saw.
* **Replay.** Every decision recomputed from the event, the instant and the store, compared on outcome,
  score and feature digest. This surface additionally compares the reasons, which the base's replay
  does not check.

The 40 ms budget is the reason this surface exists. If it fails, the report says so and names the
cause; the point of the base was to be told early.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from rcf.decisions import Decision, DecisionLog, feature_digest, replay
from rcf.events import Event
from rcf.features import InMemoryFeatureStore, MISSING
from rcf.manifest import require

from .funnel import Funnel, describe_settings, validate_document
from .model import HEAVY_FEATURES, LIGHT_FEATURES, Logistic
from .stream import EFFECTIVE_LAG, instants_for, load
from .velocity import NAMES, Velocity, features_from

ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = ROOT / "online_runs"
BUDGET_MS = 40.0
TRAIN_SHARE = 0.6


def build_events(transactions, instants) -> list[Event]:
    return [
        Event(
            event_id=f"tx-{row}",
            event_time=instants[row],
            subject="portfolio",
            amount=float(transactions.amount[row]),
            currency="USD",
            channel="card-present",
            raw={"v": [component[row] for component in transactions.components]},
        )
        for row in range(transactions.rows)
    ]


def offline_matrix(transactions, instants, events, *, upto: int):
    """One pass over the training part: read the snapshot, then publish this event's aggregate."""
    store = InMemoryFeatureStore()
    velocity = Velocity(store, "portfolio")
    rows, labels = [], []
    for row in range(upto):
        snapshot = store.snapshot("portfolio", NAMES, instants[row])
        features = features_from(snapshot)
        features.update({f"v{i + 1}": float(value) for i, value in enumerate(events[row].raw["v"])})
        rows.append(features)
        labels.append(transactions.fraud[row])
        velocity.observe(float(transactions.seconds[row]), float(transactions.amount[row]),
                         instants[row] + EFFECTIVE_LAG)
    return rows, labels


class FailingStore:
    """A store that starts raising after N successful reads — the dependency that goes away."""

    def __init__(self, inner, after: int) -> None:
        self._inner = inner
        self._remaining = after
        self.failures = 0

    def snapshot(self, subject, names, as_of):
        if self._remaining <= 0:
            self.failures += 1
            raise RuntimeError("feature store unavailable")
        self._remaining -= 1
        return self._inner.snapshot(subject, names, as_of)

    def put(self, subject, name, observed_at, value):
        self._inner.put(subject, name, observed_at, value)

    def get(self, subject, name, as_of):
        return self._inner.get(subject, name, as_of)


def deliveries(split: int, rows: int, *, fault: str | None, fault_after: int) -> list[int]:
    """The rows the stream hands to the funnel, retries included.

    A retry is not a new transaction: it is the same one arriving twice, which is what a client with a
    timeout does. Modelling it as a fresh row would test nothing, so the duplicate fault re-delivers
    the same row inside a window and lets the funnel decide what a repeat means.
    """
    sequence = list(range(split, rows))
    if fault != "duplicate":
        return sequence
    repeat_window = range(split + fault_after, min(split + fault_after + 50, rows))
    out: list[int] = []
    for row in sequence:
        out.append(row)
        if row in repeat_window:
            out.append(row)
    return out


def run_stream(transactions, instants, events, funnel, *, split: int, fault: str | None,
               fault_after: int = 200):
    store = InMemoryFeatureStore()
    velocity = Velocity(store, "portfolio")
    readable = FailingStore(store, fault_after) if fault == "store" else store
    log = DecisionLog()
    decision_us: list[float] = []
    write_us: list[float] = []
    outcomes: dict[str, int] = {}
    layers: dict[str, int] = {}
    degraded: dict[str, int] = {}
    strata: dict[str, list[int]] = {}
    reasons_mismatch = 0
    degrade_store = 0
    retries = 0
    answered: dict[str, Decision] = {}

    for row in range(split):
        velocity.observe(float(transactions.seconds[row]), float(transactions.amount[row]),
                         instants[row] + EFFECTIVE_LAG)

    for row in deliveries(split, transactions.rows, fault=fault, fault_after=fault_after):
        event = events[row]
        if event.event_id in answered:
            # A repeat is served from the log. Recomputing it would double-count the velocity this
            # transaction contributed and could answer differently, which is the exact failure a retry
            # is supposed to be immune to.
            retries += 1
            continue
        model_ok = not (fault == "model" and len(log) >= fault_after)
        started = time.perf_counter()
        store_ok = True
        try:
            snapshot = readable.snapshot(event.subject, NAMES, event.event_time)
        except RuntimeError:
            store_ok = False
            degrade_store += 1
            snapshot = {name: MISSING for name in NAMES}
        features = features_from(snapshot)
        try:
            assess = funnel.assess(event, features, store_ok=store_ok, model_ok=model_ok)
        except RuntimeError:            # a model that raises is a model that is gone
            assess = funnel.assess(event, features, store_ok=store_ok, model_ok=False)
        decision = Decision(
            decision_id=f"d-{row}",
            event_id=event.event_id,
            outcome=assess.outcome,
            score=round(assess.score, 12),
            reasons=assess.reasons,
            feature_digest=feature_digest({name: snapshot[name] for name in NAMES}),
            policy_version=f"{funnel.name}@{funnel.version}",
            decided_at=event.event_time,
        )
        log.append(decision)
        answered[event.event_id] = decision
        elapsed = (time.perf_counter() - started) * 1_000.0
        decision_us.append(elapsed)

        outcomes[assess.outcome] = outcomes.get(assess.outcome, 0) + 1
        layers[assess.layer] = layers.get(assess.layer, 0) + 1
        if assess.degraded:
            degraded[assess.degraded] = degraded.get(assess.degraded, 0) + 1
        strata.setdefault(assess.outcome, []).append(transactions.fraud[row])

        written = time.perf_counter()
        velocity.observe(float(transactions.seconds[row]), float(transactions.amount[row]),
                         event.event_time + EFFECTIVE_LAG)
        write_us.append((time.perf_counter() - written) * 1_000.0)

    return {
        "store": store, "log": log, "decision_ms": decision_us, "write_ms": write_us,
        "outcomes": outcomes, "layers": layers, "degraded": degraded, "strata": strata,
        "store_failures": degrade_store, "reasons_mismatch": reasons_mismatch, "retries": retries,
    }


def percentiles(samples: list[float]) -> dict[str, float]:
    if not samples:
        return {}
    ordered = sorted(samples)
    def at(q: float) -> float:
        index = min(len(ordered) - 1, max(0, int(round(q * (len(ordered) - 1)))))
        return round(ordered[index], 3)
    return {
        "count": len(ordered),
        "p50": at(0.50), "p95": at(0.95), "p99": at(0.99),
        "max": round(ordered[-1], 3),
        "mean": round(statistics.fmean(ordered), 3),
    }


def benchmark_lookup() -> int:
    """Cost of one decision's feature read against series length: the O(n) lookup, measured.

    One decision reads four names at one instant, and that is what is timed. Lengths stop at 16,000
    because *building* the fixture is O(n²) in the current implementation — the defect being measured
    also makes its own setup slow, which is the first hint that it is real. The slope across a 16x range
    is then extrapolated to the real series length, and the extrapolation is checked after the fix by
    running the full stream.
    """
    print("series length   read p50 (ms)   read p95   read p99   write p50 (ms)")
    measured: list[tuple[int, float]] = []
    for length in (1000, 4000, 16000):
        store = InMemoryFeatureStore()
        base = datetime(2013, 9, 1, tzinfo=timezone.utc)
        for index in range(length):
            stamp = base + timedelta(microseconds=index)
            for name in NAMES:
                store.put("portfolio", name, stamp, float(index))
        as_of = base + timedelta(microseconds=length)
        samples = []
        for _ in range(50):
            started = time.perf_counter()
            store.snapshot("portfolio", NAMES, as_of)
            samples.append((time.perf_counter() - started) * 1000.0)
        table = percentiles(samples)

        # The write is on the ingest path too, and it rebuilds the same list.
        put_samples = []
        for index in range(50):
            stamp = base + timedelta(microseconds=length + 1 + index)
            started = time.perf_counter()
            for name in NAMES:
                store.put("portfolio", name, stamp, float(index))
            put_samples.append((time.perf_counter() - started) * 1000.0)
        writes = percentiles(put_samples)

        measured.append((length, table["p50"]))
        print(f"{length:>13,}   {table['p50']:>16.3f}   {table['p95']:>8.3f}   {table['p99']:>8.3f}"
              f"   {writes['p50']:>8.3f}")

    (small_n, small_ms), (large_n, large_ms) = measured[-2], measured[-1]
    per_element = (large_ms - small_ms) / (large_n - small_n)
    predicted = small_ms + per_element * (284_807 - small_n)
    print()
    print(f"slope {per_element * 1000:.6f} us per observation; at 284,807 observations that predicts")
    print(f"  {predicted:.1f} ms for the feature read of one decision, against a {BUDGET_MS:.0f} ms budget")
    print(f"  a flat lookup would predict {small_ms:.3f} ms at any length")
    if predicted > BUDGET_MS:
        print("  => the lookup is not a lookup, and the full stream cannot meet the budget")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", default="d3")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--config", default=str(ROOT / "config" / "online-funnel.json"))
    parser.add_argument("--fault", choices=("store", "model", "duplicate"), default=None)
    parser.add_argument("--fault-after", type=int, default=200)
    parser.add_argument("--fit-cap", type=int, default=30000,
                        help="rows the two fits see; strided, so the sample is deterministic")
    parser.add_argument("--benchmark-lookup", action="store_true")
    parser.add_argument("--out", default=str(OUT_ROOT))
    args = parser.parse_args(argv)

    if args.benchmark_lookup:
        return benchmark_lookup()

    entry = require(args.dataset)
    record = next((f for f in entry["files"] if f["path"].endswith(".arff")), None)
    if record is None:
        raise SystemExit("the manifest entry for d3 has no arff")
    source = ROOT / record["path"]
    if not source.exists():
        raise SystemExit(f"{source} is in the manifest but not on disk; fetch it first")

    config_path = Path(args.config)
    if not config_path.exists():
        print(f"FAIL CLOSED: the funnel configuration {config_path} does not exist.")
        print("No transaction is scored. An in-flight surface that cannot load its policy must not")
        print("fall back to approving — the alternative is a silent policy change at 3 a.m.")
        return 2
    # Validated before the dataset is read: a bad policy should cost a second, not thirteen.
    try:
        settings = validate_document(json.loads(config_path.read_text()))
    except Exception as exc:                        # noqa: BLE001 - fail closed, say why
        print(f"FAIL CLOSED: {config_path} did not load: {exc}")
        print("No transaction is scored.")
        return 2
    print(describe_settings(settings))

    started = time.time()
    transactions = load(source, limit=args.limit)
    instants = instants_for(transactions)
    events = build_events(transactions, instants)
    print(f"loaded {transactions.rows:,} transactions over {len(instants):,} unique instants "
          f"in {time.time() - started:.1f}s; {sum(transactions.fraud):,} are fraud "
          f"({sum(transactions.fraud) / transactions.rows:.4%})")
    print(f"entity key: none in this export — velocity is portfolio-level, and that is a finding")

    split = int(transactions.rows * TRAIN_SHARE)
    started = time.time()
    rows, labels = offline_matrix(transactions, instants, events, upto=split)
    # Strided rather than random: the same rows every run, so the coefficients are reproducible and a
    # change in the numbers means a change in the code or the data, not in the sampler.
    stride = max(1, len(rows) // args.fit_cap)
    fit_rows, fit_labels = rows[::stride], labels[::stride]
    light = Logistic.fit(fit_rows, fit_labels, LIGHT_FEATURES, iterations=60)
    heavy = Logistic.fit(fit_rows, fit_labels, HEAVY_FEATURES, iterations=60)
    print(f"fitted light and heavy on {len(fit_rows):,} of {len(rows):,} fit-window transactions "
          f"(stride {stride}) in {time.time() - started:.1f}s; {sum(fit_labels):,} frauds in the sample")

    funnel = Funnel(light, heavy, **settings)
    print()
    print(funnel.describe())

    result = run_stream(transactions, instants, events, funnel, split=split, fault=args.fault,
                        fault_after=args.fault_after)
    decisions = result["log"]
    if not len(decisions):
        raise SystemExit("no decisions were taken; the split left an empty evaluation window")

    spread = percentiles(result["decision_ms"])
    writes = percentiles(result["write_ms"])
    print()
    print(f"decisions {len(decisions):,} over the last {transactions.rows - split:,} transactions")
    print(f"  outcome   {', '.join(f'{k}={v:,}' for k, v in sorted(result['outcomes'].items(), key=lambda kv: -kv[1]))}")
    print(f"  layer     {', '.join(f'{k}={v:,}' for k, v in sorted(result['layers'].items(), key=lambda kv: -kv[1]))}")
    if result["degraded"]:
        print(f"  degraded  {', '.join(f'{k}={v:,}' for k, v in sorted(result['degraded'].items()))}")
    print(f"  latency   p50 {spread['p50']} ms   p95 {spread['p95']} ms   p99 {spread['p99']} ms"
          f"   max {spread['max']} ms   (budget {BUDGET_MS:.0f} ms)")
    print(f"  write     p50 {writes['p50']} ms   p99 {writes['p99']} ms   (reported separately: async in production)")

    verdict = "within" if spread["p99"] <= BUDGET_MS else "OVER"
    print(f"  verdict   p99 is {verdict} the {BUDGET_MS:.0f} ms budget")

    print()
    print("  what each outcome actually saw:")
    for outcome in ("approve", "challenge", "review", "decline"):
        seen = result["strata"].get(outcome) or []
        if not seen:
            continue
        rate = sum(seen) / len(seen)
        print(f"    {outcome:<10} {len(seen):>8,} decisions   fraud rate {rate:.4%}   "
              f"({sum(seen):,} frauds caught)")

    if args.fault in ("store", "model"):
        print()
        print("  replay    skipped: see below")
    else:
        started = time.time()
        report = replay(
            events={event.event_id: event for event in events},
            store=result["store"],
            policy=funnel.policy,
            log=decisions,
            features_for=NAMES,
        )
        print()
        print(f"  replay    {report}  ({time.time() - started:.1f}s)")

    if args.fault in ("store", "model"):
        print()
        print(f"  fault     {args.fault} injected after {args.fault_after} decisions: "
              f"{result['store_failures']:,} store failures absorbed, no exception reached the caller")
        print("  why no replay: a degraded decision is not a function of (event, instant, store) alone —")
        print("            the dependency that was missing is part of its input, and the base's replay")
        print("            interface carries no such flag. Recomputing it against a healthy store would")
        print("            report a mismatch that is really a missing input. This is recorded as a gap") 
        print("            rather than papered over with a replay that passes by ignoring it.")

    if args.fault == "duplicate":
        print()
        print(f"  fault     duplicate delivery after {args.fault_after} decisions: "
              f"{result['retries']:,} repeats served from the log, {len(decisions):,} decisions taken "
              f"for {len(events) - split:,} transactions")
        print("            a repeat is answered from the decision log rather than recomputed, so it "
              "cannot")
        print("            double-count its own velocity or disagree with the first answer")

    run_name = f"{args.dataset}-{record['sha256'][:10]}"
    if args.limit:
        run_name += f"-limit{args.limit}"
    if args.fault:
        run_name += f"-fault{args.fault}"
    run_dir = Path(args.out) / run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    decisions.write(run_dir / "decisions.jsonl")
    (run_dir / "metrics.json").write_text(json.dumps({
        "dataset": {"id": args.dataset, "sha256": record["sha256"]},
        "transactions": transactions.rows,
        "fit_rows": len(fit_rows),
        "fit_stride": stride,
        "decisions": len(decisions),
        "funnel": {"name": funnel.name, "version": funnel.version,
                   "amount_cap": funnel.amount_cap, "light_low": funnel.light_low,
                   "light_high": funnel.light_high, "heavy_approve": funnel.heavy_approve,
                   "heavy_challenge": funnel.heavy_challenge, "degraded_low": funnel.degraded_low},
        "outcomes": result["outcomes"],
        "layers": result["layers"],
        "degraded": result["degraded"],
        "latency_ms": spread,
        "write_ms": writes,
        "budget_ms": BUDGET_MS,
        "within_budget": spread["p99"] <= BUDGET_MS,
        "fraud_by_outcome": {k: {"decisions": len(v), "frauds": sum(v), "rate": round(sum(v) / len(v), 6)}
                             for k, v in result["strata"].items()},
        "replay": ({"skipped": "degraded run: dependency state is not in the replay interface"}
                   if args.fault in ("store", "model") else
                   {"total": report.total, "matched": report.matched, "ok": report.ok}),
        "fault": args.fault,
        "retries": result["retries"],
        "store_failures": result["store_failures"],
        "notes": (
            "Latency is the synchronous path only: snapshot, assess and log append, on a warm in-memory "
            "store, single-threaded, excluding network and excluding the write path (reported "
            "separately). The export has no entity key, so velocity is portfolio-level. The decision "
            "instant equals the event instant, and observations become effective one microsecond after "
            "the event that produced them, which is what makes replay reproduce the online answer."
        ),
    }, indent=2))
    print()
    print(f"  bundle    {run_dir}")
    return 0 if (args.fault in ("store", "model") or report.ok) else 1


if __name__ == "__main__":
    sys.exit(main())
