# Chapter 10 · Cost curves, elasticity, half-life

> **Status**: written. Numbers come from `labs/lab08-attack-surface/report.md` (D4) and
> `labs/lab09-drift/report.md` (D2).

## The question it answers

How does "it costs an attacker money to get around us" become a number that can go in a report?

Three numbers, each with a stated capability behind it: what evasion **costs**, how fast that cost
**changes** when the attacker spends more, and how long the policy **lasts** before drift eats it.

## Cost units, and why one scalar is a plotting device

Every method has a natural unit. Waiting six months is measured in months. A paid mailbox is measured
in money. Splitting a burst across more accounts is measured in throughput surrendered. Hiring someone
to run the operation is measured in labour hours.

Blending them into a single number is *allowed*, under one condition: the weights are printed beside the
number, and the reader is told what they were. The repository uses one attacker-credit = one
USD-equivalent of attacker spend. That is an assumption, not a measurement, and it is the assumption the
whole attack-surface result rests on.

What survives changing the weights is the **class** a method belongs to:

| class | price | what it costs in its own unit |
|---|---|---|
| behaviour-shaping | 0.15 | a script line |
| identity-inventory | 0.60 | a second mailbox, kept clean |
| instrument-quality | 6.00 | a paid mailbox or a real SIM |
| geo-address | 12.00 | an address that is not crowded with other applicants |
| account-ageing | 18.00 | six months of bank history |
| volume-spreading | 24.00 | more accounts to carry the same volume |

Doubling the behaviour price changes nothing about the finding. Moving "season the bank account" into
the 0.15 class would change everything, and it is not credible: the cost is six months, and six months
is six months.

## EC@50%, reported as a curve

`EC@p` is the price at which *p* of the flagged population can get under the threshold by a bounded
modification. EC@50% is the headline, and on its own it is a slogan — it says where the median attacker
breaks even and hides everything else about the distribution.

So the curve is the deliverable, at eight budgets and in two regimes:

| detector | regime | 0.15 | 0.50 | 1.00 | 2.00 | 5.00 | 50.00 | EC@50% |
|---|---|---|---|---|---|---|---|---|
| attackable-only | boundary | 46% | 70% | 100% | 100% | 100% | 100% | 0.50 |
| attackable-only | margin | 0% | 0% | 99% | 100% | 100% | 100% | 1.00 |
| with-immovable | boundary | 58% | 74% | 100% | 100% | 100% | 100% | 0.15 |
| with-immovable | margin | 0% | 0% | 75% | 85% | 85% | 99% | 1.00 |

Read the columns, not the last one. Two facts sit in this table that the EC@50% column alone would hide:

1. **Every flagged fraud has an evasion under one credit.** The curve reaches 100% for both detectors at
   a 1% false-positive budget. Not most — all.
2. **The two regimes disagree about which detector is better.** At the boundary, `with-immovable` is
   *cheaper* to evade (0.15 against 0.50). In the margin regime it is harder. Anyone quoting the
   boundary column alone concludes the opposite of the truth.

The reason is that the boundary cost is a property of the **threshold**, not of the features: a higher
threshold catches frauds deeper into the fraud distribution, and some of those sit closer to the line.
The margin regime — score below *half* the threshold — asks the question an attacker actually asks,
because a boundary-hugging evasion is one refit away from being caught again.

## Cost elasticity

Elasticity is the slope of the curve: how much more success an extra credit buys. Steep means the
attacker is getting little for its money and the control has some grip. Flat means the price is
irrelevant because the fight is against something else.

In this run the curve is flat at the bottom and vertical at the top: 46% of flagged frauds evade for
0.15, and the last 2% need fifty credits or never get there at all. That shape is the signature of a
detector whose discrimination rests on fields anyone can edit, with a small immovable residue holding
the top of the curve down. A detector with a single expensive dependency would produce a step, not this.

Elasticity is worth computing because it survives a change of price book, and it is worth distrusting
because it is a derivative of a curve whose x-axis is an assumption.

