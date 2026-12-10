"""Tests for soft/hard abstain policies and audit JSON export."""

from __future__ import annotations

import json
from pathlib import Path

from evidor import (
    AbstainPolicy,
    AbstainReason,
    Answer,
    Claim,
    Manifest,
    build_audit_bundle,
    export_audit_json,
    guard,
    verify,
)
from evidor.spans import find_quote_span

REPO_DOCS = Path(__file__).resolve().parent.parent / "docs"


def _manifest() -> Manifest:
    return Manifest.from_directory(REPO_DOCS)


def test_soft_policy_emits_partial_claims_with_dropped_list() -> None:
    manifest = _manifest()
    sla = manifest.require("service_sla.md").text
    span = find_quote_span(
        sla,
        "Enterprise plans carry a 99.95% monthly uptime SLA, "
        "whereas Starter plans do not include a financial uptime SLA.",
    )
    assert span is not None
    good = Claim.from_span(
        "Enterprise plans carry a 99.95% monthly uptime SLA.",
        source_id="service_sla.md",
        start=span.start,
        end=span.end,
    )
    bad = Claim.from_span(
        "Enterprise plans carry a 99.99% monthly uptime SLA.",
        source_id="service_sla.md",
        start=span.start,
        end=span.end,
    )
    result = guard(Answer.from_claims([good, bad]), manifest, policy=AbstainPolicy.SOFT)
    assert result.is_grounded
    assert len(result.claims) == 1
    assert result.dropped_claims == ("Enterprise plans carry a 99.99% monthly uptime SLA.",)
    assert result.claims[0].confidence is not None


def test_hard_policy_abstains_on_any_failed_claim() -> None:
    manifest = _manifest()
    sla = manifest.require("service_sla.md").text
    refund_quote = "Service credit refunds are capped at 30% of the monthly Enterprise invoice."
    span = find_quote_span(sla, refund_quote)
    assert span is not None
    good = Claim.from_span(
        "Service credit refunds are capped at 30% of the monthly Enterprise invoice.",
        source_id="service_sla.md",
        start=span.start,
        end=span.end,
    )
    bad = Claim.from_span(
        "Service credit refunds are capped at 50% of the monthly Enterprise invoice.",
        source_id="service_sla.md",
        start=span.start,
        end=span.end,
    )
    result = guard(Answer.from_claims([good, bad]), manifest, policy=AbstainPolicy.HARD)
    assert result.is_abstained
    assert result.abstain is not None
    assert result.abstain.reason == AbstainReason.UNSUPPORTED_CLAIM


def test_audit_bundle_contains_manifest_digests_and_bundle_hash() -> None:
    manifest = _manifest()
    sla = manifest.require("service_sla.md").text
    refund_quote = "Service credit refunds are capped at 30% of the monthly Enterprise invoice."
    span = find_quote_span(sla, refund_quote)
    assert span is not None
    ans = Answer.from_claims(
        [
            Claim.from_span(
                "Service credit refunds are capped at 30% of the monthly Enterprise invoice.",
                source_id="service_sla.md",
                start=span.start,
                end=span.end,
                quote=span.text,
            )
        ]
    )
    report = verify(ans, manifest)
    stamp = "2026-12-10T00:00:00+00:00"
    bundle = build_audit_bundle(
        question="What is the refund cap?",
        manifest=manifest,
        answer=ans,
        report=report,
        policy="hard",
        include_bundle_hash=True,
        generated_at=stamp,
    )
    assert bundle["schema_version"] == "evidor.audit.v1"
    assert bundle["manifest_fingerprint"] == manifest.fingerprint
    assert len(bundle["documents"]) == len(manifest)
    exported = export_audit_json(
        question="What is the refund cap?",
        manifest=manifest,
        answer=ans,
        report=report,
        policy="hard",
        generated_at=stamp,
    )
    parsed = json.loads(exported)
    assert parsed["bundle_sha256"] == bundle["bundle_sha256"]
