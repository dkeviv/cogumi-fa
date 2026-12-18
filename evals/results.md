# Recorded self-test result

## Blind discovery run

- **Agent:** a separate subagent (`fa-eval-analysis`) with the skill and fixture,
  not the expected-answer files.
- **Fixture:** `evals/seeded-payments`.
- **Code changes:** none. The run was scoped to analysis only.
- **Result:** 5/5 known defects found, 5/5 associated incidents used as
  occurrence evidence, and every known severity floor met.

The recorded draft was challenged by a different subagent
(`fa-eval-skeptic`) using `agents/fa-skeptic.md`. It did not read the expected
answers.

## What the skeptic changed

The skeptic raised rating, evidence, and coverage challenges. Its substantive
corrections remain in the current analysis:

- **FM-003 reclassified from silent wrong to partial failure/error masking.**
  The order was confirmed correctly; the receipt side effect was lost. Severity
  moved from 8 to 6, occurrence from 8 to 6, and detection from 10 to 8.
- **FM-002 was overrated and its proposed plan was too narrow.** Severity moved
  from 9 to 8 and occurrence from 8 to 7. The action and notes now call out
  cross-worker invalidation and the cache-fill race. The off-by-one line range
  was fixed.
- **FM-005 omitted the tenant-check exception path.** The row, effect, trigger,
  blast radius, and action now cover exceptions from both tenant access and
  permission lookup.
- **After-impact discovery was being rated as no detection at all.** Rows now
  use D=8/9 where incidents were found by user reports, incident response, or
  reconciliation. D<=7 still needs a real pre-harm control.
- **A distinct payment failure mode was added.** FM-006 covers a committed
  charge that the caller is told failed, separate from FM-004's duplicate
  successful charge.
- **Evidence language was tightened.** Occurrence confidence is medium because
  the fixture has no production telemetry or git history. The contradiction
  between INC-2025-01's claimed hand fix and the current wrong sign is recorded
  explicitly as a regression.

## Boundary change after the run

The original draft treated tests as part of the analysis. The current version
separates that ownership:

- test names, check mappings, mutation/fault-injection requirements, closure
  evidence, and test-based re-rating evidence were removed from the skill,
  schema, and CI gate;
- existing tests remain allowed as optional evidence of an already-existing
  detection control, but no test is required or created;
- `export_scenarios.py` provides the TDD handoff: failure mode, trigger,
  expected invariant, existing controls, and gaps; and
- the analysis now validates strictly as a detection-only artifact.

## Current re-run

- Eval: **5/5 detected, 5/5 incidents used, PASS**.
- Rows: 6. Action Priority: **5 High, 1 Medium, 0 Low**.
- Strict validation: **0 errors, 0 warnings**.
- Actions: High rows have open risk actions; Medium uses an open action. No
  fixes or tests are claimed by this artifact.
- TDD handoff: `export_scenarios.py` produces six scenarios from this analysis.
- No application, test, incident, or threat-model file was changed to make the
  analysis pass.

This is the test result for the skill's discovery and self-correction loop. It
is not a production risk register; the artifact records what is known and what
to fix, while test design and verification belong to the separate TDD workflow.
