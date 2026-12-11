# Lab 08 · Pricing the attack surface

**The question**: for the frauds this detector catches, what does it cost to get under the threshold —
and does adding a feature the applicant cannot edit change the price?

```bash
python3 scripts/fetch_datasets.py d4                 # 558 MB archive
unzip -o data/d4/baf-suite.zip Base.csv -d data/d4   # 213 MB
python3 labs/lab08-attack-surface/run.py             # about 15 s
```

## What it runs

1. **Two detectors, one difference.** Both are logistic models fitted on months 0–5 and evaluated on
   months 6–7, on the same rows. `attackable-only` sees only fields that appear in the attack registry;
   `with-immovable` adds a bureau score, a verified age and a verified income.
2. **A registry of 13 methods over 6 cost classes.** Each is a bounded modification plus a price in a
   declared unit. Fourteen fields are on a rejection list, each with the reason it cannot be priced.
3. **A budgeted evasion search.** For every flagged fraud, a greedy attacker applies the registered
   modification that lowers its score most among those it can still afford, and stops under the
   threshold, out of money, or out of useful moves.
4. **A curve, not a point.** The fraction evaded is reported at eight attacker budgets, in two regimes:
   *boundary* (score only has to fall below the threshold) and *margin* (below half the threshold, which
   is what an attacker does who expects the threshold to move).

## The unit

One **attacker-credit** is declared to be one USD-equivalent of attacker spend. The prices are
assumptions, and the report says which findings survive changing them. What does not depend on the
numbers is which class a method belongs to: a session flag costs a script line, an aged bank account
costs six months.

## What to look at

- `metrics.json` — the full curve for both detectors at all three false-positive budgets, plus the
  registry and the rejection list, so a reader can disagree with the prices rather than with the shape.
- The margin row rather than the boundary row when comparing the two detectors: the boundary cost is
  dominated by how far above the threshold the flagged population happens to sit, which is a property of
  the threshold, not of the features.

## What it cannot say

Nothing here is a robustness claim. The attacker is greedy, has no model of the detector, and can only
apply the thirteen registered actions once each. A real adversary adapts, and a real fraud operation has
costs this registry does not price — overhead, personnel, mule recruitment, the risk of losing accounts.
Every number is therefore a *lower bound on the attacker's cost*, which is an upper bound on the
deterrence this control provides. The report states this in every bundle rather than once in a footnote.
