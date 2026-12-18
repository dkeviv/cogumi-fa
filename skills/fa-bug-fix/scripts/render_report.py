#!/usr/bin/env python3
"""Render a Markdown risk register from a fa-bug-fix analysis JSON."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict


sys.path.insert(0, str(Path(__file__).resolve().parent))
import fa_core  # noqa: E402


def escape(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def ratings(row: Dict[str, Any]) -> Dict[str, int]:
    return {
        "severity": row["severity"],
        "occurrence": row["occurrence"],
        "detection": row["detection"],
    }


def render(analysis: Dict[str, Any], table: Dict[str, Any]) -> str:
    rows = analysis["rows"]
    ranked = sorted(
        rows,
        key=lambda row: (
            -fa_core.priority_rank(fa_core.action_priority(ratings(row), table), table),
            -row["severity"],
            -fa_core.rpn(ratings(row)),
            row["id"],
        ),
    )
    counts = {"H": 0, "M": 0, "L": 0}
    for row in rows:
        counts[fa_core.action_priority(ratings(row), table)] += 1

    lines = [
        f"# {analysis['title']}",
        "",
        f"- Analysis: `{analysis['analysis_id']}`",
        f"- Scope: **{analysis['scope']['title']}** ({analysis['scope']['kind']})",
        f"- Reviewed: {analysis['review']['reviewed_at']} by {analysis['review']['reviewer']}",
        f"- Risk table: `{table['table_id']}` v{table['version']} — "
        f"**{table['provenance']['status']}**",
        "",
        analysis["scope"]["summary"],
        "",
        "## Action priority summary",
        "",
        "| AP | Count |",
        "|---|---:|",
        f"| H | {counts['H']} |",
        f"| M | {counts['M']} |",
        f"| L | {counts['L']} |",
        "",
        "AP is primary. RPN is shown only as the secondary column requested by the "
        "project risk table.",
        "",
        "## Risk register",
        "",
        "| Row | Failure mode | Guide words | S | O | D | AP | RPN (secondary) | Controls | Open actions |",
        "|---|---|---|---:|---:|---:|---|---:|---|---|",
    ]
    for row in ranked:
        ap = fa_core.action_priority(ratings(row), table)
        open_actions = sum(1 for action in row["actions"] if action["status"] == "open")
        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{row['id']}`",
                    escape(row["failure_mode"]),
                    ", ".join(f"`{word}`" for word in row["guide_words"]),
                    str(row["severity"]),
                    str(row["occurrence"]),
                    str(row["detection"]),
                    f"**{ap}**",
                    str(fa_core.rpn(ratings(row))),
                    str(len(row["controls"])),
                    str(open_actions),
                ]
            )
            + " |"
        )
    lines += ["", "## Details", ""]
    for row in ranked:
        ap = fa_core.action_priority(ratings(row), table)
        lines += [
            f"### {row['id']} — {row['title']}",
            "",
            f"- **Function:** {row['function']}",
            f"- **Failure mode:** {row['failure_mode']}",
            f"- **Effect:** {row['effect']}",
            f"- **Cause:** {row['cause']}",
            f"- **Trigger:** {row['trigger']}",
            f"- **Guide words:** {', '.join(row['guide_words'])}",
            f"- **Failure path:** {row['failure_path']['disposition']}, blast radius "
            f"{row['failure_path']['blast_radius']} — {row['failure_path']['description']}",
            f"- **Ratings:** S={row['severity']}, O={row['occurrence']}, "
            f"D={row['detection']} → **AP {ap}**, RPN {fa_core.rpn(ratings(row))} "
            "(secondary)",
            f"- **Code:** "
            + ", ".join(
                f"`{ref['file']}"
                + (f"::{ref['symbol']}`" if ref.get("symbol") else "`")
                for ref in row["code_refs"]
            ),
            "",
        ]
        if row["controls"]:
            lines.append("Controls:")
            for control in row["controls"]:
                lines.append(
                    f"- `{control['id']}` ({control['role']}, {control['type']}): "
                    f"{control['description']} — {control['ref']['file']}::"
                    f"{control['ref']['symbol']}"
                )
            lines.append("")
        if row["actions"]:
            lines.append("Actions:")
            for action in row["actions"]:
                lines.append(
                    f"- `{action['id']}` [{action['status']}] {action['description']} "
                f"(owner: {action['owner']}, target: {action['target_date']})"
                )
            lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", required=True)
    parser.add_argument("--output", help="write Markdown here instead of stdout")
    args = parser.parse_args()
    try:
        analysis = fa_core.load_json(Path(args.analysis))
        text = render(analysis, fa_core.load_risk_table())
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
