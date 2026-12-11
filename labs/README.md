# labs/ — nine labs, three of which need no dataset

A lab is not there to prove the code runs. It is there to make an abstraction touchable: what as-of
means, what a failed replay looks like, why a dataset manifest can refuse an experiment, and what a
review queue with real reasons in it looks like.

**Labs 01–03 run without downloading anything**, on the standard library alone. That is deliberate: a
lab that needs network access, credentials and 2 GB of data fails on the reader's first attempt, and
then gets skipped. **Lab 04 is the exception** and says so at its own door — a queue with no queue in
it would teach nothing.

| Lab | Chapters | What it runs |
|---|---|---|
| `lab01-manifest-and-fetch` | 12, section five | reads the manifest, re-checks each sha256; explains the structure when no data is present |
| `lab02-point-in-time` | 7 and 12, section two | asks one question at four instants, and shows why a past answer does not change |
| `lab03-replay` | 12, section three | replays three decisions cleanly, then back-dates one observation and watches replay fail |
| `lab04-discovery` | 8 | ranks 5.08 million transfers into a review queue; `report.md` holds the measured result |
| `lab05-case-summary` | 8 and 12 | writes a case summary, runs the three gates over it, then tries to sneak a bad one past |
| `lab06-batch-admission` | 7 | builds as-of features over 2.26 million applications, fits a scorecard, and reports calibration, PSI and vintages; `report.md` holds the measured result |
| `lab07-inflight` | 6 | replays 284,807 transactions through a three-layer funnel, measures latency and replay, injects three faults, and reproduces the lookup defect it found; `report.md` holds the measured result |
| `lab08-attack-surface` | 9 | prices 13 evasion methods against two detectors on 1,000,000 applications and reports what an attacker pays, by budget; `report.md` holds the measured result |
| `lab09-drift` | 10 | replays four scorecard versions over 24 quarters, estimates a half-life per version, and removes the final cohort to show that the number was that cohort; `report.md` holds the measured result |

```bash
python3 labs/lab01-manifest-and-fetch/run.py
python3 labs/lab02-point-in-time/run.py
python3 labs/lab03-replay/run.py
python3 labs/lab04-discovery/run.py      # needs: python3 scripts/fetch_datasets.py d1
python3 labs/lab05-case-summary/run.py   # needs the same
python3 labs/lab06-batch-admission/run.py  # needs: python3 scripts/fetch_datasets.py d2
python3 labs/lab07-inflight/run.py        # needs: python3 scripts/fetch_datasets.py d3
python3 labs/lab08-attack-surface/run.py  # needs: d4, then unzip Base.csv
python3 labs/lab09-drift/run.py           # needs: python3 scripts/fetch_datasets.py d2
```
