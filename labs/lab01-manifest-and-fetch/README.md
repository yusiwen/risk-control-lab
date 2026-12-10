# Lab 01 · Why a manifest can refuse an experiment

**The question**: why does "reproducibility attaches to the hash, not to the download script" hold?

Run `run.py`. If `data/manifest.json` exists it lists every dataset's files, bytes, rows and licence, then
recomputes each sha256 against the manifest. If it does not exist, it prints what a manifest entry looks
like and the command that produces one.

**What to take away**: mirrors move, licence pages change, licence claims get revised. But while the
manifest exists, the run can still be reproduced from the bytes it names.
