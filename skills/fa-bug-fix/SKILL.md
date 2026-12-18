---
name: fa-bug-fix
description: Use when identifying how a software feature, change, module, or release can fail; when performing software failure mode and effects analysis (FMEA) on code; when auditing a PR for bugs, silent wrong results, races, duplicate effects, retries, stale data, security, dependency, or configuration risk; when building a living evidence-backed risk register; or when designing tests and wanting to make sure they cover the real failure scenarios.
---

# FA Bug Fix

Find the ways software can fail, prove which ones are real, rate them from
evidence, and keep the analysis tied to the code it describes. This is a
software failure-mode analysis skill. It does not own test design or test
execution.

Tests belong to the separate TDD workflow. Use this skill before or during test
design to expose failure scenarios and invariants, then hand those scenarios to
TDD. Do not create tests, invent test names, or require new test evidence here.

The deliverable is a schema-validated JSON risk register at `.fa/analysis.json`.
An optional scenario export exists for the TDD handoff. The skill's rating policy
lives in one data file: [`data/risk-table.json`](data/risk-table.json). RPN is a
secondary reporting column only; Action Priority (AP) is primary.

## Scripts

Scripts are in this skill's `scripts/` directory. In the examples below run
them from the repository being analyzed, with the target repo as `--repo`.
Install the one dependency with `python -m pip install 'jsonschema>=4.23,<5'`.
If the skill is installed outside the repo, use its absolute script paths.

| Script | Purpose |
|---|---|
| `scope_change.py` | Derive a diff-scoped trigger from high-risk modules and require an analysis update |
| `record_review.py` | Hash every cited file after a real review, enabling stale-row detection |
| `validate_analysis.py` | Schema, fact, rating, action, assumption, and stale checks; CI gate |
| `check_stale.py` | Focused stale-file report |
| `render_report.py` | Markdown risk register with AP primary and RPN secondary |
| `export_scenarios.py` | Export failure scenarios and invariants for the separate TDD workflow |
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

## 2. Separate facts from decisions

Repository facts are the skill's job. Look them up from the code, tests,
configuration, git history, incidents, postmortems, dependency metadata, and
existing controls. Use commands or a fresh-context helper rather than asking the
user to answer something the environment can prove.

Decisions are the human's job. Ask only for what the repository cannot settle:
business impact, risk acceptance, a human confirmation of an assumed external
fact, or permission to apply an irreversible/high-impact fix. Batch independent
questions in one round and give each a recommended answer. Do not ask a question
whose answer depends on an unsettled question in the same round.

Never mark a code or repository fact `assumed`. Assumptions are only for
unobservable external facts such as production frequency, business impact, or
incident history that is genuinely missing. If an answer needs telemetry or a
prototype, do not keep questioning the user: mark the limit, lower confidence,
or recommend instrumentation. Do not give the user a menu of code facts to
choose from.

Before applying fixes or accepting residual risk on high-impact systems, present
the analysis and proposed remedy and wait for confirmation. The default analysis
is read-only.

## 3. Enumerate failures from the function, not from a generic list

State each row's expected function and its software invariant first. Then use
the guide words in [`references/failure-taxonomy.md`](references/failure-taxonomy.md):
omission, wrong value, wrong timing, duplicate, out of order, stale, partial
failure, retry storm, race condition, resource exhaustion, malformed input,
config drift, dependency failure, plus the security and state words there.

Treat each in-scope function, interface, and data flow as a branch. Check the
applicable guide words against each branch; do not silently skip a branch you
did not examine. Record unexamined or conditional branches in `limitations`
rather than presenting them as cleared.

For each failure mode, record:

- a failure chain from function to failure mode to effect to cause;
- the guide word or words that produced it;
- whether the path fails **open** (permits, exposes, or continues unsafely),
  fails **closed** (denies/blocks while preserving the invariant), degrades,
  silently returns a wrong answer, or leaves partial state;
- the blast radius from request to cross-system; and
- code references with an exact excerpt, plus a symbol and/or commit.

Only cite code you opened in this session. The validator checks that every
excerpt and symbol really exists. Do not add a row for a file, symbol, or
control you have not read.

Use the failure taxonomy as a lens, not as proof. Missing rows are as important
as ratings. Include missed-path questions in the independent skeptic pass.

