"""Integration tests for pre-speech agent guard, ExtractiveEngine, and LLMEngine."""

from __future__ import annotations

import json
from pathlib import Path

from evidor import (
    AbstainReason,
    Answer,
    Claim,
    LLMEngine,
    Manifest,
    answer,
    build_claim_from_quote,
    guard,
    guard_draft,
)

REPO_DOCS = Path(__file__).resolve().parent.parent / "docs"


class _StubLLMClient:
    def __init__(self, response_text: str) -> None:
        self._response_text = response_text

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        assert "Session Documents:" in user_prompt
        return self._response_text


def test_guard_blocks_unverified_claim_and_preserves_grounded_answer() -> None:
    manifest = Manifest.from_directory(REPO_DOCS)
    good_claim = build_claim_from_quote(
        "Starter plans cost $49 per seat per month.",
        source_id="company_overview.md",
        quote="Starter plans cost $49 per seat per month with self-serve onboarding.",
        manifest=manifest,
    )
    safe = guard(Answer.from_claims([good_claim]), manifest)
    assert safe.is_grounded
    assert safe.claims[0].quote == (
        "Starter plans cost $49 per seat per month with self-serve onboarding."
    )

    bad_claim = Claim.from_span(
        "Starter plans cost $19 per seat per month.",
        source_id="company_overview.md",
        start=good_claim.start,
        end=good_claim.end,
    )
    blocked = guard(Answer.from_claims([good_claim, bad_claim]), manifest)
    assert blocked.is_abstained
    assert blocked.abstain is not None
    assert blocked.abstain.reason == AbstainReason.UNSUPPORTED_CLAIM
    assert blocked.abstain.failed_claims == ("Starter plans cost $19 per seat per month.",)


def test_guard_draft_handles_outside_manifest_missing_quote_and_empty() -> None:
    manifest = Manifest.from_directory(REPO_DOCS)

    empty = guard_draft([], manifest)
    assert empty.abstain is not None
    assert empty.abstain.reason == AbstainReason.NO_EVIDENCE

    outside = guard_draft(
        [{"text": "Claim", "source_id": "nonexistent.md", "quote": "Claim"}],
        manifest,
    )
    assert outside.abstain is not None
    assert outside.abstain.reason == AbstainReason.OUTSIDE_MANIFEST

    missing_quote = guard_draft(
        [
            {
                "text": "Starter plans cost $49.",
                "source_id": "company_overview.md",
                "quote": "This exact sentence does not exist anywhere.",
            }
        ],
        manifest,
    )
    assert missing_quote.abstain is not None
    assert missing_quote.abstain.reason == AbstainReason.INVALID_SPAN


def test_extractive_engine_answers_multi_fact_question_and_abstains_when_missing() -> None:
    manifest = Manifest.from_directory(REPO_DOCS)

    grounded = answer("What is the Enterprise monthly uptime SLA and refund cap?", manifest)
    assert grounded.is_grounded
    assert len(grounded.claims) >= 2
    combined_text = " ".join(c.text for c in grounded.claims)
    assert "99.95%" in combined_text
    assert "30%" in combined_text
    for claim in grounded.claims:
        doc = manifest.require(claim.source_id)
        assert doc.text[claim.start : claim.end] == claim.quote

    unanswerable = answer("Does Kestrel Cloud support FedRAMP High in GovCloud?", manifest)
    assert unanswerable.is_abstained
    assert unanswerable.abstain is not None
    assert unanswerable.abstain.reason == AbstainReason.NO_EVIDENCE

    empty_manifest_ans = answer("What is Kestrel?", Manifest([]))
    assert empty_manifest_ans.abstain is not None
    assert empty_manifest_ans.abstain.reason == AbstainReason.NO_EVIDENCE


def test_llm_engine_verifies_grounded_json_and_blocks_hallucinations() -> None:
    manifest = Manifest.from_directory(REPO_DOCS)

    valid_payload = json.dumps(
        {
            "claims": [
                {
                    "text": "Enterprise workspaces retain telemetry logs for 365 days.",
                    "source_id": "security_policy.md",
                    "quote": "Enterprise workspaces retain telemetry logs for 365 days.",
                }
            ],
            "abstain": None,
        }
    )
    grounded = LLMEngine(_StubLLMClient(valid_payload)).answer(
        "How long are Enterprise logs retained?",
        manifest,
    )
    assert grounded.is_grounded
    assert grounded.claims[0].source_id == "security_policy.md"

    hallucinated_payload = json.dumps(
        {
            "claims": [
                {
                    "text": "Enterprise workspaces retain telemetry logs for 730 days.",
                    "source_id": "security_policy.md",
                    "quote": "Enterprise workspaces retain telemetry logs for 365 days.",
                }
            ],
            "abstain": None,
        }
    )
    blocked = LLMEngine(_StubLLMClient(hallucinated_payload)).answer(
        "How long are Enterprise logs retained?",
        manifest,
    )
    assert blocked.is_abstained
    assert blocked.abstain is not None
    assert blocked.abstain.reason == AbstainReason.UNSUPPORTED_CLAIM

    malformed = LLMEngine(_StubLLMClient("not-json-at-all")).answer("Any question?", manifest)
    assert malformed.is_abstained
    assert malformed.abstain is not None
    assert malformed.abstain.reason == AbstainReason.MALFORMED_OUTPUT
