"""Unit tests for character-span extraction, quote matching, and segmentation."""

from __future__ import annotations

import pytest

from evidor import (
    AmbiguousSpanError,
    extract_span,
    find_quote_span,
    iter_sentence_spans,
    validate_span_bounds,
)


def test_extract_span_and_bounds_validation() -> None:
    text = "Alpha beta gamma."
    assert validate_span_bounds(text, 6, 10)
    assert extract_span(text, 6, 10) == "beta"
    assert not validate_span_bounds(text, 10, 6)
    assert not validate_span_bounds(text, 0, 99)
    with pytest.raises(ValueError, match="Invalid span"):
        extract_span(text, 0, 99)


def test_find_quote_span_exact_and_whitespace_normalized() -> None:
    doc = "Header\n\nCustomer data is encrypted\n  at rest using AES-256.\nFooter"
    exact = find_quote_span(doc, "using AES-256.")
    assert exact is not None
    assert doc[exact.start : exact.end] == "using AES-256."

    wrapped = find_quote_span(doc, "Customer data is encrypted at rest using AES-256.")
    assert wrapped is not None
    assert (
        doc[wrapped.start : wrapped.end] == "Customer data is encrypted\n  at rest using AES-256."
    )


def test_find_quote_span_uniqueness_and_near_offset() -> None:
    doc = "Tier: Starter ($49). Later section repeats Tier: Starter ($49)."
    with pytest.raises(AmbiguousSpanError):
        find_quote_span(doc, "Tier: Starter ($49).", require_unique=True)

    near_end = find_quote_span(doc, "Tier: Starter ($49).", near_offset=40)
    assert near_end is not None
    assert near_end.start > 20
    assert doc[near_end.start : near_end.end] == "Tier: Starter ($49)."


def test_iter_sentence_spans_preserves_exact_slices() -> None:
    doc = (
        "# Security Overview\n\n"
        "Kestrel Cloud Systems Inc. operates TLS 1.3 endpoints. "
        "Uptime is 99.95% monthly.\n"
        "- Retention is 30 days on Starter.\n"
        "1. Audit logs export in JSON.\n"
    )
    spans = iter_sentence_spans(doc)
    assert len(spans) == 4
    for sp in spans:
        assert doc[sp.start : sp.end] == sp.text
    assert spans[0].text == "Kestrel Cloud Systems Inc. operates TLS 1.3 endpoints."
    assert spans[1].text == "Uptime is 99.95% monthly."
    assert spans[2].text == "Retention is 30 days on Starter."
    assert spans[3].text == "Audit logs export in JSON."
