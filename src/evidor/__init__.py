"""evidor: Evidence-bound answering where every claim cites a source span or abstains."""

from __future__ import annotations

from evidor.audit import build_audit_bundle, export_audit_json
from evidor.engine import ExtractiveEngine
from evidor.llm import LLMClient, LLMEngine, OpenAICompatibleClient
from evidor.manifest import Document, Manifest
from evidor.models import (
    Abstain,
    AbstainReason,
    Answer,
    Claim,
    ClaimCheck,
    EntailmentLabel,
    EntailmentResult,
    SpanRef,
    VerificationReport,
)
from evidor.policy import AbstainPolicy
from evidor.spans import (
    AmbiguousSpanError,
    TextSpan,
    extract_span,
    find_all_quote_spans,
    find_quote_span,
    iter_sentence_spans,
    validate_span_bounds,
)
from evidor.verifier import (
    CallableEntailmentChecker,
    EntailmentChecker,
    Verifier,
    build_claim_from_quote,
    guard,
    guard_draft,
    verify,
)

__version__ = "0.1.0"


def answer(
    question: str,
    manifest: Manifest,
    *,
    llm_client: LLMClient | None = None,
    verifier: Verifier | None = None,
    max_claims: int = 3,
    min_question_recall: float = 0.45,
) -> Answer:
    """Answer a question using only spans from manifest, or return a structured Abstain."""
    if llm_client is not None:
        return LLMEngine(llm_client, verifier=verifier).answer(question, manifest)
    engine = ExtractiveEngine(
        max_claims=max_claims,
        min_question_recall=min_question_recall,
        verifier=verifier,
    )
    return engine.answer(question, manifest)


__all__ = [
    "AbstainPolicy",
    "Abstain",
    "AbstainReason",
    "AmbiguousSpanError",
    "Answer",
    "CallableEntailmentChecker",
    "Claim",
    "ClaimCheck",
    "Document",
    "EntailmentChecker",
    "EntailmentLabel",
    "EntailmentResult",
    "ExtractiveEngine",
    "LLMClient",
    "LLMEngine",
    "Manifest",
    "OpenAICompatibleClient",
    "SpanRef",
    "TextSpan",
    "VerificationReport",
    "Verifier",
    "__version__",
    "answer",
    "build_audit_bundle",
    "build_claim_from_quote",
    "export_audit_json",
    "extract_span",
    "find_all_quote_spans",
    "find_quote_span",
    "guard",
    "guard_draft",
    "iter_sentence_spans",
    "validate_span_bounds",
    "verify",
]
