---
name: fa-bug-fix
description: Use when identifying how a software feature, change, module, or release can fail; when performing failure mode and effects analysis (FMEA) on code; when auditing a PR for bugs, silent wrong results, races, duplicate effects, retries, data loss, security failures, dependency or configuration risk; or when building or reviewing a living, evidence-backed risk register with tests, alerts, CI gates, and stale-row detection.
---

# FA Bug Fix

Find the ways software can fail, prove which ones are real, fix them, and keep
the analysis tied to the code it describes. This is a software failure-mode
analysis skill, not a design checklist or an interview.

The deliverable is a schema-validated JSON risk register at `.fa/analysis.json`
plus the fixes and executable checks that prove the result. The skill's rating
policy lives in one data file: [`data/risk-table.json`](data/risk-table.json).
RPN is a secondary reporting column only; Action Priority (AP) is primary.

## Scripts

Scripts are in this skill's `scripts/` directory. In the examples below run
them from the repository being analyzed, with the target repo as `--repo`.
Install the one dependency with `python -m pip install 'jsonschema>=4.23,<5'`.
If the skill is installed outside the repo, use its absolute script paths.

| Script | Purpose |
|---|---|
| `scope_change.py` | Derive a diff-scoped trigger from high-risk modules and require an analysis update |
| `record_review.py` | Hash every cited file after a real review, enabling stale-row detection |
| `validate_analysis.py` | Schema, fact, evidence, action, check, rating, and stale checks; CI gate |
| `check_stale.py` | Focused stale-file report |
| `render_report.py` | Markdown risk register with AP primary and RPN secondary |
| `render_references.py` | Regenerate the rating guide and failure taxonomy from data |

## 1. Derive the scope from code

Do not start with a workshop or an interview. The repository is the source of
truth for scope, structure, and interfaces.

- If a PR or change triggered the work, get the changed files and high-risk
  module matches:
  `python scripts/scope_change.py --repo . --config .fa/fa-config.json --base <base> --head <head>`.
  Use the output's `changed_files`, `high_risk_modules`, and `threat_model`
  fields. The script is a trigger, not the analysis.
- Read the changed code and follow it outward: imports, call sites, route or
  handler registration, queue producers and consumers, database reads/writes,
  cache and index updates, retries, feature flags, and deployed configuration.
- Record the structure in the JSON: modules, entry points, call paths,
  interfaces, data flows, and trust boundaries. Do not infer a call graph from
  filenames; follow real symbols.
- Scope one analysis to one change, module, endpoint, or service. Prefer a PR
  or small module. If the blast radius would include auth, money, personal
  data, or a shared datastore, include the callers and consumers in the
  structure even when they are outside the diff.
- Find the repository's threat model and link it by reference. Do not copy the
  threat model into this file. Record threat-model references on rows that
  cross a trust boundary. If no threat model exists, record that fact in
  `scope.threat_model`; do not invent one.

`scope.kind` is `pull_request`, `change`, `module`, `endpoint`, or `service`.
For a pull request, record both `base_commit` and `head_commit`.

## 2. Enumerate failures from the function, not from a generic list

State each row's expected function and its software invariant first. Then use
the guide words in [`references/failure-taxonomy.md`](references/failure-taxonomy.md):
omission, wrong value, wrong timing, duplicate, out of order, stale, partial
failure, retry storm, race condition, resource exhaustion, malformed input,
config drift, dependency failure, plus the security and state words there.

For each function, ask what can make it fail, what the user and business
experience, what engineering cause produces it, and what code path triggers it.
For each row, record:

- a failure chain from function to failure mode to effect to cause;
- the guide word or words that produced it;
- whether the path fails **open** (permits, exposes, or continues unsafely),
  fails **closed** (denies/blocks while preserving the invariant), degrades,
  silently returns a wrong answer, or leaves partial state;
- the blast radius from request to cross-system; and
- code references with an exact excerpt, plus a symbol and/or commit.

Only cite code you opened in this session. The validator checks that every
excerpt and symbol really exists. Do not add a row for a file, symbol, test,
alert, or incident you have not read.

Use the failure taxonomy as a lens, not as proof. Missing rows are as important
as ratings. Include missed-path questions in the independent skeptic pass.

## 3. Rate from evidence

Read [`references/rating-guide.md`](references/rating-guide.md) for the current
scales. Never recreate the scales or the AP matrix in another document; the
Markdown guide is generated from the one risk table.

### Severity (what the bug does to users and the business)

Use user outcomes, money, access, privacy, data integrity, outage scope, and
whether the outcome can be undone. Do not use comfort or code-quality language.
For `silent_wrong`, set `equivalent_visible_failure_severity` for the same
failure if it had surfaced as a crash or failed operation. The final severity
must be at least that value and at least the table's floor of 8. This rule is
automated.

### Occurrence (from signals, never from mood)

Collect concrete signals and name their sources: change frequency, past bugs
or regression commits, incident history and postmortems, complexity/concurrency
or shared state, dependency age and maintenance, and production error or retry
rates. Useful commands include `git log -- <path>`,
`git log -S '<symbol>' -- <path>`, and searches of incident/postmortem files.

If the evidence is unavailable, set `occurrence_evidence.status` to `assumed`,
record the confidence and the proxy signals used, and stop for a named human
confirmation. Record their name in `confirmed_by`. Never invent metrics,
incident counts, or past bugs. An unconfirmed assumption fails the strict gate.

### Detection (only controls that exist)

Rate from real controls in the code or deployed configuration: tests that hit
the failure path, type checks, assertions, alerts, canary releases, rollback,
validation, and configuration guards. A future control belongs in an action;
it cannot lower D. Record each control's file and symbol.

