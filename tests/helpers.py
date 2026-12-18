from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any, Dict


ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "fa-bug-fix" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import fa_core  # noqa: E402
from record_review import record_review  # noqa: E402


REFUND_SOURCE = '''"""Refund service used by the fa-bug-fix validation tests."""


class RefundService:
    def refund(self, order_id: str, amount_cents: int) -> str:
        if amount_cents <= 0:
            raise ValueError("amount must be positive")
        return self.gateway.refund(order_id, amount_cents)
'''


TEST_SOURCE = '''def test_duplicate_refund_is_blocked():
    first = RefundService().refund("order-1", 500)
    assert first == "refund-1"
'''


THREAT_MODEL = '''# Payments threat model

## TM-001 — Duplicate refunds

If the gateway accepts a refund but the response is lost, a retry must not
create a second refund. The payment gateway has no idempotency key.
'''


def write(root: Path, relative: str, content: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def make_repo(root: Path) -> None:
    write(root, "app/refund.py", REFUND_SOURCE)
    write(root, "tests/test_refund.py", TEST_SOURCE)
    write(root, "docs/threat-model.md", THREAT_MODEL)


def make_analysis() -> Dict[str, Any]:
    return {
        "$schema": "https://github.com/dkeviv/cogumi-fa/skills/fa-bug-fix/schema/risk-analysis.schema.json",
        "schema_version": "1.0",
        "analysis_id": "test-refunds",
        "title": "Refund retry analysis",
        "scope": {
            "kind": "change",
            "title": "Refund request handling",
            "summary": "A refund request can be retried after the gateway accepts it.",
            "files": ["app/refund.py"],
            "base_commit": None,
            "head_commit": None,
            "structure": {
                "modules": [
                    {"path": "app/refund.py", "role": "Refund service and gateway call"}
                ],
                "entry_points": ["RefundService.refund"],
                "call_paths": [
                    "RefundService.refund -> payment gateway refund",
                    "retry caller -> RefundService.refund",
                ],
                "interfaces": ["payment gateway refund API"],
                "data_flows": ["order_id and amount_cents -> payment gateway"],
                "trust_boundaries": ["customer request -> payment gateway"],
            },
            "threat_model": {
                "status": "linked",
                "file": "docs/threat-model.md",
                "references": ["TM-001"],
            },
        },
        "review": {
            "reviewed_at": "2026-01-15T00:00:00Z",
            "reviewer": "test",
            "skill_version": "0.1.0",
            "reviewed_commit": None,
            "reviewed_blobs": {},
        },
        "risk_table": {
            "id": "cogumi-software-ap-v1",
            "version": "1.0.0",
        },
        "limitations": [],
        "rows": [
            {
                "id": "FM-001",
                "title": "Retry books a duplicate refund",
                "function": "RefundService.refund books one refund for one accepted order request.",
                "failure_mode": "A retry after a lost gateway response creates a second refund.",
                "effect": "The customer receives two refunds and the business loses the refunded amount.",
                "cause": "The gateway call has no idempotency key and the service performs a read-then-write without an atomic claim.",
                "trigger": "The gateway accepts the refund but the response is lost and the caller retries.",
                "guide_words": ["duplicate", "race_condition"],
                "code_refs": [
                    {
                        "file": "app/refund.py",
                        "symbol": "RefundService.refund",
                        "lines": "5-8",
                        "excerpt": "if amount_cents <= 0:",
                        "commit": None,
                    }
                ],
                "failure_path": {
                    "disposition": "silent_wrong",
                    "blast_radius": "user",
                    "description": "Both calls look successful and the duplicate is not visible to the caller.",
                },
                "severity": 9,
                "severity_evidence": {
                    "effect_class": "silent_wrong",
                    "users_affected": "subset",
                    "reversible": "partially",
                    "rationale": "Money leaves the business and the customer is not warned; recovery needs reconciliation.",
                    "equivalent_visible_failure_severity": 8,
                },
                "occurrence": 5,
                "occurrence_evidence": {
                    "status": "derived",
                    "confidence": "medium",
                    "signals": [
                        {
                            "type": "past_bugs",
                            "value": "Two retry-related refund defects in the last 12 months",
                            "source": "incidents/INC-001.md",
                            "method": "derived",
                        },
                        {
                            "type": "change_frequency",
                            "value": "High churn around the gateway call",
                            "source": "git log -- app/refund.py",
                            "method": "derived",
                        },
                    ],
                    "rationale": "The path is a known defect hotspot and has no atomic duplicate guard.",
                    "human_confirmed": False,
                    "confirmed_by": None,
                },
                "detection": 2,
                "detection_evidence": {
                    "rationale": "A fault-injection test drops the first gateway response and verifies one refund."
                },
                "controls": [
                    {
                        "id": "CTRL-001",
                        "role": "detection",
                        "type": "fault_injection",
                        "description": "Fault-injection test drops the first gateway response and asserts one booking.",
                        "ref": {
                            "file": "tests/test_refund.py",
                            "symbol": "test_duplicate_refund_is_blocked",
                            "lines": "1-4",
                            "excerpt": "def test_duplicate_refund_is_blocked():",
                        },
                        "evidence": {
                            "status": "verified",
                            "method": "fault_injection",
                            "run": "python -m unittest tests.test_refund",
                            "result": "passed on 2026-01-15",
                            "recorded_at": "2026-01-15T00:00:00Z",
                        },
                    }
                ],
                "checks": [
                    {
                        "id": "CHK-001",
                        "kind": "fault_injection",
                        "status": "exists",
                        "description": "Response-loss fault injection exercises the retry path.",
                        "ref": {
                            "file": "tests/test_refund.py",
                            "symbol": "test_duplicate_refund_is_blocked",
                            "lines": "1-4",
                            "excerpt": None,
                        },
                    },
                    {
                        "id": "CHK-002",
                        "kind": "test",
                        "status": "planned",
                        "description": "Add a concurrent-retry case that asserts a single gateway ref.",
                        "ref": {
                            "file": "tests/test_refund.py",
                            "symbol": "test_duplicate_refund_after_response_loss",
                            "lines": None,
                            "excerpt": None,
                        },
                    },
                ],
                "initial_ratings": {"severity": 9, "occurrence": 5, "detection": 2},
                "actions": [
                    {
                        "id": "ACT-001",
                        "description": "Add a gateway idempotency key and make the duplicate guard atomic.",
                        "owner": "payments team",
                        "status": "open",
                        "target_date": "2027-01-31",
                        "check_ids": ["CHK-002"],
                        "closure_evidence": None,
                    }
                ],
                "risk_acceptance": None,
                "threat_refs": ["TM-001"],
                "notes": "The existing fault-injection case exercises the sequential retry path.",
            }
        ],
    }


def valid_analysis(repo: Path) -> Dict[str, Any]:
    make_repo(repo)
    analysis = make_analysis()
    record_review(analysis, repo, reviewer="test", reviewed_at="2026-01-15T00:00:00Z")
    return analysis


def clone(analysis: Dict[str, Any]) -> Dict[str, Any]:
    return copy.deepcopy(analysis)


def add_medium_acceptance_row(analysis: Dict[str, Any]) -> None:
    """Add a Medium-AP row that uses a time-boxed risk acceptance."""
    row = copy.deepcopy(analysis["rows"][0])
    row.update(
        {
            "id": "FM-002",
            "title": "Refund confirmation is delayed",
            "function": "RefundService.refund returns a refund reference promptly after the gateway accepts it.",
            "failure_mode": "A response-loss retry delays the refund confirmation visible to the caller.",
            "effect": "The customer sees pending longer than promised, but one refund eventually settles.",
            "cause": "The retry path has no fast reconciliation for an accepted but unacknowledged refund.",
            "trigger": "The gateway accepts a refund and the first response is lost.",
            "guide_words": ["wrong_timing"],
            "failure_path": {
                "disposition": "degraded",
                "blast_radius": "user",
                "description": "The refund is correct but temporarily invisible to the customer.",
            },
            "severity": 6,
            "severity_evidence": {
                "effect_class": "degraded_function",
                "users_affected": "subset",
                "reversible": "yes",
                "rationale": "The user waits longer but loses no money and no data.",
                "equivalent_visible_failure_severity": None,
            },
            "occurrence": 4,
            "detection": 2,
            "initial_ratings": {"severity": 6, "occurrence": 4, "detection": 2},
            "checks": [
                {
                    "id": "CHK-003",
                    "kind": "fault_injection",
                    "status": "exists",
                    "description": "The response-loss case asserts the reconciliation path.",
                    "ref": {
                        "file": "tests/test_refund.py",
                        "symbol": "test_duplicate_refund_is_blocked",
                        "lines": "1-4",
                        "excerpt": None,
                    },
                }
            ],
            "controls": [
                {
                    "id": "CTRL-002",
                    "role": "detection",
                    "type": "fault_injection",
                    "description": "Fault-injection test exercises a lost gateway response.",
                    "ref": {
                        "file": "tests/test_refund.py",
                        "symbol": "test_duplicate_refund_is_blocked",
                        "lines": "1-4",
                        "excerpt": None,
                    },
                    "evidence": {
                        "status": "declared",
                        "method": "test_run",
                        "run": "python -m unittest tests.test_refund",
                        "result": None,
                        "recorded_at": "2026-01-15T00:00:00Z",
                    },
                }
            ],
            "actions": [],
            "risk_acceptance": {
                "accepted_by": "payments product owner",
                "accepted_at": "2026-01-15T00:00:00Z",
                "expires_at": "2027-06-30",
                "rationale": "The duplicate guard prevents money loss; the latency fix is scheduled later.",
            },
        }
    )
    analysis["rows"].append(row)
