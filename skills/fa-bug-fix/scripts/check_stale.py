#!/usr/bin/env python3
"""Report cited files that changed after the last recorded review."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List


sys.path.insert(0, str(Path(__file__).resolve().parent))
import fa_core  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", required=True)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args()
    try:
        analysis = fa_core.load_json(Path(args.analysis))
        findings = fa_core.stale_findings(analysis, Path(args.repo).resolve())
    except (OSError, json.JSONDecodeError, fa_core.FaError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps({"stale": findings}, indent=2))
    else:
        if not findings:
            print("no stale rows: all cited files match the last recorded review")
        for finding in findings:
            affected = ", ".join(finding["rows"]) or "scope"
            if finding["status"] == "unrecorded":
                print(f"UNRECORDED {finding['file']} (rows: {affected})")
            else:
                print(f"STALE      {finding['file']} (rows: {affected})")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
