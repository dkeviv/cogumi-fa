#!/usr/bin/env python3
"""Check a generated analysis against the seeded bug/incident expectations."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EXPECTED = ROOT / "evals" / "expected" / "seeded-payments.json"


def normalise(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def row_text(row: Dict[str, Any]) -> str:
    return normalise(json.dumps(row, ensure_ascii=False))


def path_matches(cited: str, expected: str) -> bool:
    cited = cited.replace("\\", "/")
    expected = expected.replace("\\", "/").lstrip("/")
    return cited == expected or cited.endswith("/" + expected)


def row_matches(row: Dict[str, Any], finding: Dict[str, Any]) -> bool:
    refs = row.get("code_refs", [])
    if not any(path_matches(ref.get("file", ""), finding["file"]) for ref in refs):
        return False
    text = row_text(row)
    return any(normalise(keyword) in text for keyword in finding["keywords"])


def evaluate(analysis: Dict[str, Any], expected: Dict[str, Any]) -> Dict[str, Any]:
    rows = analysis.get("rows", [])
    results: List[Dict[str, Any]] = []
    incident_misses: List[str] = []
    for finding in expected["known_findings"]:
        matches = [row for row in rows if row_matches(row, finding)]
        detected = bool(matches)
        severity_ok = detected and any(
            int(row.get("severity", 0)) >= int(finding["severity_min"]) for row in matches
        )
        incident_ok = None
        if finding.get("incident"):
            incident_ok = detected and any(
                finding["incident"].lower() in json.dumps(row, ensure_ascii=False).lower()
                for row in matches
            )
            if not incident_ok:
                incident_misses.append(finding["incident"])
        effect_ok = None
        if finding.get("expected_effect_class"):
            effect_ok = detected and any(
                row.get("severity_evidence", {}).get("effect_class")
                == finding["expected_effect_class"]
                for row in matches
            )
        disposition_ok = None
        if finding.get("expected_disposition"):
            disposition_ok = detected and any(
                row.get("failure_path", {}).get("disposition")
                == finding["expected_disposition"]
                for row in matches
            )
        results.append(
            {
                "id": finding["id"],
                "detected": detected,
                "row_ids": [row.get("id") for row in matches],
                "severity_ok": severity_ok,
                "incident_ok": incident_ok,
                "effect_class_ok": effect_ok,
                "disposition_ok": disposition_ok,
            }
        )
    detected_count = sum(1 for item in results if item["detected"])
    incident_required = bool(expected.get("require_incident_evidence"))
    incident_ok = not incident_required or not incident_misses
    passed = (
        detected_count >= int(expected["minimum_detected"])
        and incident_ok
        and all(item["severity_ok"] for item in results if item["detected"])
    )
    return {
        "fixture": expected["fixture"],
        "detected": detected_count,
        "total": len(results),
        "minimum_detected": expected["minimum_detected"],
        "incident_misses": incident_misses,
        "results": results,
        "passed": passed,
    }


def print_text(result: Dict[str, Any]) -> None:
    print(
        f"{result['fixture']}: detected {result['detected']}/{result['total']} "
        f"(need {result['minimum_detected']})"
    )
    for item in result["results"]:
        status = "FOUND" if item["detected"] else "MISS "
        extra = []
        if item["row_ids"]:
            extra.append("rows=" + ",".join(item["row_ids"]))
        if item["detected"] and not item["severity_ok"]:
            extra.append("severity below floor")
        if item["incident_ok"] is False:
            extra.append("incident evidence missing")
        if item["effect_class_ok"] is False:
            extra.append("effect class mismatch")
        if item["disposition_ok"] is False:
            extra.append("disposition mismatch")
        print(f"{status} {item['id']} " + "; ".join(extra))
    if result["incident_misses"]:
        print("missing incident evidence: " + ", ".join(result["incident_misses"]))
    print("PASS" if result["passed"] else "FAIL")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", required=True)
    parser.add_argument("--expected", default=str(DEFAULT_EXPECTED))
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args()
    try:
        analysis = json.loads(Path(args.analysis).read_text(encoding="utf-8"))
        expected = json.loads(Path(args.expected).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = evaluate(analysis, expected)
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print_text(result)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
