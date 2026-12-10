# Lab 02 · One question, asked three times

**The question**: what exactly does as-of guarantee?

`run.py` builds a small feature store, writes three observations, then asks the same set of questions at
four instants:

1. Before the first observation, what should the answer be? (Not `0`, not `None` — `MISSING`.)
2. Between two observations, which one applies?
3. After the second observation is written, **does the first question's answer change?** (No. That is the
   whole point.)

Finally it compares the offline and online implementations: they must agree, or you have an
online/offline skew.

**What to take away**: `MISSING` and `None` are different facts. Merging "the value is zero" with "we never
observed this" lets a default value become a silent policy change.
