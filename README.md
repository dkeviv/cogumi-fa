# cogumi-fa

[![CI](https://github.com/dkeviv/cogumi-fa/actions/workflows/ci.yml/badge.svg)](https://github.com/dkeviv/cogumi-fa/actions/workflows/ci.yml)

`fa-bug-fix` is a software failure-mode analysis skill. It finds the ways a
feature, change, module, or endpoint can break, rates the risk from evidence,
proposes or applies fixes when asked, and keeps a living risk register that CI
can enforce. It also exports failure scenarios for the separate TDD workflow.

**Tests stay separate.** Creating tests, mutation tests, and fault-injection
evidence belongs to TDD. `fa-bug-fix` can be used while test design is
happening so the test suite covers the real failure paths, but it does not
require new tests, write tests, or run tests.

The method borrows the failure-chain discipline of FMEA, but the scope, rating
scales, evidence, and outputs are for software:

- **Scope comes from code:** the diff, modules, entry points, call paths,
  interfaces, data flows, trust boundaries, and the existing threat model.
- **Ratings come from evidence:** user/business impact, change and defect
  history, incident history, complexity, dependency age, production errors, and
  controls that actually exist.
- **Facts vs decisions:** the agent looks up repository facts. Humans confirm
  only what code cannot settle — business impact, risk acceptance, or genuinely
  unobservable assumptions — preferably in one batch with recommendations.
- **Detection means caught before users are hurt:** tests, types, assertions,
  alerts, canaries, rollback, and verification that the control catches the
  failure. Tests count as controls only when they already exist.
- **The analysis is actionable:** every High row has a risk-reducing action,
  every Medium row has an action or time-boxed acceptance, and failure scenarios
  can be exported for TDD test design.
- **The file stays tied to the code:** schema-validated JSON, review hashes,
  stale-row detection, and a diff-scoped CI trigger.

## Install

Requires Python 3.10+ and `jsonschema` for validation.

```bash
python -m pip install 'jsonschema>=4.23,<5'
```

As a Claude Code plugin:

```text
/plugin marketplace add dkeviv/cogumi-fa
/plugin install fa-bug-fix@cogumi-fa
```

Or make the skill available directly:

```bash
ln -s "$(pwd)/skills/fa-bug-fix" ~/.claude/skills/fa-bug-fix
# Cross-runtime alias for harnesses that discover ~/.agents/skills:
ln -s "$(pwd)/skills/fa-bug-fix" ~/.agents/skills/fa-bug-fix
```

## Use it

1. Add `.fa/fa-config.json` to the repository you are analyzing:

   ```json
   {
     "analysis_file": ".fa/analysis.json",
     "high_risk_modules": [
       {"name": "payments", "paths": ["src/payments/**", "src/billing/**"]},
       {"name": "auth", "paths": ["src/auth/**", "src/session/**"]}
     ],
     "threat_model": "docs/threat-model.md"
   }
   ```

2. Ask the agent to use `fa-bug-fix` on a PR, module, endpoint, or service.
   For a PR, give it the base and head commits. The skill derives scope from the
   code instead of interviewing you about components.

   Set the skill path for the commands below:

   ```bash
   export FA_SKILL=/path/to/cogumi-fa/skills/fa-bug-fix
   ```

3. The skill writes `.fa/analysis.json` and runs the independent skeptic pass.
   The default is read-only analysis; it applies fixes only when you ask. It
   does not write tests.

4. When test design begins, export scenarios for TDD:

   ```bash
   python "$FA_SKILL/scripts/export_scenarios.py" \
     --analysis .fa/analysis.json --format md
   ```

5. Record a review and run the gate:

   ```bash
   python "$FA_SKILL/scripts/validate_analysis.py" \
     --analysis .fa/analysis.json --repo . --draft

   python "$FA_SKILL/scripts/record_review.py" \
     --analysis .fa/analysis.json --repo . \
     --reviewer "name-or-agent"

   python "$FA_SKILL/scripts/validate_analysis.py" \
     --analysis .fa/analysis.json --repo .
   ```

Use `--draft` while building. The strict command is the release gate.

## What the gates enforce

| Gate | Behavior |
|---|---|
| Code facts | Every cited file exists; every source excerpt occurs in the file; every symbol resolves |
| Existing controls | Cited controls must resolve; existing tests are optional detection evidence, never a requirement |
| High rows | Must have an assigned risk-reducing action |
| Medium rows | Must have an action or a time-boxed risk acceptance |
| TDD boundary | No new test creation, invented test names, test commands, or test-result evidence is required or generated |
| Occurrence assumptions | `assumed` needs confidence and a named human confirmation |
| Silent wrong answers | Must be at least as severe as the recorded visible-failure equivalent, and never below 8 |
| Threat model | Linked by reference; row threat references must resolve in the linked file |
| Staleness | Cited files are hashed at review time; a changed file blocks CI until reviewed and re-recorded |
| Diff scope | A PR that touches a high-risk module must update the analysis file |

## The single risk table

[`skills/fa-bug-fix/data/risk-table.json`](skills/fa-bug-fix/data/risk-table.json)
is the one policy for S/O/D scales, the silent-wrong floor, risk actions, and
AP decisions. The Markdown guide is generated from it, and the scripts read the
same file. Never copy a second rating table into a report or another document.

The table is explicitly **project-defined**. It is not presented as an
AIAG-VDA, ISO, or other official handbook table. RPN is retained only as a
secondary reporting column; Action Priority is primary. The repository's
validator tests enumerate all 1,000 S/O/D combinations and verify that AP never
drops when any score rises and that severity 9–10 is never Low.

See:

- [rating guide](skills/fa-bug-fix/references/rating-guide.md)
- [software failure taxonomy](skills/fa-bug-fix/references/failure-taxonomy.md)
- [analysis schema](skills/fa-bug-fix/schema/risk-analysis.schema.json)
- [skeptic prompt](skills/fa-bug-fix/agents/fa-skeptic.md)

## CI

Copy
[`assets/github-actions/fa-pr-gate.yml`](skills/fa-bug-fix/assets/github-actions/fa-pr-gate.yml)
to `.github/workflows/` in the analyzed repository. It:

1. checks out the analyzed repo and the pinned skill release;
2. runs the diff-scoped high-risk trigger with
   `--require-analysis-change`;
3. runs the strict validator, including the stale-row check.

The trigger configuration and the analysis path are read from `.fa/fa-config.json`.
Unrelated PRs still get validation; a PR touching a configured high-risk module
must also change the analysis file.

The workflow is the trigger and gate, not an LLM runner. An agent or developer
runs `fa-bug-fix` for the change, and CI refuses the PR if the high-risk module
changed without a fresh, valid analysis.

## Self-test

[`evals/seeded-payments`](evals/seeded-payments) is a deliberately buggy
payments codebase with weak tests, a threat model, and past incident reports.
The eval is blind: the expected answers live in
[`evals/expected/seeded-payments.json`](evals/expected/seeded-payments.json) and are
not given to the agent under test.

```bash
python evals/run_eval.py \
  --analysis evals/results/seeded-payments-analysis.json
```

The checked-in analysis was produced by a separate agent from the skill and
fixture, then challenged and corrected by a separate skeptic pass. It found
**5/5 known defects** and used **5/5** of the seeded incidents. The final
analysis has six rows (five High, one Medium) after the skeptic corrections. See
[`evals/results.md`](evals/results.md) for the details. It is intentionally a
detection-only discovery transcript: High rows have open actions, no fixes are
claimed, and no test requirements or test evidence are part of the artifact. CI
validates it strictly while the eval still checks whether the seeded bugs and
incidents were found.

## Repository layout

```text
skills/fa-bug-fix/
  SKILL.md                 skill workflow
  data/                    the risk table and failure taxonomy
  references/              generated human-readable guides
  schema/                  JSON Schema for the living analysis
  scripts/                 scope, validation, stale check, review hashes, report, TDD handoff
  assets/github-actions/   diff-scoped PR gate template
  agents/                  independent skeptic prompt
tests/                     unit, fact, stale, scope, and CLI tests
evals/                     seeded bug/incident fixture and eval harness
.github/workflows/         repository CI
```

## Development

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python skills/fa-bug-fix/scripts/render_references.py --check
python evals/run_eval.py --analysis evals/results/seeded-payments-analysis.json
python skills/fa-bug-fix/scripts/export_scenarios.py \
  --analysis evals/results/seeded-payments-analysis.json --format md >/dev/null
```

Regenerate the guides after editing the risk table or taxonomy:

```bash
python skills/fa-bug-fix/scripts/render_references.py
```

## Limits

The validator checks that code facts and existing controls resolve and that
High/Medium rows have the required risk actions. It does not run tests,
mutation tests, or fault-injection cases, and it does not verify that a fix
works. Those steps belong to TDD and the project's normal verification. A fresh
skeptic pass remains necessary. Ratings are still judgments; the point of this
skill is that every judgment is tied to inspectable evidence and that test
design has concrete failure scenarios to cover.

## Credits

The facts-vs-decisions discipline, batching independent human questions with
recommendations, and the "no unlooked-up facts" completion rule are adapted
from the MIT-licensed [grilling skill](https://github.com/mattpocock/skills/blob/main/skills/productivity/grilling/SKILL.md)
in `mattpocock/skills`.

## License

MIT
