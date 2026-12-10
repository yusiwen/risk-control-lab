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

### D3 — ULB credit card fraud, via OpenML (latency baseline for POC-1)

| field | value |
|---|---|
| exercises | event replay at a latency budget, feature contract, funnel, decision log, degradation path |
| archive | single ARFF, 150,829,308 B |
| source used | OpenML record 1597, anonymous HTTPS download |
| licence, where stated | `Public` in the OpenML record's licence field |
| label granularity | per transaction, `Class` in {0,1} |

Its value is operational rather than analytic: it downloads with no credentials, it hashes cleanly, it
fits in memory, and it carries a `Time` column in seconds. Any experiment built on it can be rerun by
anyone, which makes it the right substrate for the latency, funnel, log and replay tests.

What it cannot do is host an evasion experiment. The features are anonymised principal components, so a
perturbation has no operational meaning: adding 0.3 to a component does not correspond to anything an
attacker can buy, wait for or configure. A cost function cannot be defined over that space, and a cost
function is the whole point of `08`'s adversarial section.

**Verdict: adopted as the latency baseline, not as the adversarial substrate.** The scope limit is
printed in every report: no device, no counterparty, no free text, no opponent.

### D4 — Bank Account Fraud suite (adversarial and drift substrate for POC-1)

| field | value |
|---|---|
| exercises | constrained evasion with a real cost function, month-based drift, label delay, bias variants |
| archive | six tabular files (base plus five variants), 1,000,000 instances per variant |
| source | Kaggle dataset `sgpjesus/bank-account-fraud-dataset-neurips-2022`, per the authors' README |
| licence, where stated | the documentation repository reports `NOASSERTION`; the datasheet states the data carries no confidential material |
| label granularity | per application, `fraud_bool`, collected several months after the account was opened |

Facts read from the datasheet on 2026-12-10: the data is synthetic, generated by a GAN over an
anonymised real account-opening dataset with Laplacian noise added; `month` runs 0 to 7, i.e. eight
months, and the accompanying paper trains on the first six and validates on the last two; the six
variants differ by injected bias type, each at 1,000,000 instances; and the label was gathered months
after the account opened, so label delay is a property of the data rather than something to simulate.

The reason it is worth the download is that its features are **semantic with stated domains**, which is
exactly the property D3 lacks. Every field an attacker would change has a price:

| field | domain in the datasheet | what an attacker changes | cost unit |
|---|---|---|---|
| `current_address_months_count` | -1 to 429 months | waits, or uses an older address | time |
| `bank_months_count` | -1 to 32 months | waits for account age | time |
| `name_email_similarity` | 0 to 1 | registers a name-matched email | almost free |
| `phone_home_valid`, `phone_mobile_valid` | binary | buys valid numbers | money |
| `velocity_6h`, `velocity_24h`, `velocity_4w` | stated per-field ranges | slows the campaign, cuts throughput | throughput, time |
| `session_length_in_minutes` | -1 to 107 minutes | lengthens the session by hand | labour |
| `device_distinct_emails`, `device_os`, `keep_alive_session` | stated per-field ranges | changes device and configuration | tooling |
| `foreign_request`, `zip_count_4w` | binary, 1 to 6830 | picks geography and timing | choice |

That table is the deliverable D3 could not produce: "get under the threshold" becomes "wait six months,
buy a valid mobile number, and drop the campaign rate", which is a sentence a business can price.

**Verdict: adopted as the adversarial and drift substrate.** The cost is recorded honestly: the data is
distributed on Kaggle, so the acquisition is one manual download whose sha256 and row counts go into the
manifest. The experiment stays reproducible from the manifest even though the fetch is not scriptable —
the rule is unchanged, only the number of human steps differs. It also supplies a second reason to keep
it: six bias variants answer "does this policy hold on a different population", which no other candidate
here offers.

## A reversal, recorded

BAF was rejected in the first pass of this file precisely because it sits behind a registration wall,
and that objection was correct as far as it went: a fetch that needs credentials is not a fetch. What
changed is not the objection but its scope — the manifest contract exists so that reproducibility
attaches to the hash rather than to the download script. Once the manual step is a documented single
download, the objection costs a paragraph instead of costing the best available substrate. The earlier
reasoning is kept in `10` as a superseded entry rather than quietly overwritten.

## Considered and not chosen

| candidate | appeal | why not chosen |
|---|---|---|
| IEEE-CIS fraud detection | large, real, rich device and card fields | Kaggle registration; volume is wrong for a first pass |
| Home Credit default risk | canonical admission dataset | Kaggle registration, and no origination date, so no vintages |
| Elliptic++ | graph AML with wallet features | licence field is `unknown` on the record, and it has no pattern-level ground truth to build cases from |
| PaySim | millions of timestamped mobile-money rows | Kaggle; synthetic AMLworld already supplies labels plus pattern blocks |
| SAML-D | large, recent, AML-labelled | Kaggle; no per-attempt pattern blocks |
| OFAC SDN list | free, direct, real entity lists | no case volume and no queue labels; better suited to a later name-screening sub-task |

## The gaps no public dataset closes

1. **No live opponent.** Every fraud dataset here has fixed labels. What can be built on top is a
   constrained attack surface with a defined cost function, which measures fragility against *named*
   methods and how quickly a policy decays. What stays unmeasured is the method nobody has imagined
   yet. The gap narrows from "nothing can be done" to "the uncovered part is the unknown part", and
   reports state which of the two a number belongs to.
2. **No real rejection population.** Admission data records decisions that were made, not the ones that
   were avoided, so reject inference can be implemented but not validated.
3. **Synthetic generosity.** Both AMLworld and BAF contain the methods they label, with cleaner
   boundaries than reality. Recall and evasion cost measured on them are bounds, not estimates.

Each of these is printed as a limitation in the POC report rather than mentioned in a footnote. What
they do not license is silence: gaps 1 and 3 are measurable in one direction, and the POC measures that
direction instead of describing the gap.

## Fetch contract

- `data/` is gitignored; the repository stores manifests, not bytes.
- One `fetch` entry per dataset writing `sha256`, byte size, retrieval timestamp, row count and column
  list into `data/manifest.json`; the experiment layer refuses a dataset without a manifest entry.
- Mirrors are acceptable where the originator is behind a registration wall, provided the mirror, its
  licence claim and the mirror's own record are named — which is what the four sections above do.
- A dataset that needs a manual step is permitted. The manifest records the steps taken — who, when,
  which archive — and everything downstream still keys off the hash. Reproducibility attaches to the
  hash, not to the download script, which is the only reason D4 is admissible at all.
- Re-probe before quoting any figure outside this repository. Mirrors move, and a licence claim is not
  a licence.
