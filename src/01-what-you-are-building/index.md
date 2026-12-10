# Chapter 1 · You are not building a model

The most common mistake an engineer makes on their first risk-control project is not choosing the wrong
model. It is **treating the system as if it were a model**: find data, train, compute AUC, ship. That
sequence works on an academic dataset and usually does not survive a quarter in a real business.

The reason is not mysterious. On a real decision path, the model occupies a small stretch of it.

## What one decision actually goes through

Suppose you are in a payment path. A request arrives, and by the time the system answers, this is what
happens:

1. **Event normalisation** — the gateway's payload becomes a standard record: who, when, how much, in
   which currency, through which channel, against which counterparty.
2. **Features** — three classes. Those carried in the request (amount, card segment, device
   fingerprint); near-line ones (how many times this subject applied in the last six hours); offline
   ones (profile, historical risk grade).
3. **A policy funnel** — lists and hard rules first, then a model score on what survives, then a heavy
   model only on the suspicious band.
4. **Disposition** — allow, challenge (step-up authentication), block, manual review. **"Challenge" is an
   outcome in its own right, not error handling.**
5. **The record** — the evidence, the versions, the feature snapshot, all written down.
6. **The feedback** — weeks later the chargebacks and complaints arrive and become labels; labels flow
   back, and only then is there a next training set.

The model is inside step 3, and it occupies a stretch of the path. Inside a forty-millisecond budget it
typically gets twenty.

## A familiar counter-example

Offline AUC of 0.85, and fraud loss does not fall after launch. Three causes are more likely than "the
model was not good enough":

- **Feature leakage across the time axis.** Training used a field that only settles at T+1. In
  production that field is empty or a day stale, so offline the feature was strong and online it does
  not exist.
- **Selection bias in the labels.** The training set contains only applicants who were approved. Once
  the policy tightens, the population it rejected has never been in any model.
- **A mismatch of definitions.** Offline you measured "is this transaction fraudulent"; online you are
  held to "how much did loss fall this month". The first is a ranking question, the second is a
  threshold question on top of a population question.

None of the three is fixed by tuning the model. They belong to the time semantics of features, the
availability of labels, and the definition of the metric — which is what the first two parts of this
book are about.

## Three tests worth more than AUC

**Can it be replayed?** Take a decision from three months ago, recompute it with the feature snapshot and
the policy version that were in force, and get exactly the same conclusion. If you cannot, then no dispute
can be explained and no incident can be attributed. This is also the structural reason a large language
model does not belong on a decision path: the same input does not produce the same output, so replay
fails at the root.

**Can it be explained?** One decision has to answer three different questions: the customer's "why was I
declined", the auditor's "which rule", and the policy team's "what was this feature's contribution".
All three must come out of the same decision, not from three separate write-ups.

**Can it be maintained?** Labels arrive twice a year; the opponent changes method every week. Most of the
maintenance cost is spent discovering that a policy has stopped working, which requires the monitoring to
include evidence of bypass, not only loss.

## How to read this book

- Only need to classify your own requirement: chapters 2 and 3.
- Building an in-flight decision: part 2 from chapter 6, with `rcf.events` and `rcf.features`.
- Building batch admission: chapter 7, especially as-of and calibration.
- Building an AML or review queue: chapter 8.
- Need to answer "how hard is this to beat": part 3.
- Want to know why the code in this repository looks the way it does: chapter 12, the five contracts.

The next chapter separates the three timelines. They look like three pages of one system and are, in
fact, three systems.
