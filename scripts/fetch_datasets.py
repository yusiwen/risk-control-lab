#!/usr/bin/env python3
"""Fetch the vetted datasets into data/ and record them in data/manifest.json.

Design rules from 06-datasets.md, enforced here rather than documented only:
  * bytes never enter git; the manifest always does
  * every fetch records sha256, byte size, retrieval time, row count and columns
  * an experiment must be able to refuse data without a manifest entry

All four datasets download anonymously as probed on 2026-12-10, including the Kaggle
one: /api/v1/datasets/download/... answers 302 to a signed storage URL and serves byte
ranges without a token. Credentials are therefore optional and only used as a fallback
if that endpoint starts returning 401 or 403.

Fallback credentials, if ever needed:
  KAGGLE_USERNAME / KAGGLE_KEY
  ~/.kaggle/kaggle.json   {"username": "...", "key": "..."}   (chmod 600)

Usage:
  python3 scripts/fetch_datasets.py --check
  python3 scripts/fetch_datasets.py --list
  python3 scripts/fetch_datasets.py d3
  python3 scripts/fetch_datasets.py all

No third-party packages: the Kaggle CLI fails to import on this host's Python 3.14
(it imports `six`, which it no longer declares), and the endpoint it wraps is two lines
of urllib.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MANIFEST = DATA / "manifest.json"
UA = "Mozilla/5.0 (X11; Linux x86_64) risk-control-lab-fetch/1"

# --------------------------------------------------------------------------
# registry. URLs, sizes and licences were probed on 2026-12-10; see 06-datasets.md.
# --------------------------------------------------------------------------
DATASETS = {
    "d1": {
        "name": "IBM AMLworld HI-Small",
        "licence": "cdla-sharing-1.0 (per the mirror's dataset record)",
        "note": "transactions carry Is Laundering; the accounts file has no label column",
        "files": [
            ("https://huggingface.co/datasets/OsamaMIT/IBM-AML-HI-Small/resolve/main/HI-Small_Trans.csv", "HI-Small_Trans.csv"),
            ("https://huggingface.co/datasets/OsamaMIT/IBM-AML-HI-Small/resolve/main/HI-Small_accounts.csv", "HI-Small_accounts.csv"),
            ("https://huggingface.co/datasets/OsamaMIT/IBM-AML-HI-Small/resolve/main/HI-Small_Patterns.txt", "HI-Small_Patterns.txt"),
        ],
    },
    "d2": {
        "name": "Lending Club accepted loans 2007-2018Q4",
        "licence": "cc0-1.0 as declared by the mirror; upstream terms not asserted",
        "note": "accepted loans only, so reject inference can be implemented but not validated",
        "files": [
            ("https://huggingface.co/datasets/codesignal/lending-club-loan-accepted/resolve/main/accepted_2007_to_2018Q4.csv", "accepted_2007_to_2018Q4.csv"),
        ],
    },
    "d3": {
        "name": "ULB credit card fraud (OpenML 1597)",
        "licence": "Public (OpenML record)",
        "note": "latency baseline only; anonymised components cannot host a cost function",
        "files": [
            ("https://openml.org/data/v1/download/1673544/creditcard.arff", "creditcard.arff"),
        ],
    },
    "d4": {
        "name": "Bank Account Fraud suite (NeurIPS 2022)",
        "licence": "CC BY-NC-SA 4.0 (Kaggle dataset metadata)",
        "note": "semantic features with stated domains; adversarial and drift substrate for POC-1",
        "files": [
            ("https://www.kaggle.com/api/v1/datasets/download/sgpjesus/bank-account-fraud-dataset-neurips-2022", "baf-suite.zip"),
        ],
    },
}


# --------------------------------------------------------------------------
# credentials (fallback only)
# --------------------------------------------------------------------------
def credentials() -> tuple[str, str] | None:
    user, key = os.environ.get("KAGGLE_USERNAME"), os.environ.get("KAGGLE_KEY")
    if user and key:
        return user, key
    cfg = Path(os.environ.get("KAGGLE_CONFIG_DIR", Path.home() / ".kaggle")) / "kaggle.json"
    if not cfg.exists():
        return None
    try:
        d = json.loads(cfg.read_text())
    except Exception:
        return None
    if d.get("username") and d.get("key"):
        return d["username"], d["key"]
    return None


def check() -> int:
    cfg = Path(os.environ.get("KAGGLE_CONFIG_DIR", Path.home() / ".kaggle")) / "kaggle.json"
    print(f"kaggle.json        : {cfg}  exists={cfg.exists()}")
    if cfg.exists():
        mode = oct(cfg.stat().st_mode & 0o777)
        print(f"permissions        : {mode}  (should be 0o600)")
        if cfg.stat().st_mode & 0o077:
            print("  WARNING: group/other can read this file; run chmod 600")
    creds = credentials()
    print(f"credentials present: {bool(creds)}")
    if creds:
        print(f"username           : {creds[0]}   key: present, not printed")
    print("credentials needed : no — all four datasets fetched anonymously on 2026-12-10")
    print("                     they are kept as a fallback if D4 starts returning 401/403")
    print(f"data dir           : {DATA}")
    return 0


# --------------------------------------------------------------------------
# download and record
# --------------------------------------------------------------------------
def download(url: str, dest: Path) -> tuple[str, int]:
    """Stream to disk, returning (sha256, bytes).  No partial file survives a failure."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    h, n, started = hashlib.sha256(), 0, time.time()

    def open_stream(auth: bool):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        if auth:
            creds = credentials()
            if not creds:
                raise SystemExit("server demanded a token and none is configured; run --check")
            token = base64.b64encode(f"{creds[0]}:{creds[1]}".encode()).decode()
            req.add_header("Authorization", f"Basic {token}")
        return urllib.request.urlopen(req, timeout=120)

    try:
        try:
            resp = open_stream(auth=False)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                print(f"    anonymous refused ({e.code}), retrying with a token")
                resp = open_stream(auth=True)
            else:
                raise
        with resp, tmp.open("wb") as f:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                n += len(chunk)
                if n % (64 << 20) < (1 << 20):
                    mb = n / (1 << 20)
                    print(f"\r    {mb:,.1f} MB   {mb / max(time.time() - started, 1e-6):,.1f} MB/s", end="", flush=True)
        print()
        tmp.replace(dest)
    except urllib.error.HTTPError as e:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"HTTP {e.code} for {url}")
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return h.hexdigest(), n


