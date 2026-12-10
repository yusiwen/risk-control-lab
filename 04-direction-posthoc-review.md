# 04 — Direction C: the post-hoc review surface

The surface whose output is not a score but a **case**, and whose consumer is a person with a fixed
daily capacity. It also carries the function the other two depend on: this is where labels are made.

## Shape

No latency constraint worth the name; a coverage constraint and a capacity constraint instead. The
arithmetic that governs design: reviewing ten thousand suspicious items and reviewing ten produce the
same output if the reviewer can only clear forty a day. **Ranking, not discovery, is the scarce
resource.**

## Layers

**Discovery, four methods used together:**

| method | strong at | limited by |
|---|---|---|
| retroactive rule sweep | evaluating a new rule against the whole history immediately | only finds methods already imagined |
| unsupervised anomaly | cold start, novel methods | no absolute threshold; a human must adjudicate |
| graph mining | rings, circular flows, guarantee circles, connected subgraphs | construction and refresh cost; needs correct entity resolution |
| sequence patterns | fast-in fast-out, layering, small-value probing | depends on event-level telemetry quality |

**Ranking is the core engineering.** A ranking function over risk score, novelty, monetary impact and
proximity to a known ring. The characteristic failure is impact dominance: a small-value case using a
method nobody has seen before never reaches the top of the queue, and that is precisely the case worth
reading.

**The workbench decides throughput.** One card should carry the entity and its graph, the timeline,
the key transactions, the rule or model reason, similar historical cases and the available actions.
Actions are templated; the investigation report is drafted from structured fields and signed by a person.

**Feedback closes the loop, and it is the only source of labels.** Reviewer conclusions (confirm,
dismiss, escalate) must return in structured form and become training labels for the two upstream
surfaces. Break this and both degrade within a quarter.

## Where AI and LLMs sit — the highest-return, lowest-risk placement of the three

The reason is structural: the task is read, find, summarise and write; a human is already in the loop;
and an error is caught before it becomes an action.

| use | gain | mandatory constraint |
|---|---|---|
| case summary and evidence aggregation | a 20-minute case becomes a 5-minute one | every sentence carries an evidence pointer to a transaction or page; a sentence without one is not displayed |
| similar-case retrieval | answers "is this a known ring or a new method" | vector search over historical cases plus structural graph similarity, and it must state why they are similar |
| checklist prompts for the reviewer | fewer misses | phrased as items to verify, never as conclusions; no adjudicative language |
| draft investigation report | most of the writing disappears | template plus structured fields; all numbers read from fields, the model does not do arithmetic |
| public-record and filing extraction | counterparty intelligence, related entities | source and timestamp on every claim, with compliance bounds on collection |

**Refused:** generating the escalation decision, freezing an account, or issuing a determination.
Determination is a legal act and requires a signature.

**Not an LLM problem at all:** ring discovery. That remains graph algorithms — connected components,
community detection, cycle detection. LLMs are not reliable over structure.

## Metrics

- coverage: recall against a confirmed-case set drawn from history
- yield: confirmed-suspicious share of what reaches review, and defects confirmed per case
- throughput: minutes per case, cases per day
- **miss rate: cases later discovered that had earlier entered the queue and were not worked.** This is
  the metric most worth having and most often absent; it is the only one that measures the thing the
  queue actually does badly.

AUC must not be the headline here. Labels come from reviewers, reviewers only see what the ranker
surfaced, and the resulting loop can hold AUC high while the system misses most of what it should find.

## Failure modes

Optimising yield without observing misses (misses are invisible by construction), ranking captured by
monetary impact, reviewer labels contaminating the model through the loop above, and LLM-drafted
reports containing invented numbers or plausible-looking account identifiers.

## What the POC can show

This is the strongest of the three POCs because the dataset ships ground-truth pattern blocks: each
laundering attempt is written out as its own labelled block, so a case-level gold set exists without
inventing one. That makes queue-precision, recall against known patterns, evidence-pointer coverage and
numeric fidelity all measurable. It still cannot show behaviour against a method that is not in the
data, and it cannot show reviewer productivity on real reviewers. See `06` and `07`.
