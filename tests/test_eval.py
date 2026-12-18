from __future__ import annotations

import json
import unittest
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evals"))
sys.path.insert(0, str(ROOT / "skills" / "fa-bug-fix" / "scripts"))
import run_eval  # noqa: E402
import fa_core  # noqa: E402


class EvalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.expected = json.loads(
            (ROOT / "evals" / "expected" / "seeded-payments.json").read_text(
                encoding="utf-8"
            )
        )

    def matching_analysis(self) -> dict:
        rows = []
        for index, finding in enumerate(self.expected["known_findings"], start=1):
            occurrence = {
                "signals": [
                    {
                        "type": "incident_history",
                        "value": finding["summary"],
                        "source": f"evals/seeded-payments/incidents/{finding['incident']}.md",
                        "method": "measured",
                    }
                ]
            }
            rows.append(
                {
                    "id": f"FM-{index:03d}",
                    "code_refs": [
                        {
                            "file": f"evals/seeded-payments/{finding['file']}",
                            "symbol": finding["symbol"],
                        }
                    ],
                    "severity": finding["severity_min"],
                    "severity_evidence": {
                        "effect_class": finding.get(
                            "expected_effect_class", "visible_failure"
                        )
                    },
                    "failure_path": {
                        "disposition": finding.get(
                            "expected_disposition", "fail_closed"
                        )
                    },
                    "occurrence_evidence": occurrence,
                    "effect": finding["summary"],
                }
            )
        return {"rows": rows}

    def test_evaluator_finds_all_seeded_bugs(self) -> None:
        result = run_eval.evaluate(self.matching_analysis(), self.expected)
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["detected"], 5)
        self.assertEqual(result["incident_misses"], [])

    def test_expected_findings_point_at_real_code_and_incidents(self) -> None:
        fixture = ROOT / "evals" / "seeded-payments"
        for finding in self.expected["known_findings"]:
            path = fixture / finding["file"]
            self.assertTrue(path.is_file(), finding["file"])
            self.assertTrue(
                fa_core.symbol_exists(
                    path.read_text(encoding="utf-8"),
                    finding["symbol"],
                    path.suffix,
                ),
                f"{finding['symbol']} not found in {finding['file']}",
            )
            incidents = list((fixture / "incidents").glob(finding["incident"] + "*.md"))
            self.assertEqual(len(incidents), 1, finding["incident"])

    def test_checked_in_seeded_analysis_passes_eval(self) -> None:
        analysis = json.loads(
            (ROOT / "evals" / "results" / "seeded-payments-analysis.json").read_text(
                encoding="utf-8"
            )
        )
        result = run_eval.evaluate(analysis, self.expected)
        self.assertTrue(result["passed"], result)

    def test_evaluator_fails_when_a_bug_is_missed(self) -> None:
        analysis = self.matching_analysis()
        analysis["rows"].pop()
        result = run_eval.evaluate(analysis, self.expected)
        self.assertFalse(result["passed"])
        self.assertEqual(result["detected"], 4)

    def test_evaluator_fails_when_incident_evidence_is_missing(self) -> None:
        analysis = self.matching_analysis()
        analysis["rows"][0]["occurrence_evidence"]["signals"][0]["source"] = "none"
        result = run_eval.evaluate(analysis, self.expected)
        self.assertFalse(result["passed"])
        self.assertIn("INC-2026-03", result["incident_misses"])

    def test_evaluator_fails_when_severity_is_below_floor(self) -> None:
        analysis = self.matching_analysis()
        analysis["rows"][0]["severity"] = 1
        result = run_eval.evaluate(analysis, self.expected)
        self.assertFalse(result["passed"])


if __name__ == "__main__":
    unittest.main()
