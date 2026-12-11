# Lab 08 · measured result

One run on 2026-12-10 on `Base.csv` (1,000,000 rows, 31 fields, months 0–7). Reproduce with
`python3 -m attack`.

| | |
|---|---|
| dataset | D4 Base, sha256 `fb8d6d8b96…` (archive), 213,427,735 bytes extracted |
| split | fit months 0–5 (794,989 rows), evaluate months 6–7 |
| evaluation window | 205,011 rows (months 6-7), 2,878 frauds |
| registry | 13 methods, 6 cost classes, 14 fields rejected as unpricable |
| unit | 1 attacker-credit = 1 USD-equivalent of attacker spend, **assumed** |
| runtime | 15 s |

## The detectors

| false-positive budget | detector | AUC | threshold | flagged | frauds caught | recall | precision |
|---|---|---|---|---|---|---|---|
| 1.0% | attackable-only | 0.720 | 0.0543 | 2,196 | 175 | 6.1% | 7.97% |
| 1.0% | with-immovable | 0.780 | 0.0611 | 2,329 | 308 | 10.7% | 13.22% |
| 0.5% | attackable-only | 0.720 | 0.0589 | 1,121 | 111 | 3.9% | 9.90% |
| 0.5% | with-immovable | 0.780 | 0.0645 | 1,191 | 181 | 6.3% | 15.20% |
| 0.2% | attackable-only | 0.720 | 0.0632 | 458 | 54 | 1.9% | 11.79% |
| 0.2% | with-immovable | 0.780 | 0.0694 | 505 | 101 | 3.5% | 20.00% |

Precision of 8–20% at a 1.1% base rate is not a deployable detector and is not offered as one. It is a
detector whose boundary sits in a place where the question "what would it cost to move this row?" has
an answer.

## The curve, at the 1% false-positive budget

Fraction of the *flagged frauds* that get under the threshold at each attacker budget:

| detector | regime | 0.15 | 0.50 | 1.00 | 2.00 | 5.00 | 10.00 | 50.00 | EC@50% |
|---|---|---|---|---|---|---|---|---|---|
| attackable-only | boundary | 46% | 70% | **100%** | 100% | 100% | 100% | 100% | 0.50 |
| attackable-only | margin | 0% | 0% | **99%** | 100% | 100% | 100% | 100% | 1.00 |
| with-immovable | boundary | 58% | 74% | **100%** | 100% | 100% | 100% | 100% | 0.15 |
| with-immovable | margin | 0% | 0% | **75%** | 85% | 85% | 96% | **99%** | 1.00 |

Three things to read out of it.

**Every flagged fraud has an evasion under one credit.** Not most: all of them, for both detectors, at
every false-positive budget tested. The cheapest lever is behavioural — consolidate the device's
mailboxes (0.60), flip the session keep-alive (0.15) — and it is enough to cross a threshold that was
placed to catch exactly those rows. That is the number this milestone exists to produce, and it is
bleak in a specific, useful way: the control does not fail because the model is bad, it fails because
its decision boundary sits one cheap action away from the population it flags.

**Margin costs more, and it is the honest comparison.** An attacker who wants to land at half the
threshold — so that a refit or a threshold tweak does not catch them tomorrow — pays about one credit
rather than half of one, and with the immovable features a quarter of the population cannot reach the
margin even at two credits.

**What the immovable features bought.** Not the boundary: `with-immovable` is *cheaper* to evade at the
boundary (EC@50 0.15 against 0.50), because its higher threshold pulls in frauds that sit closer to the
line. What they bought is the ceiling — 99% reachable at 50 credits against 100%, and 75% at one credit
against 99%. And they bought detection: AUC 0.720 → 0.780, recall 6.1% → 10.7%, precision 8.0% → 13.2%
on identical rows.

So the no-regression table is not "the new model is harder to evade". It is: **the new model is harder
to evade *comfortably*, and better at catching fraud, and neither of those changes the fact that a
script buys a boundary evasion for fifteen cents.**

## The registry, and what could not be priced

13 methods over 6 classes:

| class | price | examples |
|---|---|---|
| behaviour-shaping | 0.15 | pad the session, keep the session alive, craft a matching name and email |
| identity-inventory | 0.60 | one mailbox per device, fewer DOB–email pairs |
| instrument-quality | 6.00 | a paid mailbox, a valid mobile |
| geo-address | 12.00 | a less crowded postcode |
| account-ageing | 18.00 | six months of bank history, a year at one address |
| volume-spreading | 24.00 | thin the 6-hour burst, spread the branch footprint |

Fourteen fields are rejected, each with a reason: `credit_risk_score` is bureau-computed,
`customer_age` is verified, `device_fraud_count` is **constant zero in this file** (so there is nothing
to move and nothing to test), `days_since_request` is a clock rather than an action, and
`intended_balcon_amount` is the amount the attacker *wants*, so treating it as free to move would model
a wish.

That rejection list is half the result. A registry that priced everything would produce a bigger attacker
and a worse analysis.

## Two defects the run found in its own method

**The same action cannot be bought twice.** The first version let the greedy search apply one method
repeatedly, which walked a categorical field one step at a time and reported three cheap actions where
an attacker performs one — 128 of the 175 frauds "evaded" by consolidating device mailboxes three times
over. Capping each method to a single application, and setting the step to span what one action achieves,
moved the margin curve from reaching 100% at two credits to 75%.

**A row that is already under the threshold is not an evasion.** The first version happily returned
zero-cost evasions for rows the detector had not flagged. That silently inflates every fraction on the
curve; the search now raises rather than counting it.

## What this run cannot say

Nothing here is a robustness claim. The attacker is greedy, has no model of the detector, applies each
of thirteen actions at most once, and faces a price book this repository invented. Real operations have
overhead, staff, mule recruitment and the cost of losing accounts. Every number is a *lower bound on the
attacker's cost* and therefore an upper bound on deterrence — and the bundle says so, because a curve
like this is exactly the artefact that gets quoted as if it proved safety.
