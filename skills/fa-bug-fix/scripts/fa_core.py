#!/usr/bin/env python3
"""Shared code for the fa-bug-fix skill.

This module is intentionally standard-library only. It is imported by the
validation, report, review-recording, and evaluation scripts.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple


SKILL_DIR = Path(__file__).resolve().parent.parent
RISK_TABLE_PATH = SKILL_DIR / "data" / "risk-table.json"
TAXONOMY_PATH = SKILL_DIR / "data" / "failure-taxonomy.json"
SCHEMA_PATH = SKILL_DIR / "schema" / "risk-analysis.schema.json"
PLUGIN_PATH = SKILL_DIR / ".claude-plugin" / "plugin.json"


class FaError(Exception):
    """A user-facing validation or usage error."""


def load_json(path: Path) -> Any:
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_risk_table() -> Dict[str, Any]:
    return load_json(RISK_TABLE_PATH)


def load_taxonomy() -> Dict[str, Any]:
    return load_json(TAXONOMY_PATH)


def load_schema() -> Dict[str, Any]:
    return load_json(SCHEMA_PATH)


def skill_version() -> str:
    try:
        return str(load_json(PLUGIN_PATH).get("version", "0.0.0"))
    except (FileNotFoundError, json.JSONDecodeError):
        return "0.0.0"


def normalise_space(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _matches_when(condition: Dict[str, Any], ratings: Dict[str, int]) -> bool:
    if "all" in condition:
        return all(_matches_when(item, ratings) for item in condition["all"])
    if "any" in condition:
        return any(_matches_when(item, ratings) for item in condition["any"])
    score = condition.get("score")
    if score not in ratings:
        raise FaError(f"Unknown score in risk-table rule: {score!r}")
    if "gte" in condition:
        return ratings[score] >= condition["gte"]
    if "lte" in condition:
        return ratings[score] <= condition["lte"]
    if "eq" in condition:
        return ratings[score] == condition["eq"]
    raise FaError(f"Rule leaf has no comparator: {condition!r}")


def action_priority(
    ratings: Dict[str, int], table: Optional[Dict[str, Any]] = None
) -> str:
    """Return the AP level (H/M/L) from the single risk table."""
    table = table or load_risk_table()
    for rule in table["action_priority"]["rules"]:
        if _matches_when(rule["when"], ratings):
            return rule["priority"]
    return table["action_priority"]["fallback"]


def priority_rank(level: str, table: Optional[Dict[str, Any]] = None) -> int:
    table = table or load_risk_table()
    return int(table["action_priority"]["levels"][level]["rank"])


def rpn(ratings: Dict[str, int]) -> int:
    return (
        int(ratings["severity"])
        * int(ratings["occurrence"])
        * int(ratings["detection"])
    )


def priority_rank_map(table: Optional[Dict[str, Any]] = None) -> Dict[str, int]:
    table = table or load_risk_table()
    return {
        level: int(info["rank"])
        for level, info in table["action_priority"]["levels"].items()
    }


def git_blob_sha(data: bytes) -> str:
    """Return the git blob hash for bytes, without invoking git."""
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def file_blob_sha(path: Path) -> str:
    return git_blob_sha(Path(path).read_bytes())


def safe_repo_path(repo: Path, relative: str) -> Path:
    """Resolve a cited path and reject absolute paths, traversal, and directories."""
    repo = Path(repo).resolve()
    raw = Path(relative)
    if raw.is_absolute():
        raise FaError(f"Path must be relative to the repository: {relative!r}")
    if any(part == ".." for part in raw.parts):
        raise FaError(f"Path traversal is not allowed: {relative!r}")
    candidate = (repo / raw).resolve()
    try:
        candidate.relative_to(repo)
    except ValueError as exc:
        raise FaError(f"Path escapes the repository: {relative!r}") from exc
    if not candidate.is_file():
        raise FaError(f"Cited file does not exist: {relative}")
    return candidate


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _literal_name(target: ast.AST) -> Optional[str]:
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, (ast.Tuple, ast.List)):
        names = []
        for item in target.elts:
            name = _literal_name(item)
            if name:
                names.append(name)
        return names[0] if len(names) == 1 else None
    return None


def python_symbols(source: str) -> Optional[set]:
    """Collect defined Python names, including qualified class methods."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None

    found: set = set()

    def walk_body(body: Sequence[ast.AST], prefix: str) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qualified = f"{prefix}.{node.name}" if prefix else node.name
                found.add(qualified)
                found.add(node.name)
                walk_body(node.body, qualified)
            elif isinstance(node, ast.ClassDef):
                qualified = f"{prefix}.{node.name}" if prefix else node.name
                found.add(qualified)
                found.add(node.name)
                walk_body(node.body, qualified)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets: List[ast.AST] = []
                if isinstance(node, ast.Assign):
                    targets = list(node.targets)
                elif isinstance(node, ast.AnnAssign):
                    targets = [node.target]
                for target in targets:
                    name = _literal_name(target)
                    if name:
                        found.add(f"{prefix}.{name}" if prefix else name)
                        found.add(name)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    name = alias.asname or alias.name.split(".")[0]
                    found.add(name)
                    found.add(f"{prefix}.{name}" if prefix else name)
            else:
                for child in getattr(node, "body", []) or []:
                    if isinstance(child, ast.AST):
                        walk_body([child], prefix)

    walk_body(tree.body, "")
    return found


def symbol_exists(source: str, symbol: str, suffix: str) -> bool:
    """Check that a symbol exists in the cited file.

    Python files are parsed with the AST. Other files use a word-boundary
    search on the final component, which works for tests and alert identifiers
    across languages and config formats.
    """
    if suffix == ".py":
        names = python_symbols(source)
        if names is not None:
            if symbol in names:
                return True
            if "." in symbol and symbol.split(".")[-1] in names:
                return True
            return False
    if symbol in source:
        return True
    tail = symbol.split(".")[-1]
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(tail)}(?![A-Za-z0-9_])", source) is not None


