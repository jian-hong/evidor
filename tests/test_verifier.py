"""Unit tests for lexical, anchor, negation, span, manifest, and NLI verification."""

from __future__ import annotations

from evidor import (
    AbstainReason,
    Answer,
    CallableEntailmentChecker,
    Claim,
    EntailmentLabel,
    EntailmentResult,
    Manifest,
    Verifier,
    find_quote_span,
    verify,
)


def _sample_manifest() -> Manifest:
    return Manifest.from_texts(
        {
            "security.md": (
                "Customer data is encrypted at rest using AES-256 and in transit using TLS 1.3.\n"
                "Enterprise plans include SAML 2.0 single sign-on (SSO), "
                "while Starter plans do not include SAML 2.0 single sign-on (SSO).\n"
            ),
            "sla.md": "Enterprise plans carry a 99.95% monthly uptime SLA.\n   \n",
        }
    )


def test_verifier_accepts_grounded_claim_and_resolves_quote() -> None:
    manifest = _sample_manifest()
    doc = manifest.require("security.md")
    span = find_quote_span(doc.text, "Customer data is encrypted at rest using AES-256")
    assert span is not None

    ans = Answer.from_claims(
        [
            Claim.from_span(
                "Customer data is encrypted at rest with AES-256.",
                source_id="security.md",
                start=span.start,
                end=span.end,
            )
        ]
    )
    report = verify(ans, manifest)
    assert report.passed
    assert report.abstain_reason is None
    assert report.claim_checks[0].resolved_span is not None
    assert report.claim_checks[0].resolved_span.quote == span.text


def test_verifier_refuses_source_outside_manifest() -> None:
    manifest = _sample_manifest()
    ans = Answer.from_claims(
        [Claim.from_span("External rumor.", source_id="untrusted.md", start=0, end=10)]
    )
    report = verify(ans, manifest)
    assert not report.passed
    assert report.abstain_reason == AbstainReason.OUTSIDE_MANIFEST


def test_verifier_rejects_out_of_bounds_whitespace_and_bad_quote() -> None:
    manifest = _sample_manifest()

    oob = Answer.from_claims(
        [Claim.from_span("Enterprise SLA.", source_id="sla.md", start=0, end=9999)]
    )
    assert verify(oob, manifest).abstain_reason == AbstainReason.INVALID_SPAN

    sla_text = manifest.require("sla.md").text
    ws_start = sla_text.index("\n")
    ws_only = Answer.from_claims(
        [Claim.from_span("Enterprise SLA.", source_id="sla.md", start=ws_start, end=len(sla_text))]
    )
    assert verify(ws_only, manifest).abstain_reason == AbstainReason.INVALID_SPAN

    bad_quote = Answer.from_claims(
        [
            Claim.from_span(
                "Enterprise plans carry a 99.95% monthly uptime SLA.",
                source_id="sla.md",
                start=0,
                end=51,
                quote="Fabricated quote text",
            )
        ]
    )
    assert verify(bad_quote, manifest).abstain_reason == AbstainReason.INVALID_SPAN


def test_verifier_catches_numeric_anchor_distortion() -> None:
    manifest = _sample_manifest()
    distorted = Answer.from_claims(
        [
            Claim.from_span(
                "Enterprise plans carry a 99.99% monthly uptime SLA.",
                source_id="sla.md",
                start=0,
                end=51,
            )
        ]
    )
    report = verify(distorted, manifest)
    assert not report.passed
    assert report.abstain_reason == AbstainReason.UNSUPPORTED_CLAIM
    assert "99.99%" in report.claim_checks[0].missing_anchors


def test_verifier_catches_negation_flip_but_allows_valid_clause_in_compound_span() -> None:
    manifest = _sample_manifest()
    sec_text = manifest.require("security.md").text
    sso_span = find_quote_span(
        sec_text,
        "Enterprise plans include SAML 2.0 single sign-on (SSO), "
        "while Starter plans do not include SAML 2.0 single sign-on (SSO).",
    )
    assert sso_span is not None

    valid_enterprise = Answer.from_claims(
        [
            Claim.from_span(
                "Enterprise plans include SAML 2.0 single sign-on (SSO).",
                source_id="security.md",
                start=sso_span.start,
                end=sso_span.end,
            )
        ]
    )
    assert verify(valid_enterprise, manifest).passed

    flipped_starter = Answer.from_claims(
        [
            Claim.from_span(
                "Starter plans include SAML 2.0 single sign-on (SSO).",
                source_id="security.md",
                start=sso_span.start,
                end=sso_span.end,
            )
        ]
    )
    flipped_report = verify(flipped_starter, manifest)
    assert not flipped_report.passed
    assert flipped_report.abstain_reason == AbstainReason.UNSUPPORTED_CLAIM
    assert "Negation polarity" in flipped_report.detail


def test_verifier_rejects_low_lexical_coverage() -> None:
    manifest = _sample_manifest()
    unrelated = Answer.from_claims(
        [
            Claim.from_span(
                "Dedicated Kubernetes clusters auto-scale across six continents.",
                source_id="sla.md",
                start=0,
                end=51,
            )
        ]
    )
    report = verify(unrelated, manifest)
    assert not report.passed
    assert report.abstain_reason == AbstainReason.UNSUPPORTED_CLAIM


def test_verifier_optional_nli_entailment_hook() -> None:
    manifest = _sample_manifest()
    claim = Claim.from_span(
        "Enterprise plans carry a 99.95% monthly uptime SLA.",
        source_id="sla.md",
        start=0,
        end=51,
    )
    ans = Answer.from_claims([claim])

    strict_nli = Verifier(
        entailment_checker=CallableEntailmentChecker(
            lambda premise, hypothesis: EntailmentResult(
                label=EntailmentLabel.CONTRADICTION,
                score=0.92,
            )
        )
    )
    rejected = strict_nli.verify(ans, manifest)
    assert not rejected.passed
    assert rejected.abstain_reason == AbstainReason.UNSUPPORTED_CLAIM

    passing_nli = Verifier(entailment_checker=CallableEntailmentChecker(lambda p, h: 0.94))
    accepted = passing_nli.verify(ans, manifest)
    assert accepted.passed
    assert accepted.claim_checks[0].entailment is not None
    assert accepted.claim_checks[0].entailment.score == 0.94
