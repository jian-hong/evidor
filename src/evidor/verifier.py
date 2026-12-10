"""Evidence verifier and pre-speech agent guard."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol

from evidor.manifest import Manifest
from evidor.models import (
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
from evidor.spans import AmbiguousSpanError, find_quote_span, validate_span_bounds

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "being",
        "by",
        "for",
        "from",
        "had",
        "has",
        "have",
        "he",
        "her",
        "hers",
        "him",
        "his",
        "in",
        "into",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "our",
        "ours",
        "she",
        "so",
        "such",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "to",
        "up",
        "us",
        "was",
        "we",
        "were",
        "which",
        "who",
        "will",
        "with",
        "would",
        "you",
        "your",
    }
)

_NEGATION_WORDS = frozenset(
    {
        "no",
        "not",
        "never",
        "none",
        "neither",
        "nor",
        "without",
        "cannot",
        "cant",
        "doesnt",
        "dont",
        "didnt",
        "isnt",
        "arent",
        "wasnt",
        "werent",
        "wont",
        "wouldnt",
        "shouldnt",
        "couldnt",
        "unsupported",
        "unavailable",
        "prohibited",
        "forbidden",
        "disallowed",
    }
)

_ANCHOR_RE = re.compile(r"(?<![A-Za-z0-9])[$€£]?\d+(?:,\d{3})*(?:\.\d+)?%?(?![A-Za-z0-9])")
_WORD_RE = re.compile(r"[a-z0-9']+")
_CLAUSE_SPLIT_RE = re.compile(
    r"(?:[,;:]|\bwhile\b|\bwhereas\b|\bbut\b|\bhowever\b|\balthough\b)",
    re.IGNORECASE,
)


def stem_token(token: str) -> str:
    """Lightweight deterministic English stemmer for lexical overlap checks."""
    word = token.lower().replace("'", "")
    if len(word) <= 3 or any(ch.isdigit() for ch in word):
        return word
    if word.endswith(("izations", "isations")) and len(word) > 9:
        return word[:-8] + "iz"
    if word.endswith(("ization", "isation")) and len(word) > 8:
        return word[:-7] + "iz"
    if word.endswith(("izes", "ises", "ized", "ised")) and len(word) > 5:
        return word[:-4] + "iz"
    if word.endswith(("ize", "ise")) and len(word) > 4:
        return word[:-3] + "iz"
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ations") and len(word) > 7:
        return word[:-6] + "ate"
    if word.endswith("ation") and len(word) > 6:
        return word[:-5] + "ate"
    if word.endswith(("ctions", "ptions")) and len(word) > 7:
        return word[:-4]
    if word.endswith(("ction", "ption")) and len(word) > 6:
        return word[:-3]
    if word.endswith("ments") and len(word) > 6:
        return word[:-5]
    if word.endswith("ment") and len(word) > 5:
        return word[:-4]
    if word.endswith("ingly") and len(word) > 6:
        return word[:-5]
    if word.endswith("ing") and len(word) > 5:
        base = word[:-3]
        if len(base) >= 3 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if word.endswith("ed") and len(word) > 4:
        base = word[:-2]
        if len(base) >= 3 and base[-1] == base[-2]:
            base = base[:-1]
        if base.endswith("at") and len(base) > 4:
            return base + "e"
        return base
    if word.endswith(("ses", "xes", "zes", "ches", "shes")) and len(word) > 4:
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def extract_raw_words(text: str) -> list[str]:
    """Return lowercased alphanumeric tokens with apostrophes stripped."""
    out: list[str] = []
    for raw in _WORD_RE.findall(text.lower()):
        cleaned = raw.replace("'", "")
        if cleaned:
            out.append(cleaned)
    return out


def extract_content_stems(text: str, *, extra_stopwords: frozenset[str] = frozenset()) -> set[str]:
    """Extract normalized content-word stems excluding stopwords and negation markers."""
    stems: set[str] = set()
    blocked = _STOPWORDS | extra_stopwords
    for word in extract_raw_words(text):
        if word in blocked or word in _NEGATION_WORDS:
            continue
        stems.add(stem_token(word))
    return stems


def extract_anchors(text: str) -> set[str]:
    """Extract numeric, currency, and percentage anchors with thousand-commas normalized."""
    return {m.group(0).replace(",", "") for m in _ANCHOR_RE.finditer(text)}


def _normalize_ws(text: str) -> str:
    return " ".join(text.split())


def _has_negation_mismatch(span_text: str, claim_text: str) -> bool:
    if _normalize_ws(claim_text).lower() in _normalize_ws(span_text).lower():
        return False

    claim_clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(claim_text) if c.strip()]
    span_clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(span_text) if c.strip()]
    if not claim_clauses or not span_clauses:
        return False

    for c_clause in claim_clauses:
        c_words = set(extract_raw_words(c_clause))
        c_neg = bool(c_words & _NEGATION_WORDS)
        c_stems = extract_content_stems(c_clause)

        best_s_clause = span_text
        if len(span_clauses) > 1 and c_stems:
            scored = [
                (
                    len(c_stems & extract_content_stems(s_clause)),
                    int((bool(set(extract_raw_words(s_clause)) & _NEGATION_WORDS)) == c_neg),
                    s_clause,
                )
                for s_clause in span_clauses
            ]
            best_overlap, _, candidate = max(scored, key=lambda item: (item[0], item[1]))
            if best_overlap >= 1:
                best_s_clause = candidate

        s_words = set(extract_raw_words(best_s_clause))
        s_neg = bool(s_words & _NEGATION_WORDS)
        if c_neg != s_neg:
            return True
    return False


class EntailmentChecker(Protocol):
    """Protocol for pluggable NLI / semantic entailment verifiers."""

    def check(self, premise: str, hypothesis: str) -> EntailmentResult:
        """Evaluate whether premise entails hypothesis."""


class CallableEntailmentChecker:
    """Adapter turning a Python callable into an EntailmentChecker."""

    def __init__(
        self,
        fn: Callable[[str, str], EntailmentResult | bool | float],
    ) -> None:
        self._fn = fn

    def check(self, premise: str, hypothesis: str) -> EntailmentResult:
        result = self._fn(premise, hypothesis)
        if isinstance(result, EntailmentResult):
            return result
        if isinstance(result, bool):
            return EntailmentResult(
                label=EntailmentLabel.ENTAILMENT if result else EntailmentLabel.NEUTRAL,
                score=1.0 if result else 0.0,
            )
        score = float(result)
        return EntailmentResult(
            label=EntailmentLabel.ENTAILMENT if score >= 0.5 else EntailmentLabel.NEUTRAL,
            score=max(0.0, min(1.0, score)),
        )


class Verifier:
    """Verifies manifest membership, span integrity, lexical grounding, and optional NLI."""

    def __init__(
        self,
        *,
        min_token_coverage: float = 0.6,
        require_anchor_match: bool = True,
        check_negation: bool = True,
        allow_quote_whitespace_norm: bool = False,
        entailment_checker: EntailmentChecker | None = None,
        min_entailment_score: float = 0.5,
    ) -> None:
        if not 0.0 <= min_token_coverage <= 1.0:
            raise ValueError("min_token_coverage must be between 0.0 and 1.0.")
        if not 0.0 <= min_entailment_score <= 1.0:
            raise ValueError("min_entailment_score must be between 0.0 and 1.0.")
        self.min_token_coverage = min_token_coverage
        self.require_anchor_match = require_anchor_match
        self.check_negation = check_negation
        self.allow_quote_whitespace_norm = allow_quote_whitespace_norm
        self.entailment_checker = entailment_checker
        self.min_entailment_score = min_entailment_score

    def check_claim(self, claim: Claim, manifest: Manifest, *, index: int = 0) -> ClaimCheck:
        """Verify a single Claim against the session Manifest."""
        ref = claim.citation
        doc = manifest.get(ref.source_id)
        if doc is None:
            return ClaimCheck(
                claim_index=index,
                claim_text=claim.text,
                source_id=ref.source_id,
                passed=False,
                failure_reason=AbstainReason.OUTSIDE_MANIFEST,
                detail=f"Source '{ref.source_id}' is not in the active session manifest.",
            )

        if not validate_span_bounds(doc.text, ref.start, ref.end):
            return ClaimCheck(
                claim_index=index,
                claim_text=claim.text,
                source_id=ref.source_id,
                passed=False,
                failure_reason=AbstainReason.INVALID_SPAN,
                detail=(
                    f"Span [{ref.start}, {ref.end}) is out of bounds for "
                    f"'{ref.source_id}' (length {len(doc.text)})."
                ),
            )

        span_text = doc.text[ref.start : ref.end]
        if not span_text.strip():
            return ClaimCheck(
                claim_index=index,
                claim_text=claim.text,
                source_id=ref.source_id,
                passed=False,
                failure_reason=AbstainReason.INVALID_SPAN,
                detail=(
                    f"Span [{ref.start}, {ref.end}) in '{ref.source_id}' contains only whitespace."
                ),
            )

        if ref.quote is not None:
            quote_matches = (
                _normalize_ws(ref.quote) == _normalize_ws(span_text)
                if self.allow_quote_whitespace_norm
                else ref.quote == span_text
            )
            if not quote_matches:
                return ClaimCheck(
                    claim_index=index,
                    claim_text=claim.text,
                    source_id=ref.source_id,
                    passed=False,
                    failure_reason=AbstainReason.INVALID_SPAN,
                    detail=(
                        f"Quote mismatch for '{ref.source_id}' at [{ref.start}, {ref.end}): "
                        f"quote does not match document slice."
                    ),
                )

        resolved_span = SpanRef(
            source_id=ref.source_id,
            start=ref.start,
            end=ref.end,
            quote=span_text,
        )

        if self.require_anchor_match:
            claim_anchors = extract_anchors(claim.text)
            span_anchors = extract_anchors(span_text)
            missing_anchors = tuple(sorted(claim_anchors - span_anchors))
            if missing_anchors:
                return ClaimCheck(
                    claim_index=index,
                    claim_text=claim.text,
                    source_id=ref.source_id,
                    passed=False,
                    failure_reason=AbstainReason.UNSUPPORTED_CLAIM,
                    detail=(
                        f"Claim contains numeric/unit anchors absent from cited span: "
                        f"{', '.join(missing_anchors)}."
                    ),
                    missing_anchors=missing_anchors,
                    resolved_span=resolved_span,
                )

        claim_stems = extract_content_stems(claim.text)
        span_stems = extract_content_stems(span_text)
        if not claim_stems:
            claim_anchors = extract_anchors(claim.text)
            span_anchors = extract_anchors(span_text)
            coverage = 1.0 if (claim_anchors and claim_anchors <= span_anchors) else 0.0
        else:
            coverage = len(claim_stems & span_stems) / len(claim_stems)

        if self.check_negation and _has_negation_mismatch(span_text, claim.text):
            return ClaimCheck(
                claim_index=index,
                claim_text=claim.text,
                source_id=ref.source_id,
                passed=False,
                failure_reason=AbstainReason.UNSUPPORTED_CLAIM,
                detail="Negation polarity mismatch between claim and cited span.",
                lexical_coverage=coverage,
                resolved_span=resolved_span,
            )

        if coverage < self.min_token_coverage:
            return ClaimCheck(
                claim_index=index,
                claim_text=claim.text,
                source_id=ref.source_id,
                passed=False,
                failure_reason=AbstainReason.UNSUPPORTED_CLAIM,
                detail=(
                    f"Lexical coverage {coverage:.2f} is below threshold "
                    f"{self.min_token_coverage:.2f} for '{ref.source_id}'."
                ),
                lexical_coverage=coverage,
                resolved_span=resolved_span,
            )

        entailment: EntailmentResult | None = None
        if self.entailment_checker is not None:
            entailment = self.entailment_checker.check(span_text, claim.text)
            if (
                entailment.label != EntailmentLabel.ENTAILMENT
                or entailment.score < self.min_entailment_score
            ):
                return ClaimCheck(
                    claim_index=index,
                    claim_text=claim.text,
                    source_id=ref.source_id,
                    passed=False,
                    failure_reason=AbstainReason.UNSUPPORTED_CLAIM,
                    detail=(
                        f"NLI entailment failed (label={entailment.label.value}, "
                        f"score={entailment.score:.2f})."
                    ),
                    lexical_coverage=coverage,
                    entailment=entailment,
                    resolved_span=resolved_span,
                )

        return ClaimCheck(
            claim_index=index,
            claim_text=claim.text,
            source_id=ref.source_id,
            passed=True,
            detail="Verified against cited source span.",
            lexical_coverage=coverage,
            entailment=entailment,
            resolved_span=resolved_span,
        )

    def verify(self, answer: Answer, manifest: Manifest) -> VerificationReport:
        """Verify an entire Answer object against the session Manifest."""
        if answer.is_abstained:
            assert answer.abstain is not None
            return VerificationReport(
                passed=True,
                abstain_reason=answer.abstain.reason,
                detail=answer.abstain.detail,
                manifest_fingerprint=manifest.fingerprint,
                claim_checks=(),
            )

        checks = tuple(
            self.check_claim(claim, manifest, index=idx) for idx, claim in enumerate(answer.claims)
        )
        failures = [chk for chk in checks if not chk.passed]
        if failures:
            first = failures[0]
            assert first.failure_reason is not None
            return VerificationReport(
                passed=False,
                abstain_reason=first.failure_reason,
                detail=f"Claim {first.claim_index + 1} failed verification: {first.detail}",
                manifest_fingerprint=manifest.fingerprint,
                claim_checks=checks,
            )

        return VerificationReport(
            passed=True,
            abstain_reason=None,
            detail=f"All {len(checks)} claim(s) verified.",
            manifest_fingerprint=manifest.fingerprint,
            claim_checks=checks,
        )


def verify(
    answer: Answer,
    manifest: Manifest,
    *,
    verifier: Verifier | None = None,
) -> VerificationReport:
    """Convenience function to verify an Answer against a Manifest."""
    active_verifier = verifier or Verifier()
    return active_verifier.verify(answer, manifest)


def _claim_confidence(chk: ClaimCheck) -> float:
    base = chk.lexical_coverage
    if chk.entailment is not None:
        return min(1.0, max(base, chk.entailment.score))
    return base


def _enrich_claim(orig: Claim, chk: ClaimCheck) -> Claim:
    return Claim(
        text=orig.text,
        citation=chk.resolved_span or orig.citation,
        confidence=_claim_confidence(chk),
    )


def guard(
    answer: Answer,
    manifest: Manifest,
    *,
    verifier: Verifier | None = None,
    policy: AbstainPolicy = AbstainPolicy.HARD,
) -> Answer:
    """Pre-speech gate for agents: returns verified claims or converts to Abstain."""
    if answer.is_abstained:
        return answer
    active = verifier or Verifier()
    if policy == AbstainPolicy.SOFT:
        kept: list[Claim] = []
        dropped: list[str] = []
        for idx, claim in enumerate(answer.claims):
            chk = active.check_claim(claim, manifest, index=idx)
            if chk.passed:
                kept.append(_enrich_claim(claim, chk))
            else:
                dropped.append(claim.text)
        if kept:
            return Answer.from_claims(kept, dropped_claims=dropped)
        first_chk = active.check_claim(answer.claims[0], manifest, index=0)
        reason = first_chk.failure_reason or AbstainReason.UNSUPPORTED_CLAIM
        detail = first_chk.detail or "All claims failed verification under soft abstain policy."
        return Answer.from_abstain(reason, detail, failed_claims=dropped)

    report = verify(answer, manifest, verifier=active)
    if not report.passed:
        assert report.abstain_reason is not None
        failed = [chk.claim_text for chk in report.claim_checks if not chk.passed]
        return Answer.from_abstain(
            reason=report.abstain_reason,
            detail=report.detail,
            failed_claims=failed,
        )
    enriched_claims = [
        _enrich_claim(orig, chk)
        for orig, chk in zip(answer.claims, report.claim_checks, strict=True)
    ]
    return Answer.from_claims(enriched_claims)


def build_claim_from_quote(
    text: str,
    *,
    source_id: str,
    quote: str,
    manifest: Manifest,
    require_unique: bool = False,
) -> Claim:
    """Locate quote inside manifest[source_id] and construct a Claim with exact char offsets."""
    doc = manifest.get(source_id)
    if doc is None:
        msg = f"Source '{source_id}' is not in the active session manifest."
        raise KeyError(msg)
    span = find_quote_span(doc.text, quote, require_unique=require_unique)
    if span is None:
        msg = f"Quote not found in '{source_id}'."
        raise ValueError(msg)
    return Claim.from_span(
        text,
        source_id=source_id,
        start=span.start,
        end=span.end,
        quote=span.text,
    )


def guard_draft(
    draft_claims: Sequence[Mapping[str, Any]],
    manifest: Manifest,
    *,
    verifier: Verifier | None = None,
    policy: AbstainPolicy = AbstainPolicy.HARD,
) -> Answer:
    """Validate raw agent/LLM claim dicts (with offsets or verbatim quotes) before speaking."""
    if not draft_claims:
        return Answer.from_abstain(
            AbstainReason.NO_EVIDENCE,
            "Draft contained zero candidate claims.",
        )

    built_claims: list[Claim] = []
    for idx, item in enumerate(draft_claims, start=1):
        text = str(item.get("text", "")).strip()
        source_id = str(item.get("source_id", "")).strip()
        if not text or not source_id:
            return Answer.from_abstain(
                AbstainReason.MALFORMED_OUTPUT,
                f"Draft claim {idx} is missing non-empty 'text' or 'source_id'.",
                failed_claims=[text] if text else (),
            )

        doc = manifest.get(source_id)
        if doc is None:
            return Answer.from_abstain(
                AbstainReason.OUTSIDE_MANIFEST,
                f"Draft claim {idx} cited '{source_id}', which is outside the session manifest.",
                failed_claims=[text],
            )

        start = item.get("start")
        end = item.get("end")
        quote = item.get("quote")

        if start is not None and end is not None:
            try:
                start_i = int(start)
                end_i = int(end)
                if start_i < 0 or end_i <= start_i:
                    return Answer.from_abstain(
                        AbstainReason.INVALID_SPAN,
                        f"Draft claim {idx} provided invalid span interval [{start_i}, {end_i}).",
                        failed_claims=[text],
                    )
                built_claims.append(
                    Claim.from_span(
                        text,
                        source_id=source_id,
                        start=start_i,
                        end=end_i,
                        quote=str(quote) if quote is not None else None,
                    )
                )
            except (TypeError, ValueError) as exc:
                return Answer.from_abstain(
                    AbstainReason.MALFORMED_OUTPUT,
                    f"Draft claim {idx} has malformed span coordinates: {exc}",
                    failed_claims=[text],
                )
        elif quote is not None and str(quote).strip():
            try:
                span = find_quote_span(
                    doc.text,
                    str(quote),
                    require_unique=bool(item.get("require_unique", False)),
                )
            except AmbiguousSpanError as exc:
                return Answer.from_abstain(
                    AbstainReason.INVALID_SPAN,
                    f"Draft claim {idx} quote is ambiguous in '{source_id}': {exc}",
                    failed_claims=[text],
                )
            if span is None:
                return Answer.from_abstain(
                    AbstainReason.INVALID_SPAN,
                    f"Draft claim {idx} quote was not found verbatim in '{source_id}'.",
                    failed_claims=[text],
                )
            built_claims.append(
                Claim.from_span(
                    text,
                    source_id=source_id,
                    start=span.start,
                    end=span.end,
                    quote=span.text,
                )
            )
        else:
            return Answer.from_abstain(
                AbstainReason.MALFORMED_OUTPUT,
                f"Draft claim {idx} must provide either (start, end) or a non-empty 'quote'.",
                failed_claims=[text],
            )

    return guard(Answer.from_claims(built_claims), manifest, verifier=verifier, policy=policy)
