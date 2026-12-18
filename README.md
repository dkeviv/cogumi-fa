# cogumi-fa

[![CI](https://github.com/dkeviv/cogumi-fa/actions/workflows/ci.yml/badge.svg)](https://github.com/dkeviv/cogumi-fa/actions/workflows/ci.yml)

`fa-bug-fix` is a software failure-mode analysis skill. It finds the ways a
feature, change, module, or endpoint can break, rates the risk from evidence,
maps each serious failure mode to an executable check, fixes the bugs it can
prove, and keeps a living risk register that CI can enforce.

The method borrows the failure-chain discipline of FMEA, but the scope, rating
scales, evidence, and outputs are for software:

- **Scope comes from code:** the diff, modules, entry points, call paths,
  interfaces, data flows, trust boundaries, and the existing threat model.
- **Ratings come from evidence:** user/business impact, change and defect
  history, incident history, complexity, dependency age, production errors, and
  controls that actually exist.
- **Detection means caught before users are hurt:** tests, types, assertions,
  alerts, canaries, rollback, and verification that the control catches the
  failure.
- **The analysis is executable:** every High/Medium row maps to a named test,
  fault-injection case, or alert; every fix closes with before/after evidence.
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

3. The skill writes `.fa/analysis.json`, adds the missing tests/fault-injection
   cases/alerts, fixes confirmed bugs, records closure evidence, and runs the
   independent skeptic pass. It should not claim completion while High/Medium
   checks or evidence are missing.

4. Record a review and run the gate:

   ```bash
   export FA_SKILL=/path/to/cogumi-fa/skills/fa-bug-fix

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
| Controls and checks | Tests/alerts referenced as controls or existing checks must exist; planned checks need an open action |
| High rows | Must have an assigned action, a named check, and a detection control verified by `mutation_test` or `fault_injection` |
| Medium rows | Must have a named check and either an action or a time-boxed risk acceptance |
| Closing an action | Requires a named check and a failed-before/pass-after run record |
| Re-rating | Ratings may change only with closure evidence from a closed action |
| Occurrence assumptions | `assumed` needs confidence and a named human confirmation |
| Silent wrong answers | Must be at least as severe as the recorded visible-failure equivalent, and never below 8 |
| Threat model | Linked by reference; row threat references must resolve in the linked file |
| Staleness | Cited files are hashed at review time; a changed file blocks CI until reviewed and re-recorded |
| Diff scope | A PR that touches a high-risk module must update the analysis file |

## The single risk table

[`skills/fa-bug-fix/data/risk-table.json`](skills/fa-bug-fix/data/risk-table.json)
is the one policy for S/O/D scales, the silent-wrong floor, High-risk evidence,
and AP decisions. The Markdown guide is generated from it, and the scripts read
the same file. Never copy a second rating table into a report or another
document.

The table is explicitly **project-defined**. It is not presented as an
AIAG-VDA, ISO, or other official handbook table. RPN is retained only as a
secondary reporting column; Action Priority is primary. The test suite
enumerates all 1,000 S/O/D combinations and verifies that AP never drops when
any score rises and that severity 9–10 is never Low.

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
**5/5 known defects** and used **5/5** of the seeded incidents. The final draft
has six rows (five High, one Medium) after the skeptic corrections. See
[`evals/results.md`](evals/results.md) for the details. It is intentionally a
discovery transcript: its High rows are open actions, not claimed fixes, so CI
validates it with `--draft` while the eval still checks whether the seeded bugs
and incidents were found.

## Repository layout

```text
skills/fa-bug-fix/
  SKILL.md                 skill workflow
  data/                    the risk table and failure taxonomy
  references/              generated human-readable guides
  schema/                  JSON Schema for the living analysis
  scripts/                 scope, validation, stale check, review hashes, report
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
```

Regenerate the guides after editing the risk table or taxonomy:

```bash
python skills/fa-bug-fix/scripts/render_references.py
```

## Limits

The validator checks that evidence, code references, tests, alerts, and
recorded runs exist and are structurally complete. It does not itself run the
test suite, mutation tests, or fault-injection cases, and it cannot prove that
a test assertion is meaningful. A fresh skeptic pass and an actual execution
of the recorded evidence remain necessary. Ratings are still judgments; the
point of this skill is that every judgment is tied to inspectable evidence and
an executable check.

## License

MIT
