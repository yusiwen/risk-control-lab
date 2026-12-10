# Chapter 3 · Four variables that decide the architecture

An industry label does not predict an architecture. Two systems both called "anti-fraud" — one with a
forty-millisecond deadline and labels that return immediately, one offline and batch with labels that
arrive a year later — have no architecture in common.

Four variables do the predicting. This chapter states them, because every later design in this book hangs
off their values.

## Variable one: label availability and delay

| value | typical case | what it fixes |
|---|---|---|
| instant | content moderation, challenge outcomes | online learning is possible; conclusions today |
| days | transaction fraud (chargebacks, complaints) | iteration in weeks; rules must hold the line meanwhile |
| months | credit (a 6–12 month outcome window) | iteration in quarters; calibration and version governance dominate the model |
| never | parts of compliance adjudication | anomaly detection plus review; supervised learning is not on the table |

This is the hardest constraint of the four. No labels, no supervised learning; a month of label delay
means the model can only be iterated monthly. Anyone claiming "we run a real-time anti-fraud model" should
be asked one question: is the thing that comes back in real time actually a label?

## Variable two: decision latency

| value | budget | ceiling on the stack |
|---|---|---|
| milliseconds | P99 100 ms end to end, 30–50 ms for the decision | point lookups and light models only; cross-service aggregation and LLMs are out before the discussion starts |
| seconds | 1–10 s | multiple service calls, graph queries |
| minutes | queueable | a heavy model is affordable |
| batch | T+1 or on demand | full recomputation, backtesting |

Faster is not better; faster is more expensive. It is written down on the first day because it cannot be
changed later: a feature store designed for batch cannot be back-filled into a point-lookup path.

## Variable three: does the opponent adapt

- **Passive** — default, wear, process drift. The distribution moves; nobody is tuning against your policy.
- **Active** — fraud, cash-out, promotion abuse, adversarial cheating. Every policy you ship is a
  question the opponent answers.

An active opponent brings two extra requirements: iteration measured in weeks, and monitoring that
includes the evidence of bypass. The second is the one usually missing — loss is a weeks-late metric,
while "block rate dropped and challenge pass rate rose" is a same-day one.

## Variable four: how mandatory explanation is

| value | example | model family |
|---|---|---|
| a regulator requires a per-case reason | credit declines, insurance pricing | scorecard, rules, or a constrained interpretable model |
| internal audit requires traceability | payment risk | feature-level attribution is enough; a black box is allowed but costs |
| none | internal experiments, offline exploration | whatever works |

This one is treated as a soft requirement until the first regulatory review. It fixes more than the model:
it fixes the granularity of the decision log. To answer "which rule", the log has to store the rule
version; to answer "what was this feature's contribution", it has to store the feature snapshot.

## Reading the four together

What the four fix is not "which algorithm", but **what is impossible**:

- milliseconds plus an active opponent → an LLM cannot be on the decision path;
- months of label delay plus a regulatory reason → deep models bring little and cost a lot;
- no labels plus an expensive false alarm → ranking and human review, never automated disposition.

The next chapter lands these four variables on six concrete systems.
