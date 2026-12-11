# Chapter 9 · What to measure with no live opponent

> **Status**: written. Every number comes from `labs/lab08-attack-surface/report.md`, on D4's Base file
> (1,000,000 applications, months 0–7).

## The question it answers

Public datasets contain no live opponent; the labels are pre-assigned. Can "how hard is this to beat" be
measured at all?

Not in the form the question usually takes. "Is this model robust" is unanswerable even with a live
adversary — what you can measure is degradation against a *named* family of attacks, under a *stated*
capability. The useful move is to stop asking the unanswerable version and pick questions the data can
carry.

## Give up one goal first

Robustness is not provable, and the failure mode is specific: a robustness claim is always made about a
set of perturbations, and the set is always incomplete. Adversarial training against PGD says nothing
about a mule network; a red team that found nothing says nothing about next quarter.

So the repository refuses the claim in writing, in `10`, and prints the refusal in every bundle. What
replaces it is three measurements, each of which is comparable across policy versions:

1. **What does evasion cost?** A price, in a unit someone can argue with.
2. **How fast does the policy decay?** A half-life, per policy version, from replayed drift.
3. **Does it regress?** A fixed registry re-run against every version, so a known method never quietly
   stops working.

None of them says "safe". All of them can be compared, and comparison is the only thing that survives a
change of adversary.

## Why "write an adversary" is the wrong path

The obvious idea is to generate an attacker and let it find the weak points. Two versions of that idea
fail in different directions.

**Reinforcement learning** finds perturbations that are optimal and impossible. Give a policy gradient
access to a fraud label and it will discover a modification that flips the score every time — by moving
a field no applicant controls, by five standard deviations, in a direction only a gradient can see. The
result is a true statement about the model and a false statement about the world, and the two are
indistinguishable in the output.

**An LLM** writes attacks that are plausible and unexecutable. Ask for ways to look like a better
borrower and it produces fluent, well-organised suggestions — a new email provider, a longer session,
more consistent device history — that are exactly the things a registry should already contain, stated
without bounds and without prices. Its failure is the mirror image: executable-looking, unmeasured.

Both are the same mistake with different noise. The unit of analysis is not an agent, it is an **action
with a bound and a price**. Once you have that, you do not need an agent: a greedy search over the
action set answers the cost question directly, and the answer does not depend on the search's
imagination.

## The property the data must have

An attack surface needs features whose semantics survive the perturbation. D3, the anonymous
transaction dataset used for the 40 ms surface, has twenty-eight principal components: a modification of
component 7 by 0.3 corresponds to nothing an attacker can buy, wait for or configure, so no cost
function exists and no price can be attached. The same file is fine for measuring latency and useless
for measuring evasion.

D4's fields are different in kind. `velocity_6h` is how many applications this account produced in six
hours. `bank_months_count` is how long the account has existed. `name_email_similarity` is how well the
name matches the mailbox. Each has a stated domain, each corresponds to something a person does, and
each therefore has a price — a script line, six months, a name chosen with care.

That is the entrance requirement, and it is worth stating as a rule: **a dataset without semantic fields
cannot host an attack surface, no matter how good its labels are.**

## The registry

Thirteen methods over six cost classes, each a bounded modification plus a price in a unit this
repository defines rather than borrows:

| class | price | what it buys |
|---|---|---|
| behaviour-shaping | 0.15 | pad the session, keep it alive, choose a matching name and mailbox |
| identity-inventory | 0.60 | one mailbox per device, fewer DOB–email pairs |
| instrument-quality | 6.00 | a paid mailbox, a valid mobile |
| geo-address | 12.00 | a less crowded postcode |
| account-ageing | 18.00 | six months of bank history, a year at one address |
| volume-spreading | 24.00 | thin the six-hour burst, spread the branch footprint |

One attacker-credit is one USD-equivalent of attacker spend. The prices are assumptions and the report
says so; what does not depend on them is the **class a field belongs to**, and the class is what drives
the curve. Moving "pad the session" from 0.15 to 0.30 changes nothing about the finding; moving
"season the bank account" into the 0.15 class would change everything, and it is not credible, because
the cost is six months.

Fourteen fields are rejected, each with a reason. `credit_risk_score` is computed by a bureau from
history the applicant cannot edit — moving it is fraud, not evasion, and pricing it would be pricing a
different crime. `customer_age` and `income` are verified. `device_fraud_count` is constant zero in this
file, so there is nothing to move and nothing to test. `days_since_request` is a clock. And
`intended_balcon_amount` is the amount the attacker *wants*, so treating it as free to move models a
wish.

