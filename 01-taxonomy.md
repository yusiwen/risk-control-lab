# 01 — What actually varies between risk-control systems

**Claim: the industry label ("credit", "fraud", "AML") does not predict the architecture. Four other
variables do, and two systems sharing a domain label can share no design at all.**

The four:

| variable | values | what it fixes |
|---|---|---|
| label availability and delay | instant, days, months, never | whether supervised learning is possible at all, and what the cold start looks like |
| decision latency | milliseconds, sub-second, minutes, batch (T+1) | the ceiling on the technology stack: feature store, model complexity, whether an LLM can appear in the path |
| opponent | passive (default, wear) or active (fraud, arbitrage, evasion) | iteration cadence, monitoring definition, whether online learning is needed |
| explanation regime | regulator demands a reason, audit demands reproducibility, none | the model family: scorecard and rules versus a black box |

A credit-admission system with monthly labels and a regulatory reason requirement, and a
transaction-fraud system with millisecond deadlines and an active opponent, are both "risk control" and
share nothing but a vocabulary.

## By domain: six archetypes

| archetype | label shape | latency | governing tension | dominant technique |
|---|---|---|---|---|
| credit risk (limits, pricing) | sparse, 6–12 month outcome window, rejected population missing | batch or minutes | sample bias and population drift | scorecard, WOE/IV, GBDT ensemble, cutoff and limit policy |
| transaction and account fraud | extremely sparse (often a few basis points), late and incomplete (chargeback, complaint) | milliseconds | the opponent adapts; a false decline costs revenue directly | rule funnel, lists, device signals, sequence models, graph features |
| AML and sanctions screening | the list is certain, suspicion is not | minutes to hours, plus T+1 sweep | false-positive volume versus human review capacity | rules, name matching, graph, case management; AI mostly ranks and summarises |
| market and liquidity risk | continuous and backtestable | near-real-time to end of day | the definition is regulatory, not predictive | metric engine, limit checking, VaR, stress test, backtesting |
| compliance and internal control | event-shaped, visible after the fact | after the fact | explainability and the audit trail are constraints | rules engine, permission model, audit log, process state machine |
| physical and quality risk (plant, process) | sensor and image labels, experiments possible | seconds to minutes | a false alarm means stopping the line, so trust must be causal | time-series anomaly detection, mechanistic models, defect detection, SPC |

The sharp distinction: the first two want **prediction**, the third wants **ranking plus
explanation**, the fourth wants **arithmetic**, the fifth and sixth want **judgement plus a record**.
Building one model service for all of them is the most common architecture error.

## By decision point: three separate systems, not three pages

Pre-decision (admission, credit granting, approval), in-decision (blocking, limits, step-up
authentication) and post-decision (audit, investigation, recovery) differ in input, stack and
constraint:

| point | input | shape | design focus |
|---|---|---|---|
| pre | application, external data, history | batch or near-real-time scoring, policy tables | reviewable policy, rollback, A/B; the cut-off is owned jointly by business and risk |
| in | real-time event stream | low-latency decision service, feature store, rules plus model | the latency budget is a hard constraint; the degradation path is designed, not improvised |
| post | full transaction log, relationship graph | graph analysis, sequence backtracking, review workbench | value is discovering new methods and producing labels |

Without the post layer, the in layer has no maintenance path within a quarter: **labels are only
produced after the fact.**

## By decision paradigm: seven engines and their limits

| paradigm | fits | fails when |
|---|---|---|
| rule and policy tables | cold start, regulated definitions, hard constraints | past a few hundred rules they conflict, and coverage and maintenance cost move together |
| scorecard (logistic regression plus WOE) | credit admission, where explanation and stability are required | weak on interactions, slow against new methods |
| supervised GBDT | the default for tabular data | entirely dependent on feature engineering and label quality |
| unsupervised anomaly detection | cold start, novel methods | output has no absolute threshold; needs a human-review feedback loop to close |
| graph and relational inference | fraud rings, guarantee circles, shell companies | construction and update cost, staleness |
| behavioural sequence models | account takeover, promotion abuse, operation sequences | needs event-level telemetry; weak explanation |
| operations research and policy search | limit allocation, pricing, policy portfolios | assumes the loss function is quantifiable, which in risk it frequently is not |

Real systems are always a funnel of rules, model scores, lists and graph signal together. **No single
paradigm stands alone**, and the plan in `07` therefore treats "funnel plus one learned scorer" as the
unit of work rather than "the model".

## Consequence for this repository

`02`, `03` and `04` describe three of these archetypes — the millisecond adversary, the batch
admission and the post-hoc review — because they sit at three different values of the latency and
label-delay variables. That is the axis the shared base is tested against; the domain labels are only
how a reader recognises them.