## 4. Rate from evidence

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

If an external fact is unavailable, set `occurrence_evidence.status` to
`assumed`, record the confidence and the proxy signals used, and stop for a
named human confirmation. Record their name in `confirmed_by`. Never invent
metrics, incident counts, or past bugs. An unconfirmed assumption fails the
strict gate. Code facts are never assumed.

### Detection (only controls that already exist)

Rate from real controls that are already present: tests that hit the failure
path, type checks, assertions, alerts, canary releases, rollback, validation,
and configuration guards. A test counts only if it already exists; creating
tests, mutation tests, or fault injection belongs to the separate TDD workflow.
A future control belongs in an action and cannot lower D. Record each control's
file and symbol.

D 8-9 describe after-the-fact discovery (user reports, incident response,
reconciliation, or audit), not a pre-harm control. D 10 means there is no such
discovery path or control. Do not fabricate a detection control to make a row
look safer.

## 5. Fixes and the TDD handoff

The default behavior is analysis only: do not modify application code or tests.
If the user asks for a fix, apply the smallest code change that preserves the
function, but still do not create tests or invent test names. Verification belongs to
the project's TDD or verification workflow.

- High-AP rows need an assigned risk-reducing action.
- Medium-AP rows need an action or a time-boxed risk acceptance with an owner,
  rationale, and future expiry.
- Low rows need no action.
- Actions are proposed or owned fixes. They are not test cases, and this skill
  does not record test results or claim verification.

When the user wants test design, export the failure scenarios:

```bash
python scripts/export_scenarios.py --analysis .fa/analysis.json --format md
```

The export contains failure modes, triggers, expected invariants, existing
controls, and open gaps, not test code. TDD turns those scenarios into tests.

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
- detection optimism: controls or tests that do not hit the failure path,
  weak assertions, alerts without an owner, or claimed evidence that was
  never run;
- fail-open versus fail-closed behavior and underestimated blast radius;
- accidental TDD ownership, test-name requirements, or test-based gates; and
- missing actions, unsupported risk acceptance, and stale rows.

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
  --repo .` as the strict CI gate. It validates the schema, risk table, code
  and control references, excerpts, symbols, occurrence assumptions, High/Medium
  risk actions, threat-model links, and stale hashes. It does not require,
  generate, or run tests.
- Use `--draft` only while building the analysis. Draft downgrades missing risk
  actions, unconfirmed assumptions, and stale review data to warnings but never
  downgrades facts such as unresolved references or contradictory ratings.
- Use the diff trigger from step 1 on PRs that touch high-risk modules, and
  fail if the analysis file was not updated. Combine it with
  `validate_analysis.py` in CI. See
  [`assets/github-actions/fa-pr-gate.yml`](assets/github-actions/fa-pr-gate.yml).
- The scoring report is
  `python scripts/render_report.py --analysis .fa/analysis.json`. It shows AP
  first and RPN only as a secondary column.
- The TDD handoff is
  `python scripts/export_scenarios.py --analysis .fa/analysis.json --format md`.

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
- Code and repository facts are looked up, never assumed.
- Human decisions are batched with recommendations after fact-finding.
- Every High row has a risk action; every Medium row has an action or time-boxed
  risk acceptance.
- Existing controls are cited, not invented. Tests are used as evidence only if
  they already exist.
- No test code, newly invented test names, test commands, or test-result
  evidence is required or generated.
- Assumed occurrence is flagged with confidence and confirmed by a named human.
- Silent wrong answers are at least as severe as their visible equivalent and
  never below 8.
- The threat model is linked, not duplicated.
- TDD handoff scenarios are available for test design.
- Manufacturing workflow steps and non-software rating language are out of
  scope.
- The file is valid JSON, schema-valid, review-hashed, and current.

## Red flags

- A rating with no code, history, incident, or control evidence.
- A code fact marked `assumed`, or a question to the user that the repository
  could answer.
- "Assumed", "probably", or an invented incident count presented as fact.
- A newly invented test name, a test requirement, or a mutation-test gate
  leaking into this skill's output or CI.
- Writing tests or test code while running this skill.
- "It cannot happen" without a cited prevention control.
- A search for only the known bug instead of the paths around it.
- An analysis file that has not been rehashed after code changes.
- Another Markdown table of S/O/D values that disagrees with the risk table.
