# Lab 04 · measured result

Everything below came out of one run on 2026-12-10. Reproduce with `python3 -m review --dataset d1`;
the run directory is named from the dataset hash and a hash of the parameters, so an identical
run lands in an identical path.

| | |
|---|---|
| dataset | D1, `HI-Small_Trans.csv`, sha256 `b19d39f515523373…`, 475,664,283 bytes |
| rows | 5,078,345 transfers over 18 days (2022-09-01 to 2022-09-18) |
| accounts | 515,080 |
| laundering transfers | 5,177 (0.10%) touching 6,357 accounts (1.23%) |
| load + index | 6.8 s + 5.8 s, single pass, standard library |
| candidates | 25,826 (rule 9,912, graph 22,538, overlap implied) |

## The queue actually ranks

| queue size | signals | sort by money | random |
|---|---|---|---|
| 100 | **0.470** | 0.090 | 0.0123 |
| 500 | **0.204** | 0.044 | 0.0123 |
| 2000 | **0.088** | 0.034 | 0.0123 |

Five times the money-ordering baseline at the top of the queue, thirty-eight times the base rate.
That is the number that matters, because a reviewer sees the top of the queue and nothing else.

Two readings worth keeping:

- **Recall is tiny** — 0.0074 at a queue of 100, out of 6,357 positive accounts. The queue is not a
  detector; it is a morning's work. Anyone quoting recall from a queue of a hundred is quoting a
  number they cannot act on.
- **Novel cases are not monotonic in rank**: 18% of the top 100 are graph-only, 3.6% of the top 500,
  31.5% of the top 2000. Graph-only cases cluster in the middle band — they are structurally
  interesting but rarely the biggest accounts, which is exactly what a money-ordering queue misses.

## Baselines, and what chapter 8 claims

`08-ranking-is-scarce` argues that ordering by impact is the characteristic mistake. On this data
that claim holds: 0.470 against 0.090 at the top of the queue. It is worth stating that the claim
was measured *here*, on this dataset, rather than asserted — and that a different dataset could
overturn it.

## What this run cannot say

The labels are generous (either side of a laundering transfer), there is no reviewer, and the miss
rate cannot be computed without a second pass over the cases nobody worked. Those three are printed
in the bundle's `notes.md` and in `metrics.json`, not in a footnote.
