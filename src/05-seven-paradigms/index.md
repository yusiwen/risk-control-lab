# Chapter 5 · Seven decision paradigms and where each fails

> **Status**: outline. This chapter has structure and no prose.

## The question it answers

Rules, scorecards, gradient boosting, anomaly detection, graphs, sequence models, optimisation — under
what conditions does each one stop working?

## Outline

1. Rules and policy tables: the only choice for a cold start and for hard constraints; they fail once the
   rule count passes a few hundred and the rules start contradicting each other.
2. Scorecards (logistic regression with WOE): explainable and stable; weak on interactions and slow
   against new methods.
3. Supervised gradient boosting: the default answer for tabular data; entirely dependent on features and
   label quality.
4. Unsupervised anomaly detection: cold starts and novel methods; no absolute threshold, so it needs a
   review loop to close.
5. Graph and relational inference: rings, cycles, guarantee circles; expensive to construct and to keep
   fresh.
6. Behavioural sequence models: account takeover and promotion abuse; depends on event-level telemetry
   and explains poorly.
7. Operations research and policy search: limit allocation and pricing; assumes the loss function is
   quantifiable, which in risk it frequently is not.

## The test for the chapter

Every paradigm needs one worked example of the shape where it *looks* applicable and has already failed.
A section without that example is a table of contents, not a chapter.
