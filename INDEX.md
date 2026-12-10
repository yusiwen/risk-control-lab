# Risk Control Lab — three decision surfaces on one base

A planning set plus three proofs of concept: the same risk-control base, exercised three times on
public data, at three different decision latencies. The point is not three demos. The point is to find
out whether one base actually survives contact with a 40 ms decision, a batch admission run and a
human case-review queue — and to say so with measured numbers.

Verification date for every external fact in this set: **2026-12-10**. Re-probe before quoting any of
it outside this repository.

## Verdicts at a glance

1. **The plan is feasible, but not as three independent POCs.** Built as described it produces three
   unrelated demos that share nothing and prove nothing about the architecture. A base layer (P0) is
   required first — see `05` and `07`.
2. **Robustness is not provable, so fragility is measured instead.** No public fraud dataset contains a
   live opponent; the labels are pre-assigned. The replacement is a constrained attack surface: a
   registry of reproducible evasion generators with stated costs, a drift replay, and a no-regression
   test per policy version. That supports a comparative claim ("this policy is harder to bypass, and
   decays slower, than that one") and never the claim of adversarial robustness. See `06`, `08`.
3. **Each POC's done bar is an operating-point number, not AUC.** AUC hides the threshold, the
   rejection budget and the vintage; those are what the three surfaces differ on. See `08`.
4. **The base must be designed to the strictest constraint first.** The 40 ms surface ships last but
   governs the design, because a feature store built for batch cannot be retrofitted into a 40 ms
   path. See `05`.

## Read order

| file | the question it answers | read it when |
|---|---|---|
| `00` | why this repository is called what it is called | you are about to rename it |
| `01` | what kinds of risk-control system exist, and what actually varies between them | two systems are being described as sharing a design |
| `02` | how the sub-100 ms decision surface is built | building POC-1 |
| `03` | how the batch admission surface is built | building POC-2 |
| `04` | how the case-review surface is built | building POC-3 |
| `05` | what all three must share, and the contract of that shared base | before writing any base code |
| `06` | which public datasets were vetted, with sizes, label semantics and licences | choosing, replacing or downloading data |
| `07` | what each POC is and is not, and what counts as done | starting, cutting or reporting work |
| `08` | how results are measured, and what must not be reported | before quoting any number |
| `09` | milestone order, exit criteria, falsifiers and effort | planning or reporting progress |
| `10` | what is decided, what is deferred, what only the owner can answer | two files disagree |

## Conventions

- **Prose in English.** This is the repository's convention. A Chinese mirror is available on request
  as a separate same-structure set; the two are never mixed in one file.
- **A number lives in exactly one file.** Dataset facts in `06`, thresholds and metric definitions in
  `08`, effort in `09`. Other files point at them by number instead of restating them.
- **Anything marked `provisional` is a guess awaiting a run.** It is not a target chosen from evidence,
  and it must not be quoted as if it were.
- **Claims carry how they are known**: measured (a run produced it), arithmetic (computed from measured
  inputs), quoted (a source states it, with date and URL), judgement (someone chose it). Probe output
  from a scratch script is a decision aid, never a result.
- **Only `10` holds commitments.** Every other file is a proposal and says so where it matters.
- **Gate before commit**: `scripts/verify-docset.py .` must exit 0 — it checks link resolution, table
  shape and stale cross-references, which is exactly the defect class a navigation set suffers from.
- **Working rules** (the five non-negotiables, the layout, the commit convention) are in
  `WORKING-RULES.md`. They were written there rather than in `AGENTS.md` because that path is a
  protected file in this environment and needs separate approval.

## Status

Planning complete, execution at zero. No POC has been run, no dataset has been downloaded, and no
threshold in `08` has been calibrated. The ✓ marks in this set are internal consistency, not external
correctness.
