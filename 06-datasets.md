# 06 — Dataset vetting

Probe date: **2026-12-10**. Method: registry API for metadata and licence, HTTP `HEAD` for existence and
size, a ranged `GET` of the first bytes for the real column header. Nothing below was downloaded in
full, so row counts are not asserted here — they belong in the manifest after the first fetch.

Every number in this repository that describes a dataset lives in this file. Other files point here.

## Adopted

### D1 — IBM AMLworld, HI-Small variant (post-hoc review surface, POC-3)

| field | value |
|---|---|
| exercises | cases, ground-truth pattern blocks, entity graph, currency mismatch, batch latency |
| archive | transactions CSV 475,664,283 B; accounts CSV 34,053,187 B; patterns TXT 323,844 B |
| source used | Hugging Face mirror `OsamaMIT/IBM-AML-HI-Small`, anonymous HTTPS |
| licence, where stated | `cdla-sharing-1.0` in the dataset record's `cardData` |
| label granularity | per transaction, `Is Laundering` in {0,1}, plus typed pattern blocks in the patterns file |

Real headers, as returned by the ranged read:

- transactions: `Timestamp`, `From Bank`, `Account`, `To Bank`, `Account`, `Amount Received`,
  `Receiving Currency`, `Amount Paid`, `Payment Currency`, `Payment Format`, `Is Laundering`
- accounts: `Bank Name`, `Bank ID`, `Account Number`, `Entity ID`, `Entity Name`
- patterns: human-readable blocks beginning `BEGIN LAUNDERING ATTEMPT - FAN-OUT: ...`, each block
  containing the transactions of one attempt with `Is Laundering = 1`

**A finding worth carrying: the accounts file carries no label column.** It is a metadata map from
account to entity, not a labelled table. Account-level laundering status must be derived from the
transaction labels. A plan that assumes "accounts.csv has the account labels" builds an evaluation
against a column that does not exist.

Two further properties visible in the header and worth designing around: the two amount columns are in
different currencies (so an amount is not comparable across rows without an FX decision), and the
timestamp is a second-resolution string, which makes the file replayable as an event stream when a
POC needs one.

**Verdict: usable, and the strongest of the three** — the pattern blocks give a case-level gold set that
does not have to be invented. Caveat: the data is synthetic, generated to contain the labelled methods,
so detection is easier than reality and recall against *known* patterns says nothing about unseen ones.
Pattern type inventory is to be enumerated at fetch (only FAN-OUT appears in the first block).

### D2 — Lending Club accepted loans 2007–2018Q4 (batch admission surface, POC-2)

| field | value |
|---|---|
| exercises | as-of feature construction, scorecard and calibration, vintage curves, strategy matrix |
| archive | one CSV, 1,675,133,810 B |
| source used | Hugging Face mirror `codesignal/lending-club-loan-accepted`, anonymous HTTPS, single file `accepted_2007_to_2018Q4.csv` |
| licence, where stated | `cc0-1.0` in the mirror's `cardData`; upstream Lending Club published these files publicly until 2018 |
| label granularity | per loan, `loan_status` (includes `Current`, i.e. immature) |

Header confirms the three fields this POC depends on: `issue_d` (origination month, so vintages exist),
`loan_status` (terminal state, so outcomes exist), and the origination-time attributes
`fico_range_low`, `fico_range_high`, `dti`, `annual_inc`, `grade`, `term`, `purpose`, `home_ownership`,
`revol_util`.

**Two caveats that change what the POC may claim.** First, rows with `Current` or otherwise immature
status must be excluded as of the as-of date, and `issue_d` arrives as a `Mon-YYYY` string, so the
exclusion rule is part of the pipeline, not a filter applied once. Second, **the file contains only
accepted loans** — the rejected population that reject inference exists to model is absent by
construction. POC-2 can implement and demonstrate reject inference, and can show how much the
correction moves the estimate under a stated assumption; it cannot validate the assumption. Any number
from that step is reported as conditional, never as an improvement.

**Verdict: usable.** Licence caveat recorded: the CC0 claim is the mirror's, not the originator's, so the
data is for local research use and is not redistributed from this repository.

### D3 — ULB credit card fraud, via OpenML (online decision surface, POC-1)

| field | value |
|---|---|
| exercises | event replay at a latency budget, feature contract, funnel, decision log, degradation path |
| archive | single ARFF, 150,829,308 B |
| source used | OpenML record 1597, anonymous HTTPS download |
| licence, where stated | `Public` in the OpenML record's licence field |
| label granularity | per transaction, `Class` in {0,1} |

Why not the more attractive option: the Feedzai BAF suite (below) is a better dataset for drift and
fairness, but its distribution is behind a Kaggle registration wall, and a POC whose data cannot be
fetched by a script is a POC nobody can rerun. This file downloads anonymously, hashes cleanly, and
carries a `Time` column in seconds, which is all the replay harness needs.

**Verdict: usable, with a scope limit that must be printed in the report.** The features are
anonymised principal components; there is no device, no counterparty, no free text, and no live
opponent. POC-1 therefore validates architecture — budget, funnel, log, replay, degradation — and
metrics measured on a fixed historical split. It cannot validate adversarial behaviour, and `08`
forbids the claim.

## Considered and not chosen

| candidate | appeal | why not chosen |
|---|---|---|
| Feedzai BAF suite, NeurIPS 2022 | monthly structure, six bias variants, handbook with evaluation protocol | data is Kaggle-only, so the fetch is not script-reproducible; its *methodology* is still worth reading and is cited in `08` |
| IEEE-CIS fraud detection | large, real, rich device and card fields | Kaggle registration; volume is wrong for a first pass |
| Home Credit default risk | canonical admission dataset | Kaggle registration, and no origination date, so no vintages |
| Elliptic++ | graph AML with wallet features | licence field is `unknown` on the record, and it has no pattern-level ground truth to build cases from |
| PaySim | millions of timestamped mobile-money rows | Kaggle; synthetic AMLworld already supplies labels plus pattern blocks |
| SAML-D | large, recent, AML-labelled | Kaggle; no per-attempt pattern blocks |
| OFAC SDN list | free, direct, real entity lists | no case volume and no queue labels; better suited to a later name-screening sub-task |

## The three gaps no public dataset closes

1. **No live opponent.** Every fraud dataset here has fixed labels. Adversarial behaviour, bypass
   discovery and policy decay cannot be measured, only described.
2. **No real rejection population.** Admission data records decisions that were made, not the ones that
   were avoided, so reject inference can be implemented but not validated.
3. **Synthetic generosity.** AMLworld and PaySim contain the methods they label, with clean boundaries.
   Recall on them is an upper bound on real performance, not an estimate of it.

Each of these is printed as a limitation in the POC report rather than mentioned in a footnote.

## Fetch contract

- `data/` is gitignored; the repository stores manifests, not bytes.
- One `fetch` entry per dataset writing `sha256`, byte size, retrieval timestamp, row count and column
  list into `data/manifest.json`; the experiment layer refuses a dataset without a manifest entry.
- Mirrors are acceptable where the originator is behind a registration wall, provided the mirror, its
  licence claim and the mirror's own record are named — which is what the three sections above do.
- Re-probe before quoting any figure outside this repository. Mirrors move, and a licence claim is not
  a licence.
