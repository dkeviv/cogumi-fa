#!/usr/bin/env python3
"""Export fa-bug-fix failure modes as TDD-handoff scenarios.

This is the boundary between detection and test design. It describes failure
paths, expected invariants, triggers, existing controls, and open gaps; it does
not name or generate tests. The separate TDD workflow decides how to turn these
scenarios into failing tests and implementation steps.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict


sys.path.insert(0, str(Path(__file__).resolve().parent))
import fa_core  # noqa: E402


def _ratings(row: Dict[str, Any]) -> Dict[str, int]:
    return {
        "severity": row["severity"],
        "occurrence": row["occurrence"],
        "detection": row["detection"],
    }


def scenario(row: Dict[str, Any], table: Dict[str, Any]) -> Dict[str, Any]:
    ap = fa_core.action_priority(_ratings(row), table)
    return {
        "row_id": row["id"],
        "title": row["title"],
        "action_priority": ap,
        "severity": row["severity"],
        "occurrence": row["occurrence"],
        "detection": row["detection"],
        "rpn_secondary": fa_core.rpn(_ratings(row)),
        "expected_invariant": row["function"],
        "failure_mode": row["failure_mode"],
        "trigger": row["trigger"],
        "effect": row["effect"],
        "guide_words": row["guide_words"],
        "code_refs": [
            {
                "file": ref["file"],
                "symbol": ref.get("symbol"),
                "lines": ref.get("lines"),
                "excerpt": ref["excerpt"],
            }
            for ref in row["code_refs"]
        ],
        "existing_controls": [
            {
                "id": control["id"],
                "role": control["role"],
                "type": control["type"],
                "description": control["description"],
                "evidence_status": control["evidence"]["status"],
            }
            for control in row["controls"]
        ],
        "detection_gap": row["detection_evidence"]["rationale"],
        "actions": [
            {
                "id": action["id"],
                "description": action["description"],
                "owner": action["owner"],
                "status": action["status"],
            }
            for action in row["actions"]
        ],
        "threat_refs": row["threat_refs"],
    }


def export(analysis: Dict[str, Any], table: Dict[str, Any]) -> Dict[str, Any]:
    ranked = sorted(
        analysis["rows"],
        key=lambda row: (
            -fa_core.priority_rank(fa_core.action_priority(_ratings(row), table), table),
            -row["severity"],
            row["id"],
        ),
    )
    return {
        "analysis_id": analysis["analysis_id"],
        "title": analysis["title"],
        "scope": analysis["scope"]["title"],
        "purpose": (
            "Failure scenarios for TDD test design. Tests and their implementation "
            "belong to the separate TDD workflow."
        ),
        "scenarios": [scenario(row, table) for row in ranked],
    }


def _escape(value: Any) -> str:
    return str(value).replace("\n", " ").strip()


def render_markdown(payload: Dict[str, Any]) -> str:
    lines = [
        "# Failure scenarios for TDD",
        "",
        f"Source analysis: `{payload['analysis_id']}` — {payload['title']}",
        f"Scope: {payload['scope']}",
        "",
        payload["purpose"],
        "",
        "Each entry below is a failure path to consider while designing tests. "
        "No test names, test commands, or pass/fail evidence are prescribed here.",
        "",
    ]
    for item in payload["scenarios"]:
        lines += [
            f"## {item['row_id']} — {item['title']}",
            "",
            f"- **Action priority:** {item['action_priority']} "
            f"(S={item['severity']}, O={item['occurrence']}, D={item['detection']}; "
            f"RPN {item['rpn_secondary']} secondary)",
            f"- **Expected invariant:** {_escape(item['expected_invariant'])}",
            f"- **Failure mode:** {_escape(item['failure_mode'])}",
            f"- **Trigger:** {_escape(item['trigger'])}",
            f"- **Effect:** {_escape(item['effect'])}",
            f"- **Guide words:** {', '.join(item['guide_words'])}",
            f"- **Detection gap:** {_escape(item['detection_gap'])}",
            "- **Code:** "
            + ", ".join(
                f"`{ref['file']}`"
                + (f" (`{ref['symbol']}`)" if ref.get("symbol") else "")
                for ref in item["code_refs"]
            ),
            "",
        ]
        if item["existing_controls"]:
            lines.append("Existing controls:")
            for control in item["existing_controls"]:
                lines.append(
                    f"- `{control['id']}` ({control['role']}, {control['type']}, "
                    f"{control['evidence_status']}): {_escape(control['description'])}"
                )
            lines.append("")
        if item["actions"]:
            lines.append("Proposed fixes (not test steps):")
            for action in item["actions"]:
                lines.append(
                    f"- `{action['id']}` [{action['status']}] "
                    f"{_escape(action['description'])} (owner: {action['owner']})"
                )
            lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", required=True)
    parser.add_argument("--format", choices=["md", "json"], default="md")
    parser.add_argument("--output", help="write to this file instead of stdout")
    args = parser.parse_args()
    try:
        analysis = fa_core.load_json(Path(args.analysis))
        payload = export(analysis, fa_core.load_risk_table())
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    text = (
        json.dumps(payload, indent=2) + "\n"
        if args.format == "json"
        else render_markdown(payload) + "\n"
    )
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
