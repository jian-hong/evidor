"""Core Pydantic data structures for evidence-bound answers and verification."""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AbstainReason(StrEnum):
    """Structured reason explaining why evidor refused to emit an answer."""

    NO_EVIDENCE = "no_evidence"
    OUTSIDE_MANIFEST = "outside_manifest"
    INVALID_SPAN = "invalid_span"
    UNSUPPORTED_CLAIM = "unsupported_claim"
    MALFORMED_OUTPUT = "malformed_output"


class SpanRef(BaseModel):
    """Half-open character span [start, end) inside an in-session source document."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: str = Field(min_length=1)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str | None = None

    @model_validator(mode="after")
    def _check_interval(self) -> SpanRef:
        if self.end <= self.start:
            msg = f"Span end ({self.end}) must be greater than start ({self.start})."
            raise ValueError(msg)
        if not self.source_id.strip():
            raise ValueError("source_id must not be blank.")
        return self

    def format_tag(self) -> str:
        """Render a compact citation tag such as [service_sla.md:120..184]."""
        return f"[{self.source_id}:{self.start}..{self.end}]"


class Claim(BaseModel):
    """A single atomic factual claim bound to a character span in a manifest source."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str = Field(min_length=1)
    citation: SpanRef
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _check_non_blank(self) -> Claim:
        if not self.text.strip():
            raise ValueError("Claim text must not be blank.")
        return self

    @classmethod
    def from_span(
        cls,
        text: str,
        *,
        source_id: str,
        start: int,
        end: int,
        quote: str | None = None,
        confidence: float | None = None,
    ) -> Claim:
        """Convenience constructor building a Claim and its SpanRef together."""
        return cls(
            text=text,
            citation=SpanRef(source_id=source_id, start=start, end=end, quote=quote),
            confidence=confidence,
        )

    @property
    def source_id(self) -> str:
        return self.citation.source_id

    @property
    def start(self) -> int:
        return self.citation.start

    @property
    def end(self) -> int:
        return self.citation.end

    @property
    def quote(self) -> str | None:
        return self.citation.quote


class Abstain(BaseModel):
    """Structured abstention emitted when claims cannot be grounded in manifest spans."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: AbstainReason
    detail: str = Field(min_length=1)
    failed_claims: tuple[str, ...] = ()


class Answer(BaseModel):
    """Evidence-bound output: either one or more cited claims, or an explicit abstain."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claims: tuple[Claim, ...] = ()
    abstain: Abstain | None = None
    dropped_claims: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _check_exclusive_outcome(self) -> Answer:
        has_claims = len(self.claims) > 0
        has_abstain = self.abstain is not None
        if has_claims and has_abstain:
            raise ValueError("Answer cannot contain both claims and an abstain payload.")
        if not has_claims and not has_abstain:
            raise ValueError("Answer must contain at least one claim or an abstain payload.")
        return self

    @classmethod
    def from_claims(
        cls,
        claims: Sequence[Claim],
        *,
        dropped_claims: Sequence[str] = (),
    ) -> Answer:
        return cls(claims=tuple(claims), abstain=None, dropped_claims=tuple(dropped_claims))

    @classmethod
    def from_abstain(
        cls,
        reason: AbstainReason,
        detail: str,
        *,
        failed_claims: Sequence[str] = (),
    ) -> Answer:
        return cls(
            claims=(),
            abstain=Abstain(
                reason=reason,
                detail=detail,
                failed_claims=tuple(failed_claims),
            ),
        )

    @property
    def is_abstained(self) -> bool:
        return self.abstain is not None

    @property
    def is_grounded(self) -> bool:
        return self.abstain is None and len(self.claims) > 0

    def render_text(self) -> str:
        """Format the answer as human-readable terminal output."""
        if self.abstain is not None:
            return f"ABSTAIN ({self.abstain.reason.value}): {self.abstain.detail}"
        lines: list[str] = []
        for idx, claim in enumerate(self.claims, start=1):
            conf = f" (confidence {claim.confidence:.2f})" if claim.confidence is not None else ""
            lines.append(f"{idx}. {claim.text} {claim.citation.format_tag()}{conf}")
            if claim.citation.quote:
                lines.append(f'   quote: "{claim.citation.quote}"')
        if self.dropped_claims:
            lines.append(f"dropped: {', '.join(self.dropped_claims)}")
        return "\n".join(lines)


class EntailmentLabel(StrEnum):
    """Three-way Natural Language Inference label."""

    ENTAILMENT = "entailment"
    NEUTRAL = "neutral"
    CONTRADICTION = "contradiction"


class EntailmentResult(BaseModel):
    """Result returned by an optional NLI / semantic entailment checker."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: EntailmentLabel
    score: float = Field(ge=0.0, le=1.0)


class ClaimCheck(BaseModel):
    """Per-claim diagnostic emitted by the Verifier."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_index: int = Field(ge=0)
    claim_text: str
    source_id: str
    passed: bool
    failure_reason: AbstainReason | None = None
    detail: str = ""
    lexical_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    missing_anchors: tuple[str, ...] = ()
    entailment: EntailmentResult | None = None
    resolved_span: SpanRef | None = None


class VerificationReport(BaseModel):
    """Aggregate verification outcome across an Answer's claims."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    passed: bool
    abstain_reason: AbstainReason | None = None
    detail: str = ""
    manifest_fingerprint: str = ""
    claim_checks: tuple[ClaimCheck, ...] = ()
