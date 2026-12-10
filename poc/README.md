# poc/ — not started

Status as of 2026-12-10: **empty by design.** No code has been written, no dataset downloaded, no
threshold calibrated. The specification set in the repository root is what exists.

The layout below is the one `WORKING-RULES.md` refers to. If a directory is created before its milestone in
`09-roadmap.md`, that is a decision to record, not a convenience.

```
poc/
  base/           event schema, as-of feature store, decision log and replay,
                  evaluation harness with evidence bundles, dataset fetch and manifest
  poc3-review/    discovery, entity graph, ranking, case object, LLM summary
  poc2-admission/ as-of features, scorecard, calibration, vintage, strategy matrix
  poc1-online/    event replay, feature lookup, rule funnel, decision log, fault injection
```

Each surface reads the base and writes only new adapters, feature definitions and configuration. The
acceptance test for the base is the `git diff` in `09-roadmap.md` M3: additions only.
