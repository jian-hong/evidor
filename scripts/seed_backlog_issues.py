#!/usr/bin/env python3
"""Idempotently seed the 15 post-MVP backlog issues on GitHub with label 'enhancement'."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class BacklogIssue:
    title: str
    body: str
    labels: tuple[str, ...] = ("enhancement",)


BACKLOG_ISSUES: tuple[BacklogIssue, ...] = (
    BacklogIssue(
        title="PDF and HTML span mapping",
        body=(
            "## Summary\n"
            "Extend `Manifest` and `SpanRef` to ingest PDF and HTML sources while preserving "
            "deterministic mappings from extracted character spans back to PDF page numbers "
            "and HTML DOM offsets.\n\n"
            "## Acceptance Criteria\n"
            "- Deterministic HTML text extraction (`html.parser`) and optional PDF extra.\n"
            "- `SpanRef` sidecar map resolving `[start, end)` to page/DOM coordinates.\n"
            "- Unit tests covering multi-page and nested tag offset round-trips."
        ),
    ),
    BacklogIssue(
        title="Table cell citations",
        body=(
            "## Summary\n"
            "Support citing structured cells in Markdown, CSV, and HTML tables so numeric claims "
            "retain row-key and column-header context.\n\n"
            "## Acceptance Criteria\n"
            "- Parse Markdown pipe tables and CSV files into addressable cell spans.\n"
            "- Verify claim anchors against both the cell value and its row/column headers.\n"
            "- Tests for multi-column pricing and SLA tables."
        ),
    ),
    BacklogIssue(
        title="Streaming claim emission",
        body=(
            "## Summary\n"
            "Allow agents to stream claims sentence-by-sentence through `Verifier`, emitting "
            "verified claims immediately and abstaining on the first unverified claim.\n\n"
            "## Acceptance Criteria\n"
            "- Generator/async-iterator API (`stream_guard`) yielding verified `Claim` objects.\n"
            "- Configurable halt-on-first-failure behavior emitting a terminal `Abstain` event.\n"
            "- Deterministic unit tests simulating chunked token streams."
        ),
    ),
    BacklogIssue(
        title="Integration with sqlprobe (SQL row evidence)",
        body=(
            "## Summary\n"
            "Allow `evidor` claims to cite structured SQL query result rows produced by `sqlprobe` "
            "alongside document spans.\n\n"
            "## Acceptance Criteria\n"
            "- Adapter registering `sqlprobe` query digests and row slices in `Manifest`.\n"
            "- Verifier checks that claimed aggregates/values match cited row cells.\n"
            "- End-to-end integration example with an in-memory SQLite fixture."
        ),
    ),
    BacklogIssue(
        title="Integration with flowdag as a final gate",
        body=(
            "## Summary\n"
            "Provide a reusable terminal gate node for `flowdag` DAG workflows so multi-step "
            "agents cannot publish ungrounded answers.\n\n"
            "## Acceptance Criteria\n"
            "- Callable node wrapper accepting upstream draft claims and session `Manifest`.\n"
            "- Emits verified `Answer` or routes abstentions to a fallback branch.\n"
            "- Contract tests validating DAG state transitions."
        ),
    ),
    BacklogIssue(
        title="UI: hover claim -> highlight span",
        body=(
            "## Summary\n"
            "Build a zero-build HTML/JS inspection view that renders verified claims next to "
            "session documents and highlights `[start, end)` spans on hover.\n\n"
            "## Acceptance Criteria\n"
            "- CLI export (`evidor render-html --docs ... --answer ... --out report.html`).\n"
            "- Self-contained single HTML file with keyboard and hover span highlighting.\n"
            "- Snapshot/DOM structure test verifying escaped text and exact slice offsets."
        ),
    ),
    BacklogIssue(
        title="Multilingual support",
        body=(
            "## Summary\n"
            "Extend sentence segmentation, lexical tokenization, and negation detection beyond "
            "English to support CJK and European languages.\n\n"
            "## Acceptance Criteria\n"
            "- Unicode sentence splitter handling fullwidth CJK stops without offset drift.\n"
            "- Character n-gram / script-aware overlap fallback for unspaced scripts.\n"
            "- Multilingual test fixtures (Chinese, Spanish, German, Japanese)."
        ),
    ),
    BacklogIssue(
        title="Confidence scores per claim",
        body=(
            "## Summary\n"
            "Expose a calibrated `confidence: float` field per verified `Claim` combining "
            "lexical coverage, anchor exactness, and optional NLI entailment probability.\n\n"
            "## Acceptance Criteria\n"
            "- Deterministic scoring formula documented on `ClaimCheck` and `Claim`.\n"
            "- Monotonicity unit tests (exact span match >= paraphrase >= borderline match)."
        ),
    ),
    BacklogIssue(
        title="Export audit JSON for compliance demos",
        body=(
            "## Summary\n"
            "Generate a self-contained compliance audit bundle capturing the question, "
            "`manifest_fingerprint`, per-document SHA-256 hashes, and every `ClaimCheck` trace.\n\n"
            "## Acceptance Criteria\n"
            "- `evidor audit` CLI flag/subcommand writing versioned JSON schema output.\n"
            "- Re-verification command confirming audit bundle matches current `docs/` hashes."
        ),
    ),
    BacklogIssue(
        title="Benchmark on a public attribution dataset",
        body=(
            "## Summary\n"
            "Add a reproducible evaluation harness measuring citation precision, recall, and "
            "false-attribution rejection on a public attribution benchmark subset.\n\n"
            "## Acceptance Criteria\n"
            "- Reproducible script under `benchmarks/` with cached tiny public fixture.\n"
            "- Markdown report comparing unguarded baseline vs `evidor` lexical and NLI modes."
        ),
    ),
    BacklogIssue(
        title="Soft vs hard abstain policies",
        body=(
            "## Summary\n"
            "Support configurable `AbstainPolicy` modes: `HARD` (reject whole answer if any "
            "claim fails) and `SOFT` (drop unverified claims if >=1 verified claim remains).\n\n"
            "## Acceptance Criteria\n"
            "- `policy` parameter on `guard()` and `--policy hard|soft` on `evidor` CLI.\n"
            "- Audit metadata recording dropped claims under `SOFT` mode.\n"
            "- Unit tests for all-pass, partial-pass, and all-fail drafts."
        ),
    ),
    BacklogIssue(
        title="Prompt templates that force citation format",
        body=(
            "## Summary\n"
            "Publish reusable prompt templates and JSON schemas engineered to elicit exact "
            "verbatim quotes and `source_id` bindings from tool-calling and chat LLMs.\n\n"
            "## Acceptance Criteria\n"
            "- Versioned prompt builder module (`evidor.prompts`) with JSON Schema export.\n"
            "- Few-shot examples covering grounded answers and clean abstentions."
        ),
    ),
    BacklogIssue(
        title="MCP tool: evidor.verify",
        body=(
            "## Summary\n"
            "Expose `evidor.verify` and `evidor.answer` via a stdio Model Context Protocol (MCP) "
            "server so IDE and cloud agents can verify citations before responding.\n\n"
            "## Acceptance Criteria\n"
            "- Lightweight MCP stdio server exposing `evidor.verify` and `evidor.answer` tools.\n"
            "- JSON-RPC unit tests covering valid verification and abstain responses."
        ),
    ),
    BacklogIssue(
        title="Docs: FDE pitch deck page",
        body=(
            "## Summary\n"
            "Create a concise architecture brief for forward-deployed engineers showing how "
            "`evidor` eliminates hallucinated citations in regulated enterprise workflows.\n\n"
            "## Acceptance Criteria\n"
            "- Architecture diagram (ASCII/Mermaid), failure matrix, and integration recipes.\n"
            "- Linked from `README.md` without marketing fluff."
        ),
    ),
    BacklogIssue(
        title="Fuzzer for malformed citations",
        body=(
            "## Summary\n"
            "Add a randomized / property-based fuzzer exercising `Verifier` and `guard_draft` "
            "against off-by-one spans, surrogate/UTF-8 edge cases, and mutated numbers.\n\n"
            "## Acceptance Criteria\n"
            "- Deterministic seedable fuzzer test in `tests/` running under 1 second in CI.\n"
            "- Zero unhandled exceptions across 1,000 mutated citation payloads."
        ),
    ),
)


def _fetch_existing_titles_api(repo: str, token: str) -> set[str]:
    url = f"https://api.github.com/repos/{repo}/issues?state=all&per_page=100"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        items = json.loads(resp.read().decode("utf-8"))
    return {str(item["title"]) for item in items if "pull_request" not in item}


def _create_issue_api(repo: str, token: str, issue: BacklogIssue) -> str:
    url = f"https://api.github.com/repos/{repo}/issues"
    payload = json.dumps(
        {
            "title": issue.title,
            "body": issue.body,
            "labels": list(issue.labels),
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        created = json.loads(resp.read().decode("utf-8"))
    return str(created["html_url"])


def _seed_via_gh_cli(repo: str) -> list[str]:
    existing_raw = subprocess.check_output(
        [
            "gh",
            "issue",
            "list",
            "--repo",
            repo,
            "--state",
            "all",
            "--limit",
            "100",
            "--json",
            "title",
        ],
        text=True,
    )
    existing_titles = {item["title"] for item in json.loads(existing_raw)}
    urls: list[str] = []
    for issue in BACKLOG_ISSUES:
        if issue.title in existing_titles:
            continue
        cmd = [
            "gh",
            "issue",
            "create",
            "--repo",
            repo,
            "--title",
            issue.title,
            "--body",
            issue.body,
        ]
        for label in issue.labels:
            cmd.extend(["--label", label])
        out = subprocess.check_output(cmd, text=True).strip()
        urls.append(out)
    return urls


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed the 15 evidor enhancement backlog issues.")
    parser.add_argument("--repo", default="jian-hong/evidor", help="Target owner/repo.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned issues as JSON without calling GitHub.",
    )
    parser.add_argument(
        "--use-gh",
        action="store_true",
        help="Create issues via local `gh issue create` CLI instead of GITHUB_TOKEN REST API.",
    )
    args = parser.parse_args(argv)

    if args.dry_run:
        print(
            json.dumps(
                [
                    {"title": i.title, "labels": list(i.labels), "body": i.body}
                    for i in BACKLOG_ISSUES
                ],
                indent=2,
            )
        )
        return 0

    if args.use_gh:
        created = _seed_via_gh_cli(args.repo)
        for url in created:
            print(url)
        return 0

    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Set GITHUB_TOKEN or pass --use-gh / --dry-run.")

    try:
        existing = _fetch_existing_titles_api(args.repo, token)
        for issue in BACKLOG_ISSUES:
            if issue.title in existing:
                print(f"skip (exists): {issue.title}")
                continue
            url = _create_issue_api(args.repo, token, issue)
            print(f"created: {url}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"GitHub API error {exc.code}: {detail}") from exc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
