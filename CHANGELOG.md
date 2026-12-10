# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - 2026-12-10

### Added

- Core `Answer` / `Claim` / `SpanRef` models with structured `Abstain` reasons.
- Session `Manifest` with SHA-256 document digests and symlink path traversal guards.
- `Verifier` with lexical coverage, numeric anchor checks, negation polarity checks, and optional NLI hooks.
- Pre-speech `guard()` and `guard_draft()` APIs plus `hard` / `soft` `AbstainPolicy`.
- Offline `ExtractiveEngine` and optional OpenAI-compatible `LLMEngine` (mock/offline CI path uses extractive only).
- CLI: `evidor answer`, `verify`, `guard`, `audit`, and `demo`.
- Compliance `export_audit_json()` bundles with `bundle_sha256`.
- Fictional Kestrel Cloud Systems demo corpus under `docs/`.
- Offline benchmark harness under `benchmarks/` with committed results JSON and matplotlib chart.
- GitHub Actions CI: ruff, mypy, pytest with coverage gate (>= 80%), README quickstart smoke test.

[0.1.0]: https://github.com/jian-hong/evidor/releases/tag/v0.1.0