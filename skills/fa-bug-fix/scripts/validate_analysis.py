#!/usr/bin/env python3
"""Validate a fa-bug-fix analysis against its schema, risk table, and code.

Default mode is the CI/release gate: all evidence and action/check gates are
errors. Use --draft while an analysis is being built to downgrade missing
completeness evidence to warnings. Facts such as unresolved code references,
unverified closure claims, and rating changes without evidence remain errors in
both modes.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


sys.path.insert(0, str(Path(__file__).resolve().parent))
import fa_core  # noqa: E402


@dataclass
class Finding:
    code: str
    message: str
    row: Optional[str] = None
    level: str = "error"


class Validation:
    def __init__(
        self,
        analysis: Dict[str, Any],
        repo: Path,
        *,
        draft: bool = False,
        today: Optional[date] = None,
    ) -> None:
        self.analysis = analysis
        self.repo = repo
        self.draft = draft
        self.today = today or date.today()
        self.errors: List[Finding] = []
        self.warnings: List[Finding] = []
        self.risk_table = fa_core.load_risk_table()
        self.taxonomy = fa_core.load_taxonomy()

    def error(self, code: str, message: str, row: Optional[str] = None) -> None:
        self.errors.append(Finding(code=code, message=message, row=row, level="error"))

    def warn(self, code: str, message: str, row: Optional[str] = None) -> None:
        self.warnings.append(Finding(code=code, message=message, row=row, level="warning"))

    def gate(self, code: str, message: str, row: Optional[str] = None) -> None:
        """A completeness gate: an error in CI, a warning in draft mode."""
        if self.draft:
            self.warn(code, message, row)
        else:
            self.error(code, message, row)

    def run(self) -> Dict[str, Any]:
        if not self.repo.is_dir():
            self.error("REPO_MISSING", f"repository is not a directory: {self.repo}")
            return self.result([])
        if not self._schema_checks():
            return self.result([])
        self._risk_table_checks()
        self._scope_checks()
        self._ids_checks()
        self._stale_checks()
        self._row_checks()
        return self.result(self._priority_summary())

    def _schema_checks(self) -> bool:
        try:
            from jsonschema import Draft202012Validator, FormatChecker
        except ImportError:
            self.error(
                "DEPENDENCY_MISSING",
                "jsonschema is required: python -m pip install 'jsonschema>=4.23,<5'",
            )
            return False
        schema = fa_core.load_schema()
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        schema_errors = sorted(
            validator.iter_errors(self.analysis),
            key=lambda item: tuple(str(part) for part in item.absolute_path),
        )
        for error in schema_errors:
            path = ".".join(str(part) for part in error.absolute_path) or "$"
            self.error("SCHEMA", f"{path}: {error.message}")
        return not schema_errors

    def _risk_table_checks(self) -> None:
        configured = self.analysis["risk_table"]
        if configured["id"] != self.risk_table["table_id"]:
            self.error(
                "RISK_TABLE_ID",
                f"analysis uses risk table {configured['id']!r}, but the skill table is "
                f"{self.risk_table['table_id']!r}",
            )
        if configured["version"] != self.risk_table["version"]:
            self.error(
                "RISK_TABLE_VERSION",
                f"analysis uses risk table version {configured['version']!r}, but the "
                f"skill table is {self.risk_table['version']!r}",
            )

    def _scope_checks(self) -> None:
        scope = self.analysis["scope"]
        if scope["kind"] == "pull_request":
            for field in ("base_commit", "head_commit"):
                if not scope.get(field):
                    self.error(
                        "SCOPE_COMMIT_MISSING",
                        f"pull_request scope needs scope.{field}",
                    )
        if self.repo and fa_core.is_git_repo(self.repo):
            for field in ("base_commit", "head_commit"):
                commit = scope.get(field)
                if commit and not fa_core.includes_commit(self.repo, commit):
                    self.warn(
                        "SCOPE_COMMIT_UNKNOWN",
                        f"scope.{field} {commit} is not a commit in this git repository",
                    )
            reviewed_commit = self.analysis["review"].get("reviewed_commit")
            if reviewed_commit and not fa_core.includes_commit(self.repo, reviewed_commit):
                self.warn(
                    "REVIEW_COMMIT_UNKNOWN",
                    f"review.reviewed_commit {reviewed_commit} is not a commit in this repository",
                )
        for file_value in scope["files"]:
            try:
                fa_core.safe_repo_path(self.repo, file_value)
            except fa_core.FaError as exc:
                self.error("SCOPE_FILE", str(exc))
        for module in scope["structure"]["modules"]:
            try:
                fa_core.safe_repo_path(self.repo, module["path"])
            except fa_core.FaError as exc:
                self.error("SCOPE_MODULE", str(exc))

        threat = scope["threat_model"]
        threat_text: Optional[str] = None
        if threat["status"] == "linked":
            if not threat.get("file"):
                self.error(
                    "THREAT_MODEL_FILE_MISSING",
                    "scope.threat_model.status is linked but file is empty",
                )
            else:
                try:
                    path = fa_core.safe_repo_path(self.repo, threat["file"])
                    threat_text = fa_core.read_text(path)
                except fa_core.FaError as exc:
                    self.error("THREAT_MODEL_FILE_MISSING", str(exc))
                if threat_text is not None:
                    for reference in threat["references"]:
                        if reference not in threat_text:
                            self.error(
                                "THREAT_MODEL_REF_MISSING",
                                f"threat-model reference {reference!r} is not in "
                                f"{threat['file']}",
                            )
        else:
            if threat.get("file"):
                self.error(
                    "THREAT_MODEL_STATUS_FILE",
                    "scope.threat_model.status is not_present but file is set",
                )
            if threat["references"]:
                self.error(
                    "THREAT_MODEL_STATUS_REFS",
                    "scope.threat_model.status is not_present but references is non-empty",
                )

        for row in self.analysis["rows"]:
            if row["threat_refs"]:
                if threat["status"] != "linked":
                    self.error(
                        "THREAT_MODEL_NOT_LINKED",
                        "row has threat_refs but scope.threat_model is not linked",
                        row["id"],
                    )
                    continue
                for reference in row["threat_refs"]:
                    if reference not in threat["references"]:
                        self.error(
                            "THREAT_REF_NOT_LISTED",
                            f"row threat_ref {reference!r} is not listed in "
                            "scope.threat_model.references",
                            row["id"],
                        )
                    if threat.get("file") and threat_text is not None and reference not in threat_text:
                        self.error(
                            "THREAT_REF_MISSING",
                            f"row threat_ref {reference!r} is not in {threat['file']}",
                            row["id"],
                        )

    def _ids_checks(self) -> None:
        seen: Dict[str, str] = {}
        for kind, items in (
            ("row", self.analysis["rows"]),
            ("control", [c for row in self.analysis["rows"] for c in row["controls"]]),
            ("check", [c for row in self.analysis["rows"] for c in row["checks"]]),
            ("action", [a for row in self.analysis["rows"] for a in row["actions"]]),
        ):
            for item in items:
                item_id = item["id"]
                if item_id in seen:
                    self.error(
                        "DUPLICATE_ID",
                        f"{kind} id {item_id!r} is already used as {seen[item_id]}",
                        item_id if kind == "row" else None,
                    )
                seen[item_id] = kind

    def _stale_checks(self) -> None:
        for finding in fa_core.stale_findings(self.analysis, self.repo):
            rows = ", ".join(finding["rows"]) or "scope"
            if finding["status"] == "unrecorded":
                self.gate(
                    "STALE_UNRECORDED",
                    f"{finding['file']} is cited by {rows} but is not in "
                    "review.reviewed_blobs; run record_review.py after review",
                )
            else:
                self.gate(
                    "STALE_CODE_CHANGED",
                    f"{finding['file']} changed after the last recorded review "
                    f"(rows: {rows}); re-read the code and record the review again",
                )

    def _row_checks(self) -> None:
        scope_files = set(self.analysis["scope"]["files"])
        module_files = {
            module["path"] for module in self.analysis["scope"]["structure"]["modules"]
        }
        allowed_scope = scope_files | module_files
        for row in self.analysis["rows"]:
            row_id = row["id"]
            self._reference_checks(row)
            self._failure_mode_checks(row)
            self._severity_checks(row)
            self._occurrence_checks(row)
            self._detection_checks(row)
            self._check_mapping_checks(row)
            self._action_checks(row)
            self._rating_change_checks(row)
            self._acceptance_checks(row)
            row_files = {ref["file"] for ref in row["code_refs"]}
            if allowed_scope and not (row_files & allowed_scope):
                self.warn(
                    "ROW_OUTSIDE_SCOPE",
                    "no code_ref for this row is in scope.files or scope.structure.modules",
                    row_id,
                )

    def _reference_checks(self, row: Dict[str, Any]) -> None:
        row_id = row["id"]
        for index, ref in enumerate(row["code_refs"]):
            for message in fa_core.validate_artifact_ref(
                self.repo,
                ref,
                require_symbol=False,
                require_excerpt=True,
                label=f"{row_id}.code_refs[{index}]",
            ):
                self.error("CODE_REF", message, row_id)
            if not ref.get("symbol") and not ref.get("commit"):
                self.warn(
                    "CODE_REF_WEAK_LINK",
                    f"code_refs[{index}] cites {ref['file']} without a symbol or commit",
                    row_id,
                )
        checks = {check["id"]: check for check in row["checks"]}
        check_ids = set(checks)
        for action in row["actions"]:
            for check_id in action["check_ids"]:
                if check_id not in check_ids:
                    self.error(
                        "ACTION_CHECK_UNKNOWN",
                        f"action {action['id']} references unknown check {check_id}",
                        row_id,
                    )

        for control in row["controls"]:
            for message in fa_core.validate_artifact_ref(
                self.repo,
                control["ref"],
                require_symbol=True,
                require_excerpt=False,
                label=f"{row_id}.controls.{control['id']}",
            ):
                self.error("CONTROL_REF", message, row_id)
            evidence = control["evidence"]
            if evidence["status"] == "verified":
                if not evidence.get("run") or not evidence.get("result"):
                    self.error(
                        "CONTROL_EVIDENCE_INCOMPLETE",
                        f"control {control['id']} is verified but lacks a run or result",
                        row_id,
                    )
        for check in row["checks"]:
            if check["status"] == "exists":
                for message in fa_core.validate_artifact_ref(
                    self.repo,
                    check["ref"],
                    require_symbol=True,
                    require_excerpt=False,
                    label=f"{row_id}.checks.{check['id']}",
                ):
                    self.error("CHECK_REF", message, row_id)
            else:
                self._planned_reference_checks(check, row_id)

    def _planned_reference_checks(self, check: Dict[str, Any], row_id: str) -> None:
        file_value = check["ref"]["file"]
        raw = Path(file_value)
        if raw.is_absolute() or any(part == ".." for part in raw.parts):
            self.error(
                "CHECK_REF",
                f"{row_id}.checks.{check['id']}: planned path must be repository-relative "
                "and cannot traverse upward",
                row_id,
            )
        if not check["ref"].get("symbol"):
            self.error(
                "CHECK_REF",
                f"{row_id}.checks.{check['id']}: planned check needs a symbol",
                row_id,
            )

    def _failure_mode_checks(self, row: Dict[str, Any]) -> None:
        row_id = row["id"]
        guide_words = self.taxonomy["guide_words"]
        for guide_word in row["guide_words"]:
            if guide_word not in guide_words:
                self.error(
                    "UNKNOWN_GUIDE_WORD",
                    f"unknown guide word {guide_word!r}",
                    row_id,
                )
        if (
            row["failure_path"]["disposition"] == "silent_wrong"
            and row["severity_evidence"]["effect_class"] != "silent_wrong"
        ):
            self.warn(
                "SILENT_WRONG_CLASS_MISMATCH",
                "failure_path is silent_wrong but severity_evidence.effect_class is not",
                row_id,
            )

    def _severity_checks(self, row: Dict[str, Any]) -> None:
        row_id = row["id"]
        evidence = row["severity_evidence"]
        if evidence["effect_class"] != "silent_wrong":
            return
        floor = int(self.risk_table["severity"]["silent_wrong_rule"]["floor"])
        equivalent = evidence.get("equivalent_visible_failure_severity")
        if row["severity"] < floor:
            self.error(
                "SILENT_WRONG_FLOOR",
                f"silent wrong results must have severity >= {floor}; "
                f"got {row['severity']}",
                row_id,
            )
        if equivalent is None:
            self.error(
                "SILENT_WRONG_EQUIVALENT_MISSING",
                "record equivalent_visible_failure_severity for a silent wrong result",
                row_id,
            )
        elif row["severity"] < int(equivalent):
            self.error(
                "SILENT_WRONG_TOO_LOW",
                f"silent wrong result has S={row['severity']}, below its equivalent "
                f"visible failure S={equivalent}",
                row_id,
            )

    def _occurrence_checks(self, row: Dict[str, Any]) -> None:
        row_id = row["id"]
        evidence = row["occurrence_evidence"]
        allowed = set(self.risk_table["occurrence"]["evidence_signal_types"])
        for index, signal in enumerate(evidence["signals"]):
            if signal["type"] not in allowed:
                self.error(
                    "OCCURRENCE_UNKNOWN_SIGNAL",
                    f"signal {index} has type {signal['type']!r}; allowed: "
                    + ", ".join(sorted(allowed)),
                    row_id,
                )
        if evidence["human_confirmed"] and not evidence.get("confirmed_by"):
            self.error(
                "OCCURRENCE_CONFIRMER_MISSING",
                "human_confirmed is true but confirmed_by is empty",
                row_id,
            )
        if evidence["status"] == "assumed" and not (
            evidence.get("human_confirmed") and evidence.get("confirmed_by")
        ):
            self.gate(
                "OCCURRENCE_ASSUMPTION_UNCONFIRMED",
                "occurrence is assumed and needs a named human confirmation",
                row_id,
            )

    def _detection_checks(self, row: Dict[str, Any]) -> None:
        row_id = row["id"]
        controls = [control for control in row["controls"] if control["role"] == "detection"]
        if row["detection"] <= 7 and not controls:
            self.error(
                "DETECTION_CONTROL_MISSING",
                f"D={row['detection']} claims a pre-harm detection control but none is listed",
                row_id,
            )
        if row["detection"] == 10 and controls:
            self.error(
                "DETECTION_NONE_WITH_CONTROLS",
                "D=10 means no detection control; listed detection controls contradict it",
                row_id,
            )
        ap = fa_core.action_priority(
            {
                "severity": row["severity"],
                "occurrence": row["occurrence"],
                "detection": row["detection"],
            },
            self.risk_table,
        )
        if ap == self.risk_table["detection"]["high_risk_rule"]["ap"]:
            methods = set(self.risk_table["detection"]["high_risk_rule"]["methods"])
            verified = [
                control
                for control in controls
                if control["evidence"]["status"] == "verified"
                and control["evidence"]["method"] in methods
            ]
            if not verified:
                self.gate(
                    "HIGH_NEEDS_FAULT_EVIDENCE",
                    "High-AP row needs a detection control verified by "
                    "mutation_test or fault_injection",
                    row_id,
                )
            else:
                existing_checks = {
                    (check["ref"]["file"], check["ref"]["symbol"])
                    for check in row["checks"]
                    if check["status"] == "exists"
                }
                mapped = any(
                    (control["ref"]["file"], control["ref"]["symbol"]) in existing_checks
                    for control in verified
                )
                if not mapped:
                    self.gate(
                        "HIGH_FAULT_EVIDENCE_UNMAPPED",
                        "the verified mutation/fault control is not one of the row's "
                        "existing named checks",
                        row_id,
                    )

    def _check_mapping_checks(self, row: Dict[str, Any]) -> None:
        row_id = row["id"]
        ap = fa_core.action_priority(
            {
                "severity": row["severity"],
                "occurrence": row["occurrence"],
                "detection": row["detection"],
            },
            self.risk_table,
        )
        if ap in {"H", "M"} and not row["checks"]:
            self.gate(
                "HIGH_MEDIUM_NEEDS_CHECK",
                f"AP {ap} row must map to a named test, fault-injection case, or alert",
                row_id,
            )
        row_check_ids = {check["id"] for check in row["checks"]}
        for check in row["checks"]:
            if check["status"] != "planned":
                continue
            linked = any(
                action["status"] == "open" and check["id"] in action["check_ids"]
                for action in row["actions"]
            )
            if not linked:
                self.gate(
                    "PLANNED_CHECK_UNLINKED",
                    f"planned check {check['id']} must be referenced by an open action",
                    row_id,
                )
        for action in row["actions"]:
            if not action["check_ids"]:
                self.warn(
                    "ACTION_HAS_NO_CHECK",
                    f"action {action['id']} has no linked check; it cannot close with evidence",
                    row_id,
                )
            for check_id in action["check_ids"]:
                if check_id not in row_check_ids:
                    # Already reported by reference checks; keep this guard close to actions.
                    pass

    def _action_checks(self, row: Dict[str, Any]) -> None:
        row_id = row["id"]
        ap = fa_core.action_priority(
            {
                "severity": row["severity"],
                "occurrence": row["occurrence"],
                "detection": row["detection"],
            },
            self.risk_table,
        )
        if ap == "H" and not row["actions"]:
            self.gate(
                "HIGH_NEEDS_ACTION",
                "High-AP row must have an assigned action",
                row_id,
            )
        if ap == "M" and not row["actions"] and not row["risk_acceptance"]:
            self.gate(
                "MEDIUM_NEEDS_ACTION_OR_ACCEPTANCE",
                "Medium-AP row needs an action or a time-boxed risk acceptance",
                row_id,
            )
        checks = {check["id"]: check for check in row["checks"]}
        for action in row["actions"]:
            if action["status"] == "open" and action.get("closure_evidence"):
                self.warn(
                    "OPEN_ACTION_HAS_EVIDENCE",
                    f"open action {action['id']} has closure_evidence",
                    row_id,
                )
                continue
            if action["status"] != "closed":
                continue
            evidence = action.get("closure_evidence")
            if not evidence:
                self.error(
                    "CLOSED_ACTION_NO_EVIDENCE",
                    f"closed action {action['id']} has no closure evidence",
                    row_id,
                )
                continue
            check_id = evidence["check_id"]
            if check_id not in checks:
                self.error(
                    "CLOSED_ACTION_UNKNOWN_CHECK",
                    f"closure evidence references unknown check {check_id}",
                    row_id,
                )
                continue
            if check_id not in action["check_ids"]:
                self.error(
                    "CLOSED_ACTION_UNLINKED_CHECK",
                    f"closure check {check_id} is not in action {action['id']}.check_ids",
                    row_id,
                )
            if checks[check_id]["status"] != "exists":
                self.error(
                    "CLOSED_ACTION_PLANNED_CHECK",
                    f"closure evidence uses planned check {check_id}; it must exist",
                    row_id,
                )
        if ap == "H" and row["risk_acceptance"]:
            self.warn(
                "HIGH_RISK_ACCEPTANCE",
                "High-AP rows cannot satisfy the gate with acceptance; keep the action",
                row_id,
            )

    def _rating_change_checks(self, row: Dict[str, Any]) -> None:
        row_id = row["id"]
        current = {
            "severity": row["severity"],
            "occurrence": row["occurrence"],
            "detection": row["detection"],
        }
        if current == row["initial_ratings"]:
            if row.get("rating_change_evidence"):
                self.warn(
                    "RERATING_EVIDENCE_WITHOUT_CHANGE",
                    "rating_change_evidence is present but ratings equal initial_ratings",
                    row_id,
                )
            return
        evidence = row.get("rating_change_evidence")
        if not evidence:
            self.error(
                "RERATING_WITHOUT_EVIDENCE",
                "ratings differ from initial_ratings but rating_change_evidence is missing",
                row_id,
            )
            return
        actions = {action["id"]: action for action in row["actions"]}
        action = actions.get(evidence["action_id"])
        if not action:
            self.error(
                "RERATING_EVIDENCE_INVALID",
                f"rating_change_evidence names unknown action {evidence['action_id']}",
                row_id,
            )
            return
        if action["status"] != "closed" or not action.get("closure_evidence"):
            self.error(
                "RERATING_EVIDENCE_INVALID",
                f"rating_change_evidence action {action['id']} is not closed with evidence",
                row_id,
            )
            return
        closure = action["closure_evidence"]
        if closure["check_id"] != evidence["check_id"]:
            self.error(
                "RERATING_EVIDENCE_INVALID",
                "rating_change_evidence check_id does not match the action closure evidence",
                row_id,
            )
        checks = {check["id"]: check for check in row["checks"]}
        check = checks.get(evidence["check_id"])
        if not check or check["status"] != "exists":
            self.error(
                "RERATING_EVIDENCE_INVALID",
                "rating_change_evidence must reference an existing named check",
                row_id,
            )

    def _acceptance_checks(self, row: Dict[str, Any]) -> None:
        acceptance = row["risk_acceptance"]
        if not acceptance:
            return
        try:
            expires = date.fromisoformat(acceptance["expires_at"])
        except ValueError:
            self.error(
                "ACCEPTANCE_DATE",
                f"risk acceptance has invalid expires_at {acceptance['expires_at']!r}",
                row["id"],
            )
            return
        if expires < self.today:
            self.error(
                "ACCEPTANCE_EXPIRED",
                f"risk acceptance expired on {expires.isoformat()}",
                row["id"],
            )

    def _priority_summary(self) -> Dict[str, int]:
        summary: Dict[str, int] = {"H": 0, "M": 0, "L": 0}
        for row in self.analysis["rows"]:
            ratings = {
                "severity": row["severity"],
                "occurrence": row["occurrence"],
                "detection": row["detection"],
            }
            summary[fa_core.action_priority(ratings, self.risk_table)] += 1
        return summary

    def result(self, priority_summary: Sequence[Any]) -> Dict[str, Any]:
        return {
            "valid": not self.errors,
            "errors": [asdict(item) for item in self.errors],
            "warnings": [asdict(item) for item in self.warnings],
            "summary": {
                "rows": len(self.analysis.get("rows", [])),
                "errors": len(self.errors),
                "warnings": len(self.warnings),
                "action_priority": priority_summary,
                "draft": self.draft,
            },
        }


def print_text(result: Dict[str, Any]) -> None:
    print(
        f"rows: {result['summary']['rows']} | "
        f"errors: {result['summary']['errors']} | "
        f"warnings: {result['summary']['warnings']}"
    )
    for item in result["errors"]:
        row = f" [{item['row']}]" if item.get("row") else ""
        print(f"ERROR {item['code']}{row}: {item['message']}")
    for item in result["warnings"]:
        row = f" [{item['row']}]" if item.get("row") else ""
        print(f"WARN  {item['code']}{row}: {item['message']}")
    priority = result["summary"].get("action_priority")
    if isinstance(priority, dict) and any(k in priority for k in ("H", "M", "L")):
        print(
            "AP: "
            + " ".join(f"{level}={priority.get(level, 0)}" for level in ("H", "M", "L"))
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", required=True, help="analysis JSON to validate")
    parser.add_argument("--repo", default=".", help="repository root (default: .)")
    parser.add_argument(
        "--draft",
        action="store_true",
        help="downgrade missing-completeness gates to warnings; facts still fail",
    )
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument(
        "--today",
        help="override today's date (YYYY-MM-DD) for deterministic acceptance checks",
    )
    args = parser.parse_args()
    try:
        analysis = fa_core.load_json(Path(args.analysis))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read analysis: {exc}", file=sys.stderr)
        return 2
    try:
        today = date.fromisoformat(args.today) if args.today else None
    except ValueError:
        print(f"error: invalid --today: {args.today}", file=sys.stderr)
        return 2
    result = Validation(
        analysis,
        Path(args.repo).resolve(),
        draft=args.draft,
        today=today,
    ).run()
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print_text(result)
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
