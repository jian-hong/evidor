#!/usr/bin/env python3
"""Render benchmark charts from committed JSON results (matplotlib)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_IN = Path(__file__).resolve().parent / "results" / "offline_eval.json"
DEFAULT_OUT = REPO_ROOT / "assets" / "charts" / "offline_eval.png"


def render(results_path: Path, output_path: Path) -> None:
    data = json.loads(results_path.read_text(encoding="utf-8"))
    micro = data["attribution_micro"]
    labels = ["precision", "recall"]
    values = [micro["precision"], micro["recall"]]
    fig, ax = plt.subplots(figsize=(5, 3.2), dpi=150)
    bars = ax.bar(labels, values, color=["#2563eb", "#16a34a"])
    ax.set_ylim(0.0, 1.05)
    ax.set_ylabel("score")
    ax.set_title("evidor micro attribution benchmark")
    for bar, val in zip(bars, values, strict=True):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.02,
            f"{val:.2f}",
            ha="center",
        )
    subtitle = (
        f"median verify {micro['median_verify_latency_ms']} ms | "
        f"coverage {data['line_coverage_percent']}% | "
        f"{data['pytest_tests_collected']} tests"
    )
    fig.text(0.5, 0.01, subtitle, ha="center", fontsize=8)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(output_path)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_IN)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    render(args.input, args.output)
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
