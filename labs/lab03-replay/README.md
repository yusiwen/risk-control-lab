# Lab 03 · What a failed replay looks like

**The question**: why is "can it be replayed" the first test of a risk-control system?

`run.py` walks through three steps:

1. Make three decisions, write them to the log, replay once — all identical.
2. Replay again — still identical. That is reproducibility.
3. **Back-date one observation** into the feature store, with a timestamp below the decision instant, and
   replay — the log and the recomputation now disagree.

The third step is the important one. It shows that replay is not checking whether the code is correct; it
is checking whether **the data has been quietly rewritten**. Late observations happen every day in a real
system, and they cost every decision in the affected window its explanation at once.

**What to take away**: replay fails for exactly three reasons — the policy version changed, late data was
back-dated, or the decision was never reproducible. The third is why a large language model does not
belong on the decision path.
