# Roadmap

Post-MVP enhancements planned for `evidor`, organized by capability area. Each item corresponds to an `enhancement` backlog issue.

## Document Formats and Structured Evidence

1. **PDF and HTML span mapping** - Map normalized text character spans back to PDF page/bounding-box coordinates and HTML DOM offsets.
2. **Table cell citations** - Address structured Markdown, CSV, and HTML table cells (`row`, `col`, header context) as first-class `SpanRef` targets.
3. **Integration with sqlprobe (SQL row evidence)** - Bind claims over relational data to deterministic query digests and primary-key row slices from `sqlprobe`.

## Runtime, Agents, and Orchestration

4. **Streaming claim emission** - Verify and emit grounded claims incrementally as tokens stream, halting or abstaining on the first unverified claim.
5. **Integration with flowdag as a final gate** - Provide a drop-in terminal verification node for `flowdag` pipelines before external side effects or user replies.
6. **Soft vs hard abstain policies** - Support configurable policies: hard whole-answer abstain vs soft partial emission that strips unverified claims and records warnings.
7. **Prompt templates that force citation format** - Ship model-tested system prompts and JSON schemas that maximize exact quote and span compliance across LLM providers.
8. **MCP tool: `evidor.verify`** - Expose `evidor.verify` and `evidor.answer` over a Model Context Protocol (MCP) server so tool-calling agents can self-check drafts.

## Verification Quality and Evaluation

9. **Multilingual support** - Add Unicode-aware tokenization, CJK span segmentation, and multilingual negation/anchor extractors.
10. **Confidence scores per claim** - Combine lexical coverage, anchor exactness, and NLI probabilities into calibrated per-claim confidence intervals.
11. **Benchmark on a public attribution dataset** - Publish reproducible precision/recall and false-attribution benchmarks on public citation datasets (e.g., ALCE / AttrScore subsets).
12. **Fuzzer for malformed citations** - Property-based fuzzing suite generating off-by-one spans, Unicode boundary splits, spoofed `source_id` paths, and mutated numbers.

## Compliance, UI, and Adoption

13. **UI: hover claim -> highlight span** - Lightweight self-contained HTML/JS viewer where hovering a rendered claim highlights the exact character slice in the source document.
14. **Export audit JSON for compliance demos** - Emit signed/hashed audit bundles (`manifest_fingerprint`, document SHA-256 digests, per-claim `ClaimCheck` traces, timestamps).
15. **Docs: FDE pitch deck page** - Concise architecture and deployment walkthrough showing forward-deployed engineers how to drop `evidor` in front of enterprise RAG agents.
