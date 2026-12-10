"""Ensure committed benchmark attribution metrics stay in sync with scripts."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS = REPO_ROOT / "benchmarks" / "results" / "offline_eval.json"


def test_committed_benchmark_attribution_matches_runner() -> None:
    assert RESULTS.is_file()
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "benchmarks" / "run_offline_eval.py"), "--check"],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout


def test_committed_repo_metrics_documented() -> None:
    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    assert data["pytest_tests_collected"] >= 15
    assert data["line_coverage_percent"] >= 80.0
