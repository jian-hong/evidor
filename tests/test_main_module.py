"""Smoke test for `python -m evidor`."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_main_module_version_flag_exits_zero() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "evidor", "--version"],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    assert "evidor" in proc.stdout
