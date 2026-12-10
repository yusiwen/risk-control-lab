# 00 — Name record

**Decision (2026-12-10): `risk-control-lab`.** Reversible while nothing imports it.

## What the thing is

It turns three public datasets into three working risk-control decision surfaces — a sub-100 ms
online decision, a batch admission decision, a human case-review queue — on one shared base, for
whoever is building such systems and wants the architecture validated rather than described.

Explicitly not: a product, a library anyone installs, a benchmark with citable rankings, or a model
zoo. Nothing here will be published to a package registry in this phase, so registry collisions are a
future consideration rather than a blocker.

## Candidates probed 2026-12-10

PyPI and npm return `404` for free, `200` for taken. GitHub search was rate-limited during the probe
and returned no total, which is *unknown*, not zero.

| name | pypi | npm | reading |
|---|---|---|---|
| `risk-control-lab` | free | free | descriptive; the repo is a lab, and "risk control" is wide enough for all three surfaces |
| `riskbench` | free | free | shorter, but "bench" promises publishable rankings this phase cannot deliver |
| `riskloom` | free | free | metaphor for weaving three surfaces on one warp; obscures what it is to a reader |
| `riskctl` | free | free | reads as a CLI that does not exist and may never |
| `limen` | free | taken | Latin "threshold"; a dictionary word, and it names one surface's vocabulary |
| `riskdossier` | free | free | privileges the case-review surface over the other two |

## Why the literal one wins here

- **The name must not be narrower than the contents.** `risk-control` covers an online decision, a
  batch decision and a review queue; `riskdossier` covers one third of that.
- **It is not a product name.** The skill's usual objection to bare compounds is registry crowding of
  publishable names; this repository is not published, and if it ever is, the compound is the honest
  description rather than the brand.
- **The metaphor candidates name a mechanism, not the project.** `limen` (threshold) is what POC-2
  spends its time on and what POC-3 does not do at all. A name drawn from one surface ages badly the
  day the second surface lands.

## Rename cost, measured now rather than estimated

| artefact | state today | cost if renamed later |
|---|---|---|
| repository directory | `~/git/risk-control-lab` | one `mv` plus this file |
| importable package | none | n/a |
| env-var prefix | none | n/a |
| lockfile root entry | none | n/a |
| documents referencing the name | this file only | one file |

This is the cheapest moment the name will ever be. That is the reason to record the rejected list:
the next session should be able to see that the alternatives were probed rather than assumed.

## Rejected framing

"Do not name it after the claim you cannot measure." The candidates that read as *benchmark* or
*validation suite* were dropped for the same reason the plan refuses to promise adversarial
robustness: the data cannot support the claim.
