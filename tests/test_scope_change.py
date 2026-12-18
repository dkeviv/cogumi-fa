from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "fa-bug-fix" / "scripts" / "scope_change.py"


def run(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True)


class ScopeChangeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)
        run(["git", "init", "-q", "-b", "main"], self.repo)
        run(["git", "config", "user.name", "fa-test"], self.repo)
        run(["git", "config", "user.email", "fa-test@example.com"], self.repo)
        self.write("src/payments/pay.py", "def pay():\n    return True\n")
        self.write("src/unrelated.py", "def unrelated():\n    return True\n")
        self.write("docs/threat-model.md", "# Threat model\n\nTM-001\n")
        self.write(".fa/analysis.json", "{}\n")
        self.write(
            ".fa/fa-config.json",
            json.dumps(
                {
                    "analysis_file": ".fa/analysis.json",
                    "high_risk_modules": [
                        {"name": "payments", "paths": ["src/payments/**"]},
                        {"name": "auth", "paths": ["src/auth/*.py"]},
                    ],
                    "threat_model": "docs/threat-model.md",
                }
            ),
        )
        self.base = self.commit("base")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write(self, relative: str, content: str) -> None:
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def commit(self, message: str) -> str:
        run(["git", "add", "-A"], self.repo)
        run(["git", "commit", "-q", "-m", message], self.repo)
        return run(["git", "rev-parse", "HEAD"], self.repo).stdout.strip()

    def scope(self, base: str, head: str, *extra: str):
        command = [
            sys.executable,
            str(SCRIPT),
            "--repo",
            str(self.repo),
            "--config",
            ".fa/fa-config.json",
            "--base",
            base,
            "--head",
            head,
            *extra,
        ]
        return subprocess.run(command, capture_output=True, text=True)

    def test_high_risk_change_triggers_and_requires_analysis_update(self) -> None:
        self.write("src/payments/retry.py", "def retry():\n    return True\n")
        head = self.commit("high-risk change")
        result = self.scope(self.base, head, "--require-analysis-change")
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["triggered"])
        self.assertEqual(data["high_risk_modules"][0]["name"], "payments")
        self.assertIn("src/payments/retry.py", data["high_risk_modules"][0]["matched_files"])
        self.assertFalse(data["analysis_changed"])
        self.assertEqual(data["threat_model"], {"path": "docs/threat-model.md", "exists": True})

        self.write(".fa/analysis.json", '{"updated": true}\n')
        head_with_analysis = self.commit("analysis update")
        result = self.scope(self.base, head_with_analysis, "--require-analysis-change")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["analysis_changed"])
        self.assertTrue(data["triggered"])

    def test_unrelated_change_does_not_trigger(self) -> None:
        self.write("src/unrelated.py", "def unrelated():\n    return False\n")
        head = self.commit("unrelated")
        result = self.scope(self.base, head, "--require-analysis-change")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertFalse(data["triggered"])
        self.assertEqual(data["high_risk_modules"], [])

    def test_no_high_risk_path_match(self) -> None:
        self.write("src/auth/roles.py", "def role():\n    return 'admin'\n")
        head = self.commit("auth")
        result = self.scope(self.base, head)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["triggered"])
        self.assertEqual(data["high_risk_modules"][0]["name"], "auth")

    def test_output_file_and_require_flag(self) -> None:
        self.write("src/payments/pay.py", "def pay():\n    return False\n")
        head = self.commit("change")
        output = self.repo / "scope.json"
        result = self.scope(self.base, head, "--output", str(output))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(output.read_text(encoding="utf-8"))["triggered"])

    def test_non_git_repo_is_usage_error(self) -> None:
        with tempfile.TemporaryDirectory() as outside:
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--repo",
                    outside,
                    "--config",
                    ".fa/fa-config.json",
                    "--base",
                    "HEAD",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("not a git repository", result.stderr)


if __name__ == "__main__":
    unittest.main()
