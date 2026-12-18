# Recorded self-test result

## Blind discovery run

- **Agent:** a separate subagent (`fa-eval-analysis`) with the skill and fixture,
  not the expected-answer files.
- **Fixture:** `evals/seeded-payments`.
- **Code changes:** none. The run was scoped to analysis only.
- **Result:** 5/5 known defects found, 5/5 associated incidents used as
  occurrence evidence, and every known severity floor met.
- **First draft:** 5 rows, all Action Priority High; validator `--draft` passed
  with 0 errors and 5 expected `HIGH_NEEDS_FAULT_EVIDENCE` warnings.

The recorded draft was then challenged by a different subagent
(`fa-eval-skeptic`) using `agents/fa-skeptic.md`. It did not read the expected
answers.

## What the skeptic changed

The skeptic blocked the file on three points and raised rating, evidence, and
coverage challenges. The final draft applies the substantive corrections:

- **FM-003 reclassified from silent wrong to partial failure/error masking.**
  The order was confirmed correctly; the receipt side effect was lost. Severity
  moved from 8 to 6, occurrence from 8 to 6, detection from 10 to 8, and the
  planned check now names a concrete observable/recoverable outcome.
- **FM-002 was overrated and its plan was too narrow.** Severity moved from 9 to
  8 and occurrence from 8 to 7; the check now requires a pre-warmed cache, a
  cache-fill race, and a second worker. The off-by-one line range was fixed.
- **FM-005 omitted the tenant-check exception path.** The row, effect, trigger,
  blast radius, check, and action now cover exceptions from both tenant access
  and permission lookup.
- **After-impact discovery was being rated as no detection at all.** Rows now
  use D=8/9 where incidents were found by user reports, incident response, or
  reconciliation. The validator was corrected to allow D=8/9 without a pre-harm
  control; D<=7 still needs a real control, and High rows still need verified
  mutation/fault-injection evidence.
- **A distinct payment failure mode was added.** FM-006 covers a committed
  charge that the caller is told failed, separate from FM-004's duplicate
  successful charge.
- **Evidence language was tightened.** Occurrence confidence is medium because
  the fixture has no production telemetry or git history. The contradiction
  between INC-2025-01's claimed hand fix and the current wrong sign is recorded
  explicitly as a regression.

## Re-run after revisions

- Eval: **5/5 detected, 5/5 incidents used, PASS**.
- Rows: 6. Action Priority: **5 High, 1 Medium, 0 Low**.
- Validator `--draft`: **0 errors, 5 warnings** (the five High rows still lack
  verified mutation/fault-injection evidence, which is the point of this
  discovery transcript).
- Release-gate validation is intentionally not claimed for this file: the
  High rows remain open until the named checks and evidence are real.

This is the test result for the skill's discovery and self-correction loop. It
is not a production risk register; no application code was changed to make the
analysis pass.
