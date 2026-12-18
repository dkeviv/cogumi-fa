#!/usr/bin/env python3
"""Compute a diff-scoped fa-bug-fix trigger for high-risk modules.

The gate answers two questions:
  1. Does this change touch a configured high-risk module?
  2. If yes, was the living analysis updated in the same change?

It is deliberately a trigger and integrity check, not a bug finder. The
fa-bug-fix workflow does the analysis and writes the named checks/evidence.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


sys.path.insert(0, str(Path(__file__).resolve().parent))
import fa_core  # noqa: E402


def git(args: List[str], repo: Path) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout


def require_commit(repo: Path, ref: str) -> str:
    try:
        return git(["rev-parse", "--verify", f"{ref}^{{commit}}"], repo).strip()
    except subprocess.CalledProcessError as exc:
        raise fa_core.FaError(
            f"git ref {ref!r} does not resolve to a commit: {exc.stderr.strip()}"
        ) from exc


def load_config(path: Path, repo: Path) -> Dict[str, Any]:
    config = fa_core.load_json(path)
    if not isinstance(config, dict):
        raise fa_core.FaError("config must be a JSON object")
    if not config.get("analysis_file"):
        raise fa_core.FaError("config.analysis_file is required")
    modules = config.get("high_risk_modules")
    if not isinstance(modules, list) or not modules:
        raise fa_core.FaError("config.high_risk_modules must be a non-empty list")
    for index, module in enumerate(modules):
        if not isinstance(module, dict):
            raise fa_core.FaError(f"high_risk_modules[{index}] must be an object")
        if not module.get("name"):
            raise fa_core.FaError(f"high_risk_modules[{index}].name is required")
        paths = module.get("paths")
        if not isinstance(paths, list) or not paths:
            raise fa_core.FaError(
                f"high_risk_modules[{index}].paths must be a non-empty list"
            )
        for pattern in paths:
            if not isinstance(pattern, str) or not pattern:
                raise fa_core.FaError(
                    f"high_risk_modules[{index}].paths entries must be non-empty strings"
                )
    return config


def setup(repo: Path, config_path: Path) -> tuple[Dict[str, Any], Path]:
    config = load_config(config_path, repo)
    return config, config_path


def compute(
    repo: Path,
    config: Dict[str, Any],
    base_ref: str,
    head_ref: str,
) -> Dict[str, Any]:
    base = require_commit(repo, base_ref)
    head = require_commit(repo, head_ref)
    merge_base = git(["merge-base", base, head], repo).strip()
    changed = [
        line
        for line in git(["diff", "--name-only", merge_base, head], repo).splitlines()
        if line.strip()
    ]
    matched_modules = []
    for module in config["high_risk_modules"]:
        compiled = [(pattern, fa_core.glob_to_regex(pattern)) for pattern in module["paths"]]
        matched = [
            path
            for path in changed
            if any(regex.match(path) for _, regex in compiled)
        ]
        if matched:
            matched_modules.append(
                {
                    "name": module["name"],
                    "matched_files": matched,
                }
            )

    analysis_file = str(config["analysis_file"])
    analysis_changed = analysis_file in changed
    threat_model_path: Optional[str] = config.get("threat_model")
    threat_model = None
    if threat_model_path:
        try:
            fa_core.safe_repo_path(repo, threat_model_path)
            exists = True
        except fa_core.FaError:
            exists = False
        threat_model = {"path": threat_model_path, "exists": exists}

    return {
        "base": base,
        "head": head,
        "merge_base": merge_base,
        "changed_files": changed,
        "triggered": bool(matched_modules),
        "high_risk_modules": matched_modules,
        "analysis_file": analysis_file,
        "analysis_changed": analysis_changed,
        "threat_model": threat_model,
        "config": str(config.get("_path", "")),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", help="repository root (default: .)")
    parser.add_argument(
        "--config",
        default=".fa/fa-config.json",
        help="path to the fa-bug-fix config (default: .fa/fa-config.json)",
    )
    parser.add_argument("--base", help="base git ref (required)")
    parser.add_argument("--head", default="HEAD", help="head git ref (default: HEAD)")
    parser.add_argument("--output", help="write the JSON result to this file")
    parser.add_argument(
        "--require-analysis-change",
        action="store_true",
        help="fail when a high-risk module changed but the analysis file did not",
    )
    args = parser.parse_args()
    repo = Path(args.repo).resolve()
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = (repo / config_path).resolve()
    if not args.base:
        print("error: --base is required (for example origin/main)", file=sys.stderr)
        return 2
    try:
        if not fa_core.is_git_repo(repo):
            raise fa_core.FaError(f"{repo} is not a git repository")
        config, _ = setup(repo, config_path)
        try:
            config["_path"] = str(config_path.relative_to(repo))
        except ValueError:
            config["_path"] = str(config_path)
        result = compute(repo, config, args.base, args.head)
    except (OSError, json.JSONDecodeError, fa_core.FaError, subprocess.CalledProcessError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        output = Path(args.output)
        if not output.is_absolute():
            output = repo / output
        output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)

    if result["triggered"]:
        names = ", ".join(module["name"] for module in result["high_risk_modules"])
        print(
            f"fa-bug-fix: change touches high-risk module(s): {names}",
            file=sys.stderr,
        )
        if args.require_analysis_change and not result["analysis_changed"]:
            print(
                f"fa-bug-fix: {result['analysis_file']} was not updated in this change",
                file=sys.stderr,
            )
            return 1
    else:
        print("fa-bug-fix: no configured high-risk module changed", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
