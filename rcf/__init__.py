"""Risk Control Framework — the shared base, as executable constraints.

Five contracts, one module each:

  * `events`      the canonical record of "something happened"
  * `features`    as-of semantics, with an online and an offline implementation and a
                  consistency check that compares them
  * `decisions`   the decision log and deterministic replay
  * `evaluation`  operating points, evidence bundles, and reports that regenerate from them
  * `manifest`    the dataset manifest, and the hash check that gates an experiment

The base is deliberately a set of constraints rather than a framework: no model registry, no
plugin seam, no abstractions invented before the second surface exists. Every module here
exists because deferring it would force a rewrite of a schema, a query path or a log format.

Run the contracts end to end:

    python3 -m rcf.selftest
"""
from __future__ import annotations

__version__ = "0.1.0"

from .decisions import Decision, DecisionLog, ReplayReport, feature_digest, replay
from .events import Event, EventError, parse_time
from .evaluation import (
    BundleError,
    confusion,
    load_bundle,
    loss_at_fixed_false_decline,
    percentiles,
    render_report,
    threshold_at_false_decline,
    write_bundle,
)
from .features import (
    MISSING,
    ConsistencyReport,
    InMemoryFeatureStore,
    SqliteFeatureStore,
    consistency_check,
)
from .manifest import ManifestError, load, require, summary, verify

__all__ = [
    "Decision",
    "DecisionLog",
    "Event",
    "EventError",
    "MISSING",
    "ReplayReport",
    "BundleError",
    "ConsistencyReport",
    "InMemoryFeatureStore",
    "ManifestError",
    "SqliteFeatureStore",
    "confusion",
    "consistency_check",
    "feature_digest",
    "load",
    "load_bundle",
    "loss_at_fixed_false_decline",
    "parse_time",
    "percentiles",
    "render_report",
    "replay",
    "require",
    "summary",
    "threshold_at_false_decline",
    "verify",
    "write_bundle",
    "__version__",
]
