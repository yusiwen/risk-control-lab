"""The review surface: discovery, ranking and the case queue.

This is the first surface built on the base, and it does not edit the base to do it. Everything
it needs is already there — `rcf.manifest` to refuse unrecorded data, `rcf.evaluation` to write a
bundle that regenerates its own report. What lives here is the part that is specific to a
human review queue and does not generalise: the signals, the ranking, and the artefact.

The next surface is the test: if building it requires editing `rcf/`, the base was wrong.
"""
from __future__ import annotations

__all__ = ["aggregate", "signals", "queue"]