D 8-9 describe after-the-fact discovery (user reports, incident response,
reconciliation, or audit), not a pre-harm control. They are honest ratings, but
they do not satisfy the High-risk evidence rule, which requires a verified
pre-harm detection control.

For every **High-AP** row, run a mutation test or fault-injection case that
proves the detection control catches the failure path. Record the run command
and result in that control's evidence. A High row without this verified
evidence fails the gate. Do not call a test "mutation tested" or "fault
injected" without running it; if it cannot be run, leave the row open and say
so. The verified control must be one of the row's existing named checks; a
planned test cannot back a High rating.

## 4. Map risk to named executable checks

Every High- or Medium-AP row must map to a named test, fault-injection case, or
alert in `checks`. A check records its kind, status (`exists` or `planned`),
file, and symbol. Existing checks are verified by the validator. A planned
check is allowed only when an open action names it and commits to creating it.

Do not map a row to a happy-path test that never asserts the failure. Say what
the check proves. For security rows, link the relevant threat-model reference.

## 5. Fix and close the loop

For each confirmed bug:

1. Create a test that reproduces the failure and watch it fail.
2. Record the test as a check; if it does not exist yet, mark it planned and
   attach it to an open action.
3. Apply the smallest fix that preserves the function.
4. Run the test. Record `closure_evidence` with the command, the failed-before
   and passed-after results, the date, and the check id.
5. For High rows, rerun the mutation/fault-injection control and record it.
6. If the ratings change, record `rating_change_evidence` linked to the closed
   action and its existing check. A rating change without that evidence fails.

If you cannot prove the fix, leave the action open and the row unresolved.
Do not mark a High row done because a fix is plausible. Do not record a fake
`failed_before_fix` or `passed_after_fix` result.

High rows need an assigned action. Medium rows need an action or a time-boxed
risk acceptance with an owner, rationale, and future expiry. Low rows need no
action. Closing any action requires evidence.

## 6. Run the independent skeptic

Before declaring the analysis complete, use a **separate agent or fresh
session** with [`agents/fa-skeptic.md`](agents/fa-skeptic.md). It must not be
the agent that wrote the ratings. Ask it to challenge:

- missed failure modes from the call graph, interfaces, data flows, and trust
  boundaries;
- severity especially for silent wrong answers, data loss, privacy, money,
  access, and irreversible outcomes;
- occurrence evidence, invented or unsupported claims, and unconfirmed
  assumptions;
- detection optimism: tests that do not hit the failure path, weak
  assertions, alerts without an owner, mutation/fault evidence that was never
  run;
- fail-open versus fail-closed behavior and underestimated blast radius;
- missing named checks, weak actions, unsupported closure, and stale rows.

Fix what it finds and revalidate. If no independent agent is available, do not
claim the skeptic pass happened; record the limitation.

## 7. Keep the file alive and let CI enforce it

- Write `.fa/analysis.json` with the schema in
  [`schema/risk-analysis.schema.json`](schema/risk-analysis.schema.json).
- After the final review, run `python scripts/record_review.py --analysis
  .fa/analysis.json --repo . --reviewer "<person or agent>"`. This records the
  exact file hashes reviewed. If cited code changes later, the row is stale
  until reviewed and hashed again.
- Run `python scripts/validate_analysis.py --analysis .fa/analysis.json
  --repo .` as the strict CI gate. It validates the schema, risk table, every
  code/control/check/alert reference, excerpt, symbol, High evidence, named
  checks, actions, closure evidence, reratings, threat-model links, and stale
  hashes.
- Use `--draft` only while building the analysis. Draft downgrades missing
  completeness gates to warnings but never downgrades facts such as unresolved
  references, missing closure evidence, or an unsupported rerating.
- Use the diff trigger from step 1 on PRs that touch high-risk modules, and
  fail if the analysis file was not updated. Combine it with
  `validate_analysis.py` in CI. See
  [`assets/github-actions/fa-pr-gate.yml`](assets/github-actions/fa-pr-gate.yml).
- The scoring report, if needed, is
  `python scripts/render_report.py --analysis .fa/analysis.json`. It shows AP
  first and RPN only as a secondary column.

`record_review.py` hashes the files you say you reviewed. It does not prove
that a human read them. Record a review only after the code and evidence have
actually been checked.

## Configuration

The default config is `.fa/fa-config.json`:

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

If it is missing, infer candidate high-risk modules from the code and existing
security boundaries, create the config, and state the choice. Do not block on
an interview about paths. Do not widen or narrow the high-risk set silently
after findings start appearing.

## Quality bar

- One risk table, read by the scripts and rendered into the guide.
- Action Priority is primary; RPN is secondary.
- Every row cites code that was read; every excerpt and symbol resolves.
- Every High/Medium row maps to a named check.
- High rows have an action and verified mutation/fault-injection evidence.
- Ratings change only with closure evidence.
- Assumed occurrence is flagged with confidence and confirmed by a named human.
- Silent wrong answers are at least as severe as their visible equivalent and
  never below 8.
- The threat model is linked, not duplicated.
- Manufacturing workflow steps and non-software rating language are out of
  scope.
- The file is valid JSON, schema-valid, review-hashed, and current.

## Red flags

- A rating with no code, history, incident, or control evidence.
- "Assumed", "probably", or an invented incident count in a final analysis.
- A High row whose only "test" is planned, skipped, flaky, or asserts nothing
  about the failure path.
- "It cannot happen" without a cited prevention control.
- A search for only the known bug instead of the paths around it.
- Fixing the bug and lowering the rating without a failed-before/pass-after
  record.
- An analysis file that has not been rehashed after code changes.
- Another Markdown table of S/O/D values that disagrees with the risk table.
