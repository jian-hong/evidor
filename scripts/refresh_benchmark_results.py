#!/usr/bin/env python3
"""Refresh benchmarks/results/offline_eval.json (run after test/coverage changes)."""

from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "benchmarks"))
from run_offline_eval import _eval_attribution  # noqa: E402

OUTPUT = REPO_ROOT / "benchmarks" / "results" / "offline_eval.json"


def main() -> int:
    data: dict[str, object] = {
        "benchmark": "evidor_offline_eval",
        "date_utc": time.strftime("%Y-%m-%d", time.gmtime()),
        "command": f"{sys.executable} scripts/refresh_benchmark_results.py",
        "runner": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpu": platform.processor() or platform.machine(),
        },
        "attribution_micro": _eval_attribution(REPO_ROOT / "docs"),
    }
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    merged = f"{proc.stdout}\n{proc.stderr}"
    for line in reversed(merged.splitlines()):
        if "tests collected" in line:
            data["pytest_tests_collected"] = int(line.split()[0])
            break
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--cov=evidor",
            "--cov-report=",
            "--cov-fail-under=0",
        ],
        cwd=REPO_ROOT,
        check=True,
    )
    cov_path = REPO_ROOT / "coverage.json"
    subprocess.run(
        [sys.executable, "-m", "coverage", "json", "-o", str(cov_path)],
        cwd=REPO_ROOT,
        check=True,
    )
    data["line_coverage_percent"] = round(
        json.loads(cov_path.read_text(encoding="utf-8"))["totals"]["percent_covered"],
        2,
    )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(data, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
