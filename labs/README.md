# labs/ — three labs, none of which needs a dataset

A lab is not there to prove the code runs. It is there to make three abstractions touchable: what as-of
means, what a failed replay looks like, and why a dataset manifest can refuse an experiment.

**All three run without downloading anything**, on the standard library alone. That is deliberate: a lab
that needs network access, credentials and 2 GB of data fails on the reader's first attempt, and then
gets skipped.

| Lab | Chapters | What it runs |
|---|---|---|
| `lab01-manifest-and-fetch` | 12, section five | reads the manifest, re-checks each sha256; explains the structure when no data is present |
| `lab02-point-in-time` | 7 and 12, section two | asks one question at four instants, and shows why a past answer does not change |
| `lab03-replay` | 12, section three | replays three decisions cleanly, then back-dates one observation and watches replay fail |

```bash
python3 labs/lab01-manifest-and-fetch/run.py
python3 labs/lab02-point-in-time/run.py
python3 labs/lab03-replay/run.py
```
