from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "skills" / "fa-bug-fix" / "scripts"))
import helpers  # noqa: E402
from export_scenarios import export, render_markdown  # noqa: E402
import fa_core  # noqa: E402


class ExportScenarioTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)
        self.analysis = helpers.valid_analysis(self.repo)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_export_contains_failure_scenarios_not_test_ownership(self) -> None:
        payload = export(self.analysis, fa_core.load_risk_table())
        self.assertEqual(payload["analysis_id"], "test-refunds")
        item = payload["scenarios"][0]
        self.assertEqual(item["row_id"], "FM-001")
        self.assertIn("expected_invariant", item)
        self.assertIn("trigger", item)
        self.assertIn("detection_gap", item)
        self.assertIn("existing_controls", item)
        self.assertNotIn("checks", item)
        self.assertNotIn("test_names", item)

    def test_markdown_handoff_is_readable(self) -> None:
        payload = export(self.analysis, fa_core.load_risk_table())
        text = render_markdown(payload)
        self.assertIn("# Failure scenarios for TDD", text)
        self.assertIn("## FM-001", text)
        self.assertIn("Expected invariant", text)
        self.assertIn("Trigger", text)
        self.assertIn("Existing controls", text)
        self.assertIn("No test names, test commands", text)

    def test_export_still_works_without_any_existing_tests(self) -> None:
        self.analysis["rows"][0]["controls"] = []
        self.analysis["rows"][0]["detection"] = 10
        payload = export(self.analysis, fa_core.load_risk_table())
        self.assertEqual(payload["scenarios"][0]["existing_controls"], [])
        self.assertEqual(payload["scenarios"][0]["action_priority"], "H")


if __name__ == "__main__":
    unittest.main()