**The rejection list is half the result.** A registry that prices everything produces a more powerful
attacker and a worse analysis, and the temptation to include a field is strongest exactly where the
model depends on it.

## The measurement

For every fraud the detector flags, a greedy attacker applies the registered action that lowers its
score most among those it can still afford, and stops under the threshold, out of money, or out of
useful moves. Two regimes, because they are different attacks:

- **boundary** — the score only has to fall below the threshold;
- **margin** — below *half* the threshold, which is what an attacker does who expects the threshold to
  move, or the model to be refit.

At a 1% false-positive budget, fraction of the flagged frauds that get under the threshold:

| detector | regime | 0.15 | 0.50 | 1.00 | 2.00 | 5.00 | 50.00 |
|---|---|---|---|---|---|---|---|
| attackable-only | boundary | 46% | 70% | **100%** | 100% | 100% | 100% |
| attackable-only | margin | 0% | 0% | **99%** | 100% | 100% | 100% |
| with-immovable | boundary | 58% | 74% | **100%** | 100% | 100% | 100% |
| with-immovable | margin | 0% | 0% | **75%** | 85% | 85% | 99% |

**Every flagged fraud has an evasion under one credit.** Not most — all of them, for both detectors, at
every false-positive budget tested. The cheapest lever is behavioural: consolidate the device's
mailboxes for 0.60, flip the session keep-alive for 0.15. A threshold placed to catch the population it
catches is, by construction, one cheap action away from not catching it.

That is the finding this whole direction exists to produce, and it is bleak in a useful way. The control
does not fail because the model is bad — AUC 0.72 to 0.78 is what a logistic on these fields gives. It
fails because a decision boundary is a boundary, and the population near it is, definitionally, one
small change from the other side.

## What the immovable features bought, and what they did not

The two detectors differ only in what they are allowed to see: `attackable-only` sees the thirteen fields
the registry touches, `with-immovable` also sees a bureau score, a verified age and a verified income.

| false-positive budget | metric | attackable-only | with-immovable |
|---|---|---|---|
| 1.0% | AUC | 0.720 | 0.780 |
| 1.0% | recall | 6.1% | 10.7% |
| 1.0% | precision | 7.97% | 13.22% |
| 1.0% | evaded at 1 credit (margin) | 99% | 75% |
| 1.0% | evadable at any budget | 100% | 99% |

Three sentences, in order of what they cost to learn:

1. **Provenance beat accuracy.** Adding three fields nobody can edit improved detection on identical
   rows — and cut the population that can evade *comfortably* from 99% to 75% at one credit.
2. **The boundary cost is a threshold artefact, not a feature property.** `with-immovable` is *cheaper*
   to evade at the boundary (EC@50 0.15 against 0.50) because its higher threshold pulls in frauds that
   sit closer to the line. Anyone quoting the boundary column alone would conclude the opposite of the
   truth.
3. **Neither detector is a deterrent at fifteen cents.** What changes with provenance is the *ceiling*
   and the *margin*, not the floor. A control that can be evaded for 0.15 has no floor worth quoting.

## Getting the analysis wrong, twice

Both of these were found by reading the run's own output rather than by testing the code, which is worth
recording because a plausible number is the easiest thing in this chapter to accept.

**The attacker bought the same action three times.** The first greedy search let a method be applied
repeatedly, so it walked a categorical field one step at a time and reported 128 of 175 frauds as
"evaded by consolidating device mailboxes three times over". A method is one action at one price, not a
unit of volume; capping it at a single application and sizing the step to what one action achieves moved
the margin curve from reaching 100% at two credits to 75%.

**A row already under the threshold was counted as an evasion.** Zero-cost "evasions" for rows the
detector had never flagged inflated every fraction on the curve. The search now raises instead.

## The durable form

The registry is not a one-off experiment. It runs against every policy version, in CI, with the same
fixed actions and the same prices, and it reports the no-regression table: which methods still work,
which stopped, and what the curve did.

That is what "keeping a known method from quietly stopping" looks like in practice. It does not require
an adversary; it requires that the list of things worth trying never shrinks, and that every number is
recomputed rather than remembered.

## The test for the chapter

You should be able to say which of "cost to evade", "decay" and "no regression" a proposed experiment
measures — and which claims it still cannot support. If the answer to the second half is "none", the
experiment is a slogan with a table in it.
