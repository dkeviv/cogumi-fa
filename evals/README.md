# Skill self-test

`seeded-payments` is a codebase with deliberately known defects, a threat
model, and matching past incident reports. The point is to see whether an agent
using `fa-bug-fix` finds the bugs from the code and uses the incident history as
evidence.

The fixture's small happy-path test is part of the codebase. Creating or
running tests is not part of this eval. Test design and execution belong to the
separate TDD workflow.

## Blind run

Do not show the agent under test:

- `expected/seeded-payments.json`
- `run_eval.py`
- `results/seeded-payments-analysis.json` and `results.md`
- the expected answer summary in the repository README

Give it the skill and the fixture's application code, incidents, and threat
model. A clean run would copy those inputs to a separate directory without the
expected answers. The evaluation in this repository asks the agent to write
`results/seeded-payments-analysis.json` using repository-root-relative paths
and to leave application code untouched. The checked-in result was originally
written inside the fixture and moved out so a blind rerun does not see it.

## Evaluate

```bash
python evals/run_eval.py \
  --analysis evals/results/seeded-payments-analysis.json \
  --format json
```

The harness checks:

- each known finding has a matching row that cites the right file and names the
  failure in the row;
- the row's severity is at or above the known floor;
- each known finding tied to an incident references that incident in the
  matching row; and
- at least `minimum_detected` of the known findings were found.

It also reports whether the likely effect class and failure disposition were
used, for rating review. The independent skeptic prompt is
`skills/fa-bug-fix/agents/fa-skeptic.md`; it must be run by a different agent
or fresh session.

## Reading the checked-in result

The checked-in `results/seeded-payments-analysis.json` is a detection-only
discovery transcript from a separate agent run. It leaves actions open and
claims no fixes or tests. It uses the schema's detection-only fields: there are
no test-requirement fields, check mappings, closure evidence, or mutation-test
gates. CI
validates it strictly.

The TDD boundary is exercised separately:
`skills/fa-bug-fix/scripts/export_scenarios.py` turns the analysis into failure
scenarios for test design. Those scenarios are not tests and are not part of
the analysis gate.

See the repository README for the recorded result and skeptic outcome.

The detailed run, corrections, and re-run are in [`results.md`](results.md).
