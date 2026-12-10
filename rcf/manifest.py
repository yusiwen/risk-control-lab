"""The dataset manifest: what was fetched, from where, with which hash.

`scripts/fetch_datasets.py` writes it; everything downstream refuses data without an entry.
The point is that reproducibility attaches to the hash rather than to the download script: a
mirror can move and a licence page can change, but a run whose manifest entry is recorded can
still be reproduced from the bytes it names.

Paths inside the manifest are repository-relative (`data/d1/HI-Small_Trans.csv`), which is
what lets the same manifest describe a machine where `data/` lives elsewhere.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

__all__ = ["DATA", "ManifestError", "manifest_path", "load", "require", "verify", "summary"]


class ManifestError(RuntimeError):
    """Missing manifest, missing dataset, or a manifest that no longer matches the bytes."""


DATA = Path(__file__).resolve().parents[1] / "data"


def manifest_path(path: str | Path | None = None) -> Path:
    if path:
        return Path(path)
    override = os.environ.get("RCF_MANIFEST")
    return Path(override) if override else DATA / "manifest.json"


def load(path: str | Path | None = None) -> dict[str, Any]:
    target = manifest_path(path)
    if not target.exists():
        raise ManifestError(
            f"no manifest at {target}\n"
            "  fetch a dataset first: python3 scripts/fetch_datasets.py d1"
        )
    return json.loads(target.read_text())


def require(dataset_id: str, path: str | Path | None = None) -> dict[str, Any]:
    """The gate an experiment passes before it may touch a dataset."""
    manifest = load(path)
    if dataset_id not in manifest:
        known = ", ".join(sorted(manifest)) or "none"
        raise ManifestError(f"{dataset_id!r} is not in the manifest (recorded: {known})")
    return manifest[dataset_id]


def verify(root: str | Path | None = None, manifest: dict[str, Any] | None = None) -> list[str]:
    """Recompute every hash. Returns the problems; an empty list is the only pass."""
    base = Path(root) if root else DATA.parent
    entries = manifest if manifest is not None else load()
    problems: list[str] = []
    for dataset_id, entry in sorted(entries.items()):
        for record in entry.get("files", []):
            relative = record["path"]
            target = base / relative
            if not target.exists():
                problems.append(f"{dataset_id}: {relative} is missing")
                continue
            size = target.stat().st_size
            if size != record["bytes"]:
                problems.append(f"{dataset_id}: {relative} is {size} bytes, manifest says {record['bytes']}")
                continue
            digest = hashlib.sha256()
            with target.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1 << 20), b""):
                    digest.update(chunk)
            if digest.hexdigest() != record["sha256"]:
                problems.append(f"{dataset_id}: {relative} does not match its recorded sha256")
    return problems


def summary(manifest: dict[str, Any] | None = None) -> str:
    entries = manifest if manifest is not None else load()
    lines = [f"{'id':<4} {'files':>5} {'bytes':>14}  licence", "-" * 72]
    for dataset_id, entry in sorted(entries.items()):
        files = entry.get("files", [])
        total = sum(f.get("bytes", 0) for f in files)
        lines.append(f"{dataset_id:<4} {len(files):>5} {total:>14,}  {entry.get('licence', '?')}")
    return "\n".join(lines)
