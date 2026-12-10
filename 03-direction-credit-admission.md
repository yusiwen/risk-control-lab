# 03 — Direction B: the batch admission surface

The surface where latency is cheap and two other things are expensive: being wrong about the time
axis, and being unable to explain a decision a year later.

## Shape

Deadlines are seconds to minutes; throughput matters more than tail latency. Labels arrive six to
twelve months after the decision, which means the engineering budget goes into **point-in-time
correctness and governance**, not into model capacity.

## Layers

**Point-in-time is the whole game.** Every feature must answer "what was this value at the instant of
application". The implementation is feature versioning plus an as-of snapshot at decision time, not a
join against the latest table. Skipping this produces metrics that look excellent offline and a model
that performs differently in production, with the cause invisible until someone audits a single row.

**Model family, and why the split is deliberate:**

| model | role | reason |
|---|---|---|
| logistic regression with WOE/IV bins | primary score and the explanation surface | monotone, reviewable, every variable's direction is statable, acceptable to a regulator |
| GBDT | ranking and a stability cross-check | stronger discrimination; a large gap between the two is a signal to investigate, not a licence to take the higher number |
| calibration layer | score to probability of default | decisions and pricing need a probability, and an uncalibrated score cannot be used to compute expected loss |

**The decision is a strategy matrix, not a cut-off.** Risk grade crossed with customer value and
requested amount maps to {approve, reduce limit, reprice, manual review, decline}. The matrix is an
asset co-owned by business and risk: configuration, not code, with A/B capability and a version history.

**Limits are a separate optimisation.** Income-to-debt, behavioural score and portfolio concentration
(industry, region, single-name cap) stack into a constrained problem. Treating it as another
classification task loses the constraint layer entirely.

**Reject inference must be explicit.** Only approved applicants have outcomes, so the training set is
missing exactly the population the policy rejected. Without inference the model systematically
underestimates risk, and the bias grows as policy tightens.

## Where AI and LLMs sit

The hot path stays logistic regression plus GBDT. This is not conservatism: on tabular data the gain
from deep models is small, while the explanation cost is large and permanent.

Two investments beat model upgrades:

- **From "who defaults" to "does the intervention work".** Limit increases, repricing and collection
  policy are interventions; the question is who changes behaviour because of them. A pure predictor
  counts low-risk high-responders as profit from a policy that did nothing.
- **The policy frontier.** Plot expected loss against approval rate and let business pick a point on
  the boundary, instead of engineering choosing a threshold.

LLM positions, all off the decision path:

| use | constraint |
|---|---|
| extraction from unstructured material (statements, financials, business proofs, contracts) | every field carries an evidence pointer; unextractable fields emit `unknown` rather than a guess |
| external-information due diligence (litigation, adverse media, related entities) | each claim carries a link and a timestamp; a human confirms before it influences anything |
| decline reasons and customer communication | generated from the structured decision reason, never invented — this is a regulatory exposure |
| internal policy and definition Q&A | isolated knowledge base, answers cite the published definition |
| first draft of model documentation and variable descriptions | a person signs |

**Explicitly refused:** an LLM emitting a probability of default or a limit. Same four objections as
`02` — uncalibrated, non-reproducible, unauditable, and injectable. It may produce a qualitative red
flag for a human, or a feature for the GBDT; it may not enter a pricing formula.

## Metrics

KS and AUC for discrimination, PSI for stability, **calibration error** (predicted default rate against
realised, by score band), vintage curves (same-age delinquency compared across origination cohorts),
monotonicity of approval rate across risk grades, approval turnaround, manual-review share.

Calibration and vintage outrank AUC. A model with good ranking and bad calibration misprices every
loan and misstates the provision, and neither shows up in AUC.

## Failure modes

Feature leakage across the time axis, missing reject inference, definition drift (the regulatory
definition changed and the code did not), monitoring the model while the strategy matrix changes
underneath it, and model updates with no version record.

## What the POC can and cannot show

The public dataset supports as-of feature construction, scorecard plus GBDT, calibration, vintage
curves and a reject-inference comparison, because it carries an origination date and realised outcomes.
It cannot show regulatory acceptance, and it cannot show behaviour under a policy the data never
applied. See `06` for the source and `07` for the done bar.
