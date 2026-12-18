#!/usr/bin/env python3
"""Record a review by hashing every artifact cited by an analysis.

Run this after you have actually reviewed the analysis against the code.
The hashes make later code changes detectable as stale rows without needing a
particular git history.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


sys.path.insert(0, str(Path(__file__).resolve().parent))
import fa_core  # noqa: E402


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def record_review(
    analysis: Dict[str, Any],
    repo: Path,
    *,
    reviewer: str | None = None,
    reviewed_at: str | None = None,
) -> Dict[str, Any]:
    review = analysis.setdefault("review", {})
    if reviewer:
        review["reviewer"] = reviewer
    if not review.get("reviewer"):
        raise fa_core.FaError("review.reviewer is required; pass --reviewer")
    review["reviewed_at"] = reviewed_at or _now()
    review["skill_version"] = fa_core.skill_version()
    blobs: Dict[str, str] = {}
    for file_value in fa_core.cited_files(analysis):
        path = fa_core.safe_repo_path(repo, file_value)
        blobs[file_value] = fa_core.file_blob_sha(path)
    review["reviewed_blobs"] = blobs
    return analysis


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", required=True, help="analysis JSON to update")
    parser.add_argument("--repo", default=".", help="repository root (default: .)")
    parser.add_argument("--reviewer", help="person or agent recording the review")
    parser.add_argument("--reviewed-at", help="ISO-8601 review time (default: now UTC)")
    args = parser.parse_args()
    analysis_path = Path(args.analysis).resolve()
    try:
        analysis = fa_core.load_json(analysis_path)
        record_review(
            analysis,
            Path(args.repo).resolve(),
            reviewer=args.reviewer,
            reviewed_at=args.reviewed_at,
        )
    except (OSError, json.JSONDecodeError, fa_core.FaError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    analysis_path.write_text(
        json.dumps(analysis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"recorded review for {len(analysis['review']['reviewed_blobs'])} cited files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
