# Pre-speech evidence verifier for grounded answers: cite exact spans or abstain.

![evidor demo: grounded answer and abstain](assets/demo.gif)

[![CI](https://github.com/jian-hong/evidor/actions/workflows/ci.yml/badge.svg)](https://github.com/jian-hong/evidor/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/github/license/jian-hong/evidor)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)

## Why

Enterprise RAG and agent stacks still ship answers with plausible but unverifiable citations. `evidor` blocks that at the boundary: every factual claim must bind to a manifest-registered document and a half-open character span `[start, end)` before text reaches users or audit logs. When grounding, numeric anchors, negation polarity, or manifest membership fail, the library returns a structured `Abstain` instead of guessing. CI and the quickstart below run fully offline with zero API keys.

## 60-second quickstart

From a clone of this repository (also exercised by `scripts/smoke_readme_quickstart.sh` in CI):

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"

evidor answer --docs docs/ --question "What is the Enterprise monthly uptime SLA and refund cap?"
evidor answer --docs docs/ --question "Does Kestrel Cloud hold FedRAMP High authorization?"
evidor answer --docs docs/ --question "How much do Starter plans cost?" --format json
evidor demo --docs docs/
```

The fictional Kestrel Cloud corpus lives in `docs/`. Re-record the hero GIF with `bash scripts/record_demo_gif.sh` (asciinema + [agg](https://github.com/asciinema/agg)).

## Features

- Session `Manifest` with SHA-256 document digests and symlink traversal guards.
- `Claim` / `SpanRef` model with renderable citations and optional per-claim confidence (soft policy).
- `Verifier`: lexical coverage, numeric/unit anchors, negation polarity, optional NLI hooks.
- `guard()` / `guard_draft()` pre-speech gate with `hard` or `soft` `AbstainPolicy`.
- Offline `ExtractiveEngine`; optional OpenAI-compatible `LLMEngine` behind API keys.
- CLI: `answer`, `verify`, `guard`, `audit`, `demo`.
- Compliance `export_audit_json()` bundles (`evidor.audit.v1`, optional `bundle_sha256`).
- Deterministic pytest suite and offline micro-benchmark harness under `benchmarks/`.

## Architecture

```mermaid
flowchart LR
  subgraph ingest
    MD[Markdown / text files]
    M[Manifest.from_directory]
    MD --> M
  end
  subgraph answer_path
    Q[User question or agent draft]
    E[ExtractiveEngine or LLMEngine]
    V[Verifier]
    Q --> E
    E --> V
    M --> V
    V -->|grounded| A[Answer with SpanRefs]
    V -->|failed checks| AB[Abstain reason]
  end
  subgraph compliance
    A --> AU[export_audit_json]
    AB --> AU
  end
```

## Benchmarks

Offline micro-attribution set (`benchmarks/fixtures/micro_attribution.json`, 5 synthetic cases on the Kestrel corpus). Last refresh: **2026-12-10** on **Linux x86_64**, **Python 3.12.3**. Raw metrics: [`benchmarks/results/offline_eval.json`](benchmarks/results/offline_eval.json). Reproduce:

```bash
pip install -e ".[dev]"
python scripts/refresh_benchmark_results.py
python benchmarks/render_charts.py
python benchmarks/run_offline_eval.py --check
```

| Metric | Value | Proof field |
| --- | ---: | --- |
| Micro-attribution precision | 1.0 | `attribution_micro.precision` |
| Micro-attribution recall | 1.0 | `attribution_micro.recall` |
| Median `Verifier` latency (ms) | 0.082 | `attribution_micro.median_verify_latency_ms` |
| P95 `Verifier` latency (ms) | 0.211 | `attribution_micro.p95_verify_latency_ms` |
| Pytest tests collected | 39 | `pytest_tests_collected` |
| Line coverage on `evidor` (%) | 84.95 | `line_coverage_percent` |

![Offline eval chart](assets/charts/offline_eval.png)

Script entry points: [`benchmarks/run_offline_eval.py`](benchmarks/run_offline_eval.py), [`scripts/refresh_benchmark_results.py`](scripts/refresh_benchmark_results.py), [`benchmarks/render_charts.py`](benchmarks/render_charts.py).

These numbers are not claims on public RAG leaderboards; they measure the committed offline fixture and CI coverage on the recorded runner.

## Comparison

| | **evidor** | **Guardrails AI** | **LangChain validators** |
| --- | --- | --- | --- |
| Primary job | Pre-speech span-level grounding and abstain | Schema and policy guards on model I/O | Runnable chains with optional retrieval |
| Citation model | Manifest + exact `[start,end)` spans | Varies by validator | Usually chunk IDs, not char spans |
| Default offline CI | Yes (extractive engine, no keys) | Partial (depends on validator) | Partial (mock LLMs common) |
| Audit export | JSON bundle with digests and checks | Varies | Application-defined |

| | **evidor** | **RAGAS** | **TruLens** |
| --- | --- | --- | --- |
| Primary job | Block bad claims before emission | Offline/online RAG evaluation metrics | Trace and score app runs |
| When it runs | Inline on every answer draft | Batch eval jobs | Instrumented app runtime |
| Abstain contract | First-class `Abstain` reasons | N/A (scores only) | N/A (scores only) |

`evidor` complements eval frameworks: use RAGAS or TruLens to measure quality over time, and `evidor` to enforce cite-or-abstain at the agent boundary.

## Roadmap

See [ROADMAP.md](ROADMAP.md). Planned work is tracked as GitHub issues (seed locally with `python scripts/seed_backlog_issues.py --use-gh` when `gh` is authenticated). Look for [`good first issue`](https://github.com/jian-hong/evidor/labels/good%20first%20issue) and [`help wanted`](https://github.com/jian-hong/evidor/labels/help%20wanted) labels.

Shipped in **v0.1.0**: soft vs hard abstain policies, per-claim confidence under soft policy, compliance audit JSON export ([CHANGELOG.md](CHANGELOG.md)).

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), and [SECURITY.md](SECURITY.md). New contributors: open [issues labeled `good first issue`](https://github.com/jian-hong/evidor/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) or pick a [`help wanted`](https://github.com/jian-hong/evidor/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22) roadmap item and comment before large PRs.

## License

MIT. See [LICENSE](LICENSE). Author: **Jian Hong (Gerald) Oo**.