def validate_artifact_ref(
    repo: Path,
    ref: Dict[str, Any],
    *,
    require_symbol: bool,
    require_excerpt: bool = False,
    label: str = "reference",
) -> List[str]:
    """Validate a file/symbol/excerpt reference and return error messages."""
    errors: List[str] = []
    file_value = ref.get("file")
    if not isinstance(file_value, str) or not file_value:
        return [f"{label}: missing file"]
    try:
        path = safe_repo_path(repo, file_value)
    except FaError as exc:
        return [f"{label}: {exc}"]
    source = read_text(path)
    symbol = ref.get("symbol")
    if require_symbol and not symbol:
        errors.append(f"{label}: symbol is required for {file_value}")
    if symbol:
        if not symbol_exists(source, symbol, path.suffix.lower()):
            errors.append(
                f"{label}: symbol {symbol!r} was not found in {file_value}"
            )
    excerpt = ref.get("excerpt")
    if require_excerpt:
        if not isinstance(excerpt, str) or not normalise_space(excerpt):
            errors.append(f"{label}: an exact source excerpt is required")
        elif normalise_space(excerpt) not in normalise_space(source):
            errors.append(
                f"{label}: excerpt does not occur in {file_value}; "
                "cite code that was actually read"
            )
    elif excerpt:
        if normalise_space(excerpt) not in normalise_space(source):
            errors.append(
                f"{label}: excerpt does not occur in {file_value}"
            )
    return errors


def iter_citations(analysis: Dict[str, Any]) -> Iterator[Tuple[str, str, Optional[str]]]:
    """Yield (file, where, row_id) for every file the analysis cites."""
    scope = analysis.get("scope", {})
    for file_value in scope.get("files", []) or []:
        yield file_value, "scope.files", None
    structure = scope.get("structure", {}) or {}
    for module in structure.get("modules", []) or []:
        if isinstance(module, dict) and module.get("path"):
            yield str(module["path"]), "scope.structure.modules", None
    threat_model = scope.get("threat_model", {}) or {}
    if threat_model.get("status") == "linked" and threat_model.get("file"):
        yield str(threat_model["file"]), "scope.threat_model.file", None

    for row in analysis.get("rows", []) or []:
        row_id = row.get("id")
        for ref in row.get("code_refs", []) or []:
            if ref.get("file"):
                yield str(ref["file"]), f"{row_id}.code_refs", row_id
        for control in row.get("controls", []) or []:
            ref = control.get("ref", {}) or {}
            if ref.get("file"):
                yield str(ref["file"]), f"{row_id}.controls.{control.get('id')}", row_id
        for check in row.get("checks", []) or []:
            if check.get("status") != "exists":
                continue
            ref = check.get("ref", {}) or {}
            if ref.get("file"):
                yield str(ref["file"]), f"{row_id}.checks.{check.get('id')}", row_id


def cited_files(analysis: Dict[str, Any]) -> List[str]:
    return sorted({file_value for file_value, _, _ in iter_citations(analysis)})


def rows_citing_file(analysis: Dict[str, Any], file_value: str) -> List[str]:
    row_ids: List[str] = []
    for cited, _, row_id in iter_citations(analysis):
        if cited == file_value and row_id and row_id not in row_ids:
            row_ids.append(row_id)
    return row_ids


def stale_findings(
    analysis: Dict[str, Any], repo: Path
) -> List[Dict[str, Any]]:
    """Compare the reviewed blob hashes with the files currently on disk."""
    reviewed = (analysis.get("review", {}) or {}).get("reviewed_blobs", {}) or {}
    findings: List[Dict[str, Any]] = []
    for file_value in cited_files(analysis):
        try:
            path = safe_repo_path(repo, file_value)
        except FaError:
            continue  # handled as a reference error elsewhere
        current = file_blob_sha(path)
        recorded = reviewed.get(file_value)
        if recorded is None:
            findings.append(
                {
                    "file": file_value,
                    "status": "unrecorded",
                    "rows": rows_citing_file(analysis, file_value),
                    "message": "not present in review.reviewed_blobs",
                }
            )
        elif recorded != current:
            findings.append(
                {
                    "file": file_value,
                    "status": "changed",
                    "rows": rows_citing_file(analysis, file_value),
                    "recorded": recorded,
                    "current": current,
                    "message": "file changed after the last recorded review",
                }
            )
    return findings


def git_output(repo: Path, args: Sequence[str]) -> Optional[str]:
    try:
        completed = subprocess.run(
            ["git", "-C", str(repo), *args],
            check=True,
            capture_output=True,
            text=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None
    return completed.stdout.strip()


def is_git_repo(repo: Path) -> bool:
    return git_output(repo, ["rev-parse", "--is-inside-work-tree"]) == "true"


def includes_commit(repo: Path, commit: str) -> bool:
    if not commit:
        return True
    return git_output(repo, ["cat-file", "-e", f"{commit}^{{commit}}"]) is not None


def glob_to_regex(pattern: str) -> re.Pattern:
    """Convert a repository-relative glob supporting **, *, and ? to a regex."""
    i = 0
    out = "^"
    while i < len(pattern):
        char = pattern[i]
        if char == "*":
            if i + 1 < len(pattern) and pattern[i + 1] == "*":
                i += 2
                if i < len(pattern) and pattern[i] == "/":
                    i += 1
                out += ".*"
                continue
            out += "[^/]*"
        elif char == "?":
            out += "[^/]"
        else:
            out += re.escape(char)
        i += 1
    return re.compile(out + "$")
