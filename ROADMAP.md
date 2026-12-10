# Roadmap

Post-MVP enhancements for `evidor`. Use GitHub labels **`good first issue`** for small scoped tasks and **`help wanted`** for larger features. Seed the backlog with:

```bash
python scripts/seed_backlog_issues.py --use-gh   # requires authenticated gh CLI
```

Repository admins: create those labels and topics per [docs/REPO_SETTINGS.md](docs/REPO_SETTINGS.md).

## Shipped in v0.1.0

- **Soft vs hard abstain policies** (`AbstainPolicy`, partial emission with dropped claims).
- **Confidence scores per claim** (lexical / anchor signals under soft policy).
- **Export audit JSON for compliance demos** (`export_audit_json`, `bundle_sha256`).

## Document Formats and Structured Evidence

| # | Item | Label suggestion |
| ---: | --- | --- |
| 1 | PDF and HTML span mapping | `help wanted` |
| 2 | Table cell citations | `good first issue` |
| 3 | Integration with sqlprobe (SQL row evidence) | `help wanted` |

## Runtime, Agents, and Orchestration

| # | Item | Label suggestion |
| ---: | --- | --- |
| 4 | Streaming claim emission | `help wanted` |
| 5 | Integration with flowdag as a final gate | `help wanted` |
| 6 | Prompt templates that force citation format | `good first issue` |
| 7 | MCP tool: `evidor.verify` | `help wanted` |

## Verification Quality and Evaluation

| # | Item | Label suggestion |
| ---: | --- | --- |
| 8 | Multilingual support | `help wanted` |
| 9 | Benchmark on a public attribution dataset | `help wanted` |
| 10 | Fuzzer for malformed citations | `good first issue` |

## Compliance, UI, and Adoption

| # | Item | Label suggestion |
| ---: | --- | --- |
| 11 | UI: hover claim -> highlight span | `help wanted` |
| 12 | Docs: FDE pitch deck page | `good first issue` |