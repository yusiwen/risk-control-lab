"""Operating points, evidence bundles, and the numbers a report may quote.

The rule this module enforces is the one `08-evaluation.md` states: a decision metric is
quoted at a stated operating point. AUC is available as a diagnostic, never as a headline,
because it hides the threshold the business actually runs.

A bundle is a directory of plain JSON plus a `notes.md`, and `render_report` regenerates the
markdown from those files alone. That is what makes "the number came out of a bundle" a
testable property instead of a promise: anything read from this report can be traced to a
file, and a hand-edited sentence has nowhere to live.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

__all__ = [
    "percentiles",
    "confusion",
    "threshold_at_false_decline",
    "loss_at_fixed_false_decline",
    "write_bundle",
    "load_bundle",
    "render_report",
    "BundleError",
]


class BundleError(RuntimeError):
    """A bundle that cannot regenerate its own report is not an evidence bundle."""


Row = tuple[float, int]  # (score, label); label 1 means the bad outcome (fraud, default)


def percentiles(values: Iterable[float], ps: Sequence[int] = (50, 99)) -> dict[int, float]:
    """Nearest-rank percentiles. p99 on 40 samples is the second-slowest request, not a tail."""
    ordered = sorted(values)
    if not ordered:
        return {}
    return {p: ordered[max(0, min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1))))] for p in ps}


def confusion(rows: Sequence[Row], threshold: float) -> dict[str, float]:
    """Block when score >= threshold. A false decline is a legitimate row that was blocked."""
    tp = fp = tn = fn = 0
    for score, label in rows:
        blocked = score >= threshold
        if label == 1:
            tp, fn = (tp + 1, fn) if blocked else (tp, fn + 1)
        else:
            fp, tn = (fp + 1, tn) if blocked else (fp, tn + 1)
    legit, bad = fp + tn, tp + fn
    return {
        "threshold": float(threshold),
        "blocked_bad": tp,
        "blocked_legit": fp,
        "allowed_bad": fn,
        "allowed_legit": tn,
        "false_decline_rate": fp / legit if legit else 0.0,
        "recall": tp / bad if bad else 0.0,
        "precision": tp / (tp + fp) if (tp + fp) else 0.0,
    }


def threshold_at_false_decline(rows: Sequence[Row], target_rate: float) -> float:
    """Lowest threshold whose false-decline rate stays within target.

    Lowest, because blocking more catches more of the bad outcomes; the target is the budget
    the business set, and spending it fully is the point.
    """
    if not 0.0 <= target_rate <= 1.0:
        raise ValueError("target_rate must be within [0, 1]")
    candidates = sorted({score for score, _ in rows})
    for threshold in candidates:
        if confusion(rows, threshold)["false_decline_rate"] <= target_rate:
            return threshold
    return (max(candidates) + 1.0) if candidates else 0.0


def loss_at_fixed_false_decline(rows: Sequence[Row], *, target_rate: float) -> dict[str, float]:
    """The only comparable decision metric: capture at a stated false-decline budget."""
    threshold = threshold_at_false_decline(rows, target_rate)
    return {"target_false_decline_rate": target_rate, **confusion(rows, threshold)}


def write_bundle(
    path: str | Path,
    *,
    dataset: dict[str, Any],
    config: dict[str, Any],
    metrics: dict[str, Any],
    notes: str = "",
) -> Path:
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    for name, payload in (("dataset.json", dataset), ("config.json", config), ("metrics.json", metrics)):
        (target / name).write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    (target / "notes.md").write_text(notes.rstrip() + "\n" if notes else "")
    return target


BUNDLE_FILES = ("dataset.json", "config.json", "metrics.json")


def load_bundle(path: str | Path) -> dict[str, Any]:
    target = Path(path)
    missing = [name for name in BUNDLE_FILES if not (target / name).exists()]
    if missing:
        raise BundleError(f"{target}: bundle is incomplete, missing {', '.join(missing)}")
    bundle = {name.split(".")[0]: json.loads((target / name).read_text()) for name in BUNDLE_FILES}
    notes = target / "notes.md"
    bundle["notes"] = notes.read_text().strip() if notes.exists() else ""
    return bundle


def render_report(path: str | Path) -> str:
    """Regenerate the report from the bundle alone; no argument besides the directory."""
    bundle = load_bundle(path)
    metrics = bundle["metrics"]
    config = bundle["config"]
    lines = [
        f"# Run report — {config.get('run', 'unnamed run')}",
        "",
        f"Dataset: `{bundle['dataset'].get('id', '?')}` "
        f"sha256 `{str(bundle['dataset'].get('sha256', '?'))[:16]}…`",
        "",
        "| metric | value |",
        "|---|---|",
    ]
    for key in sorted(metrics):
        value = metrics[key]
        lines.append(f"| {key} | {value:.6g} |" if isinstance(value, float) else f"| {key} | {value} |")
    if bundle["notes"]:
        lines += ["", "## Notes", "", bundle["notes"]]
    lines += ["", "_Regenerated from `dataset.json`, `config.json`, `metrics.json` and `notes.md`._"]
    return "\n".join(lines) + "\n"
