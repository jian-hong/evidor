"""Unit tests for core Pydantic models (SpanRef, Claim, Abstain, Answer)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from evidor import AbstainReason, Answer, Claim, SpanRef


def test_span_ref_valid_and_format_tag() -> None:
    ref = SpanRef(source_id="service_sla.md", start=50, end=105, quote="99.95% SLA")
    assert ref.format_tag() == "[service_sla.md:50..105]"


@pytest.mark.parametrize(("start", "end"), [(10, 10), (20, 5), (-1, 5)])
def test_span_ref_rejects_invalid_bounds(start: int, end: int) -> None:
    with pytest.raises(ValidationError):
        SpanRef(source_id="doc.md", start=start, end=end)


def test_answer_enforces_exclusive_claims_xor_abstain() -> None:
    claim = Claim.from_span("Valid statement.", source_id="doc.md", start=0, end=16)

    with pytest.raises(ValidationError, match="at least one claim or an abstain"):
        Answer()

    with pytest.raises(ValidationError, match="cannot contain both"):
        Answer(
            claims=(claim,),
            abstain={"reason": "no_evidence", "detail": "Contradictory state"},
        )


def test_answer_render_text_for_grounded_and_abstained() -> None:
    grounded = Answer.from_claims(
        [
            Claim.from_span(
                "Starter plans cost $49 per seat.",
                source_id="pricing.md",
                start=10,
                end=42,
                quote="Starter plans cost $49 per seat.",
            )
        ]
    )
    assert grounded.is_grounded
    assert not grounded.is_abstained
    rendered = grounded.render_text()
    assert "[pricing.md:10..42]" in rendered
    assert 'quote: "Starter plans cost $49 per seat."' in rendered

    abstained = Answer.from_abstain(AbstainReason.NO_EVIDENCE, "No matching spans.")
    assert abstained.is_abstained
    assert not abstained.is_grounded
    assert abstained.render_text() == "ABSTAIN (no_evidence): No matching spans."
