from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "fa-bug-fix" / "scripts"
sys.path.insert(0, str(ROOT / "tests"))
import helpers  # noqa: E402


def run_script(name: str, *args: str):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        capture_output=True,
        text=True,
    )


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)
        self.analysis_path = self.repo / ".fa" / "analysis.json"
        self.analysis_path.parent.mkdir(parents=True)
        analysis = helpers.valid_analysis(self.repo)
        self.analysis_path.write_text(json.dumps(analysis, indent=2), encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_validate_cli_passes_then_fails_when_code_changes(self) -> None:
        result = run_script(
            "validate_analysis.py",
            "--analysis",
            str(self.analysis_path),
            "--repo",
            str(self.repo),
            "--format",
            "json",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertTrue(payload["valid"])

        path = self.repo / "app" / "refund.py"
        path.write_text(path.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
        result = run_script(
            "validate_analysis.py",
            "--analysis",
            str(self.analysis_path),
            "--repo",
            str(self.repo),
            "--format",
            "json",
        )
        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        self.assertIn("STALE_CODE_CHANGED", {item["code"] for item in payload["errors"]})

    def test_stale_cli_reports_changed_file(self) -> None:
        path = self.repo / "app" / "refund.py"
        path.write_text(path.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
        result = run_script(
            "check_stale.py",
            "--analysis",
            str(self.analysis_path),
            "--repo",
            str(self.repo),
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("STALE", result.stdout)
        self.assertIn("FM-001", result.stdout)

    def test_report_cli_has_ap_before_rpn_secondary(self) -> None:
        result = run_script(
            "render_report.py",
            "--analysis",
            str(self.analysis_path),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        text = result.stdout
        self.assertIn("## Action priority summary", text)
        self.assertIn("RPN (secondary)", text)
        self.assertLess(
            text.index("## Action priority summary"),
            text.index("RPN (secondary)"),
        )
        self.assertIn("| `FM-001` |", text)

    def test_record_review_cli_refreshes_hashes(self) -> None:
        analysis = json.loads(self.analysis_path.read_text(encoding="utf-8"))
        analysis["review"]["reviewed_blobs"] = {}
        self.analysis_path.write_text(json.dumps(analysis), encoding="utf-8")
        result = run_script(
            "record_review.py",
            "--analysis",
            str(self.analysis_path),
            "--repo",
            str(self.repo),
            "--reviewer",
            "cli-test",
            "--reviewed-at",
            "2026-01-15T00:00:00Z",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        updated = json.loads(self.analysis_path.read_text(encoding="utf-8"))
        self.assertEqual(updated["review"]["reviewer"], "cli-test")
        self.assertIn("app/refund.py", updated["review"]["reviewed_blobs"])


if __name__ == "__main__":
    unittest.main()
