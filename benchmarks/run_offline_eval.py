#!/usr/bin/env python3
"""Offline benchmark runner for README-reported metrics (no API keys, no network)."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "micro_attribution.json"
DEFAULT_OUT = Path(__file__).resolve().parent / "results" / "offline_eval.json"


def _run_pytest_collect() -> int:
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
            return int(line.strip().split()[0])
    msg = "Could not parse pytest collection count."
    raise RuntimeError(msg)


def _run_coverage_percent() -> float:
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
        capture_output=True,
        text=True,
    )
    cov_path = REPO_ROOT / "coverage.json"
    subprocess.run(
        [sys.executable, "-m", "coverage", "json", "-o", str(cov_path)],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    data = json.loads(cov_path.read_text(encoding="utf-8"))
    return float(data["totals"]["percent_covered"])


def _eval_attribution(docs_dir: Path) -> dict[str, float | int]:
    from evidor import Manifest
    from evidor.models import Answer, Claim
    from evidor.spans import find_quote_span
    from evidor.verifier import Verifier

    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    manifest = Manifest.from_directory(docs_dir)
    verifier = Verifier()
    latencies_ms: list[float] = []
    tp = fp = tn = fn = 0
    for case in payload["cases"]:
        doc = manifest.get(case["source_id"])
        start = time.perf_counter()
        if doc is None:
            passed = False
        else:
            span = find_quote_span(doc.text, case["quote"])
            if span is None:
                passed = False
            else:
                ans = Answer.from_claims(
                    [
                        Claim.from_span(
                            case["claim_text"],
                            source_id=case["source_id"],
                            start=span.start,
                            end=span.end,
                            quote=span.text,
                        )
                    ]
                )
                passed = verifier.verify(ans, manifest).passed
        latencies_ms.append((time.perf_counter() - start) * 1000.0)
        expected = bool(case["should_pass"])
        if passed and expected:
            tp += 1
        elif passed and not expected:
            fp += 1
        elif not passed and expected:
            fn += 1
        else:
            tn += 1
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    p95 = (
        statistics.quantiles(latencies_ms, n=20)[-1] if len(latencies_ms) >= 2 else latencies_ms[0]
    )
    return {
        "cases": len(payload["cases"]),
        "true_positives": tp,
        "false_positives": fp,
        "true_negatives": tn,
        "false_negatives": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "median_verify_latency_ms": round(statistics.median(latencies_ms), 3),
        "p95_verify_latency_ms": round(p95, 3),
    }


def build_report(*, docs_dir: Path, include_repo_metrics: bool) -> dict[str, object]:
    report: dict[str, object] = {
        "benchmark": "evidor_offline_eval",
        "date_utc": time.strftime("%Y-%m-%d", time.gmtime()),
        "command": f"{sys.executable} benchmarks/run_offline_eval.py --docs {docs_dir}",
        "runner": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpu": platform.processor() or platform.machine(),
        },
        "attribution_micro": _eval_attribution(docs_dir),
    }
    if include_repo_metrics:
        report["pytest_tests_collected"] = _run_pytest_collect()
        report["line_coverage_percent"] = round(_run_coverage_percent(), 2)
    return report


def _compare_attribution(
    fresh: dict[str, object],
    committed: dict[str, object],
    *,
    tolerance_ms: float,
) -> list[str]:
    errors: list[str] = []
    micro_a = fresh["attribution_micro"]
    micro_b = committed["attribution_micro"]
    assert isinstance(micro_a, dict) and isinstance(micro_b, dict)
    for key in ("precision", "recall", "cases", "true_positives", "false_positives"):
        if micro_a.get(key) != micro_b.get(key):
            errors.append(
                f"attribution_micro.{key}: got {micro_a.get(key)!r}, expected {micro_b.get(key)!r}"
            )
    lat_a = float(micro_a["median_verify_latency_ms"])
    lat_b = float(micro_b["median_verify_latency_ms"])
    if abs(lat_a - lat_b) > tolerance_ms:
        errors.append(
            "attribution_micro.median_verify_latency_ms: "
            f"got {lat_a}, expected {lat_b} (+/- {tolerance_ms})"
        )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run offline evidor benchmark metrics.")
    parser.add_argument("--docs", type=Path, default=REPO_ROOT / "docs")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify attribution metrics in --output.",
    )
    parser.add_argument(
        "--write-full",
        action="store_true",
        help="Refresh pytest count and coverage fields.",
    )
    parser.add_argument("--tolerance-ms", type=float, default=0.5)
    args = parser.parse_args(argv)

    fresh = build_report(docs_dir=args.docs, include_repo_metrics=args.write_full)

    if args.check:
        if not args.output.is_file():
            print(f"Missing benchmark results file: {args.output}", file=sys.stderr)
            return 1
        committed = json.loads(args.output.read_text(encoding="utf-8"))
        only_attribution = {
            "attribution_micro": fresh["attribution_micro"],
        }
        errs = _compare_attribution(only_attribution, committed, tolerance_ms=args.tolerance_ms)
        if errs:
            for err in errs:
                print(err, file=sys.stderr)
            return 1
        print(f"Benchmark attribution check passed: {args.output}")
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(fresh, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(fresh, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
