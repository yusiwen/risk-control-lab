# Lab 04 · Build a review queue from a real ledger

**The question**: a reviewer can clear forty cases a day. Out of half a million accounts, which forty?

Unlike labs 01–03 this one needs the data:

```bash
python3 scripts/fetch_datasets.py d1          # ~510 MB, anonymous
python3 labs/lab04-discovery/run.py           # 200k-row smoke run, about a second
python3 -m review --dataset d1                # all 5.08 million transfers, about 15 seconds
```

The smoke run is for seeing the shape; the numbers in `report.md` come from the full file.

## What to look at

1. **The reasons column.** Every row in `queue.csv` carries the sentence that put it there. If a
   case cannot explain itself, it is not a case, it is a score.
2. **`novel`.** A case surfaced only by graph signals and by no rule is the interesting one: the
   rules are what an opponent already knows.
3. **The baselines in `metrics.json`.** `precision_at_100` on its own is unanswerable. Next to
   `baseline_random_precision_at_100` (the floor) and `baseline_amount_precision_at_100` (the
   wrong answer a practitioner reaches for first) it becomes a result.

## What it does not do

It does not measure whether a reviewer would agree, because there is no reviewer. It does not
measure the miss rate, which needs a second look at cases that were never worked. And the labels
are generous — an account counts as positive if it appears on *either* side of a laundering
transfer, so the figure is "touched a laundering transfer", not "is a mule".