## Half-life

The half-life question is: how many periods until the loss reduction falls to half of its peak, under
drift replay? The design in `04` says it is derived from a replayed cohort series, and that two
evaluation periods cannot resolve it.

The measurement here had 24 quarters and still could not resolve it, which is the more interesting
lesson. KS by version against the cohort it scores:

| version | first | +2 | +6 | +11 | +16 | 2nd last | last |
|---|---|---|---|---|---|---|---|
| 2013Q1 | 0.259 | 0.266 | 0.298 | 0.322 | 0.263 | 0.237 (2018Q3) | **0.081** (2018Q4) |
| 2014Q1 | 0.271 | 0.304 | 0.330 | 0.247 | 0.284 | 0.243 | **0.099** |
| 2015Q1 | 0.321 | 0.340 | 0.251 | 0.276 | — | 0.265 | **0.088** |

Every version is flat or rising for twenty quarters and then falls off a cliff in the final cohort. The
"half-life" is a median of 19 quarters — and it is entirely that one cohort:

- with every cohort, all three versions halve (at +23, +19, +15 quarters);
- with the final cohort removed, **none of them halve at all**, in any window up to 22 quarters.

The final cohort is 2018Q4, and only **3.9%** of its loans have resolved. The loans that have resolved
are the early charge-offs and the quick payoffs — the fastest-resolving 3.9%, not a sample of the
quarter. Its KS of 0.08 measures discrimination against a selected tail, not a population.

This is the same artefact that `07` found in the vintage table, where a 2.4% bad rate for 2018Q4 looked
like a policy success until `matured_share` was printed beside it. Drift and censoring are the same
disease with different symptoms.

### The fit will lie if you let it

The exponential is the wrong model here and the data says so. For the 2013Q1 version the series halves at
+23 quarters; an exponential through the same points implies a half-life of **40.4 quarters with R²
0.18**. Report the parameter and you have made a forty-quarter claim on an eighteen-percent fit. Report
nothing and you throw away a real observation.

So the run reports the **crossing as measured**, keeps the fitted parameter beside it, and marks the
shape as not exponential. Three of three measurable versions carry that mark. The rule generalises:

> Report the crossing the series shows. Quote a fitted decay constant only when the fit is good enough
> that the shape is not doing the work.

### The version that could not be fitted

2012Q1 is refused. Its fit returns an all-zero coefficient vector — the normal equations are singular on
that window — and an all-zero scorecard predicts a constant 0.5, which comes out as **KS exactly 0.00
and Brier exactly 0.25**. A perfectly plausible "this model never worked" series. The run skips the
version and names the reason instead of plotting the zeros.

That failure mode is worth memorising: a degenerate model does not raise, it produces the worst metric
and a flat line. Any pipeline that averages over versions would have folded those zeros into a median.

## Anti-metrics

Four things that look like the above and are not:

1. **A robustness score.** A single number that says how safe the system is. It cannot exist, because the
   claim always depends on a set of perturbations, and the set is always incomplete. What replaces it is
   a curve with a stated capability — and a sentence saying the curve is not a robustness claim.
2. **An adversarial AUC.** Below 0.5 means the attacker won; above 0.5 means the defender did. Neither
   is a policy statement, and both invite quoting a direction of movement as a level of safety.
3. **One method's success rate standing in for the family.** "Credential stuffing is blocked 94% of the
   time" is a fact about one method. The registry exists because the family is what matters.
4. **A perturbation with no price.** If moving a field by three standard deviations cannot be paid for by
   anyone, it is a fact about the model's geometry and not about the system. Cost, or it does not count.

## The test for the chapter

You should be able to defend the sentence "this policy is harder to bypass but decays faster", and say
which numbers are behind it. In this repository that sentence is **half true and half unsupported**:
harder to bypass *comfortably* (75% against 99% at one credit) is measured on D4, and "decays faster" is
not measured at all, because no version's half-life is identified on D2.

If you cannot say which half is which, the sentence is a slogan with two tables under it.