def profile(path: Path) -> dict:
    """Rows and columns, from the file itself rather than from a claim.

    Counted per format because a single counter gets the header wrong in one of them:
    an ARFF header arrives as @attribute lines, so the first data line is data, while a
    CSV's first line is the header and is not.
    """
    info: dict = {"path": str(path.relative_to(ROOT)), "bytes": path.stat().st_size}
    suffix = path.suffix.lower()
    if suffix in {".csv", ".arff", ".txt"}:
        rows, columns, in_data = 0, [], suffix != ".arff"
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.rstrip("\r\n")
                if not s.strip():
                    continue
                if not in_data:
                    low = s.strip().lower()
                    if low.startswith("@attribute"):
                        columns.append(s.split()[1])
                    elif low.startswith("@data"):
                        in_data = True
                    continue
                if suffix == ".csv" and not columns:
                    columns = s.split(",")
                    continue
                if s.startswith("%"):
                    continue
                rows += 1
        info["rows"] = rows
        if columns:
            info["columns"] = columns
            info["column_count"] = len(columns)
    elif suffix == ".zip":
        with zipfile.ZipFile(path) as z:
            info["members"] = [
                {"name": i.filename, "bytes": i.file_size}
                for i in sorted(z.infolist(), key=lambda i: i.filename)
            ]
    return info


def run(key: str) -> None:
    spec = DATASETS[key]
    out = DATA / key
    out.mkdir(parents=True, exist_ok=True)
    entries = []
    for url, fname in spec["files"]:
        dest = out / fname
        print(f"[{key}] {fname}")
        if dest.exists():
            print("    present, re-hashing")
            h = hashlib.sha256()
            with dest.open("rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            sha = h.hexdigest()
        else:
            sha, _ = download(url, dest)
        entries.append({
            "url": url,
            **profile(dest),
            "sha256": sha,
            "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        })

    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    manifest[key] = {
        "name": spec["name"],
        "licence": spec["licence"],
        "note": spec["note"],
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "files": entries,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"[{key}] recorded in {MANIFEST.relative_to(ROOT)}")
    for e in entries:
        extra = f"rows={e['rows']:,} cols={e.get('column_count')}" if "rows" in e else f"members={len(e.get('members', []))}"
        print(f"    {e['path']}  {e['bytes']:,} B  {extra}  sha256={e['sha256'][:16]}...")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset", nargs="?", choices=sorted(DATASETS) + ["all"])
    ap.add_argument("--check", action="store_true", help="report credential state without printing the key")
    ap.add_argument("--list", action="store_true", help="list the registry")
    args = ap.parse_args()

    if args.check:
        return check()
    if args.list or not args.dataset:
        for k, v in DATASETS.items():
            print(f"{k}  {v['name']:<45} {v['licence']}")
        return 0
    for k in (sorted(DATASETS) if args.dataset == "all" else [args.dataset]):
        run(k)
    return 0


if __name__ == "__main__":
    sys.exit(main())
