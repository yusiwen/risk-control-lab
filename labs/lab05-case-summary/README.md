# Lab 05 · A summary a reviewer can check

**The question**: what makes a case summary admissible in a risk-control system, and why does that
question have to be settled before an LLM is allowed anywhere near it?

```bash
python3 labs/lab05-case-summary/run.py            # needs: python3 scripts/fetch_datasets.py d1
```

The lab takes the top case out of the queue built by Lab 04, writes a summary of it, and then runs the
verifier over that summary. It finishes by hand-writing two bad summaries and showing exactly why they
are refused.

## The three gates

From `08-evaluation.md`, and each one is a hard gate rather than a score:

1. **Every displayed sentence carries a pointer** to a field in the case. A sentence with no pointer is
   not displayed — it is not "flagged for review", it is removed.
2. **Every number traces to a cited field.** The verifier extracts every numeric token and looks for it
   in the evidence the sentence cites. A number that matches nothing fails the case.
3. **Anything the case cannot establish is stated as unknown**, with a pointer to the field that is
   missing rather than an invented value.

## Why this is the interesting part

The template renderer in `review/summarise.py` passes all three by construction, which proves nothing
about the renderer — it proves the gates are satisfiable. The value is the verifier: it is what would
let an LLM write the prose, and it is what a template does not need.

That ordering matters. A team that starts with "let the LLM summarise the case" and adds checks later
ends up with a gate tuned until the current model passes it. A team that writes the gate first, then
attaches any producer it likes, has a property instead of a preference.

## What it does not do

It does not call an LLM — this repository has no model wired in, and a lab that needed one would not
run on a reader's machine. The point is that the gate is model-independent: `render()` is one producer,
and any other producer has to satisfy the same three rules.
