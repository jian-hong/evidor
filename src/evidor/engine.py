"""Offline extractive answering engine with IDF-weighted evidence selection."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from evidor.manifest import Manifest
from evidor.models import AbstainReason, Answer, Claim
from evidor.spans import TextSpan, iter_sentence_spans
from evidor.verifier import (
    Verifier,
    extract_anchors,
    extract_content_stems,
    guard,
    stem_token,
)

_QUESTION_STOPWORDS = frozenset(
    {
        "what",
        "which",
        "who",
        "whom",
        "whose",
        "where",
        "when",
        "why",
        "how",
        "much",
        "many",
        "does",
        "do",
        "did",
        "can",
        "could",
        "should",
        "shall",
        "may",
        "might",
        "must",
        "tell",
        "explain",
        "describe",
        "list",
        "give",
        "provide",
        "show",
        "please",
        "about",
        "whether",
    }
)

_SURFACE_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9'-]*")


def _extract_named_entities(question: str) -> list[tuple[str, str]]:
    """Return (surface_word, stem) for acronyms, mixed-case, or non-initial proper nouns."""
    entities: list[tuple[str, str]] = []
    tokens = list(_SURFACE_TOKEN_RE.finditer(question))
    for idx, match in enumerate(tokens):
        raw = match.group(0).strip("'-")
        if raw.endswith("'s") or raw.endswith("s'"):
            raw = raw[:-2]
        cleaned = raw.replace("'", "")
        if len(cleaned) < 2:
            continue
        is_acronym = cleaned.isupper() and cleaned.isalpha() and len(cleaned) >= 2
        has_internal_upper = any(ch.isupper() for ch in cleaned[1:]) and any(
            ch.islower() for ch in cleaned
        )
        is_non_initial_proper = idx > 0 and cleaned[0].isupper() and cleaned[1:].islower()
        if is_acronym or has_internal_upper or is_non_initial_proper:
            low = cleaned.lower()
            if low in _QUESTION_STOPWORDS:
                continue
            entities.append((raw, stem_token(low)))
    return entities


@dataclass(frozen=True)
class _IndexedSpan:
    source_id: str
    span: TextSpan
    stems: frozenset[str]
    anchors: frozenset[str]


class ExtractiveEngine:
    """Deterministic offline responder that extracts cited spans or abstains."""

    def __init__(
        self,
        *,
        max_claims: int = 3,
        min_question_recall: float = 0.45,
        min_single_span_recall: float = 0.25,
        min_marginal_gain: float = 0.12,
        verifier: Verifier | None = None,
    ) -> None:
        if max_claims < 1:
            raise ValueError("max_claims must be >= 1.")
        if not 0.0 < min_question_recall <= 1.0:
            raise ValueError("min_question_recall must be in (0.0, 1.0].")
        self.max_claims = max_claims
        self.min_question_recall = min_question_recall
        self.min_single_span_recall = min_single_span_recall
        self.min_marginal_gain = min_marginal_gain
        self.verifier = verifier or Verifier()

    def answer(self, question: str, manifest: Manifest) -> Answer:
        """Answer question strictly from spans in manifest, or abstain."""
        if len(manifest) == 0:
            return Answer.from_abstain(
                AbstainReason.NO_EVIDENCE,
                "Session manifest contains no documents.",
            )

        q_stems = extract_content_stems(question, extra_stopwords=_QUESTION_STOPWORDS)
        q_anchors = extract_anchors(question)
        if not q_stems and not q_anchors:
            return Answer.from_abstain(
                AbstainReason.NO_EVIDENCE,
                "Question contains no searchable content terms.",
            )

        indexed: list[_IndexedSpan] = []
        df: dict[str, int] = {}
        all_manifest_stems: set[str] = set()
        all_manifest_anchors: set[str] = set()

        for doc in manifest:
            all_manifest_stems |= extract_content_stems(doc.text)
            all_manifest_anchors |= extract_anchors(doc.text)
            for span in iter_sentence_spans(doc.text):
                stems = frozenset(extract_content_stems(span.text))
                anchors = frozenset(extract_anchors(span.text))
                if not stems and not anchors:
                    continue
                indexed.append(
                    _IndexedSpan(
                        source_id=doc.source_id,
                        span=span,
                        stems=stems,
                        anchors=anchors,
                    )
                )
                for stem in stems:
                    df[stem] = df.get(stem, 0) + 1

        if not indexed:
            return Answer.from_abstain(
                AbstainReason.NO_EVIDENCE,
                "Manifest documents contain no extractable text spans.",
            )

        missing_entities = [
            surface
            for surface, stem in _extract_named_entities(question)
            if stem not in all_manifest_stems
        ]
        missing_q_anchors = sorted(q_anchors - all_manifest_anchors)
        unseen_specifics = list(dict.fromkeys([*missing_entities, *missing_q_anchors]))
        if unseen_specifics:
            return Answer.from_abstain(
                AbstainReason.NO_EVIDENCE,
                (
                    f"Question references entity or value absent from session manifest: "
                    f"{', '.join(unseen_specifics)}."
                ),
            )

        num_spans = len(indexed)
        q_weights: dict[str, float] = {
            stem: math.log((num_spans + 1) / (df.get(stem, 0) + 1)) + 0.5 for stem in q_stems
        }
        anchor_weight = math.log(num_spans + 1) + 1.0
        for anchor in q_anchors:
            q_weights[f"#{anchor}"] = anchor_weight

        total_q_weight = sum(q_weights.values())

        def _features(entry: _IndexedSpan) -> set[str]:
            feats = set(entry.stems & q_stems)
            for anchor in entry.anchors & q_anchors:
                feats.add(f"#{anchor}")
            return feats

        selected: list[_IndexedSpan] = []
        covered_feats: set[str] = set()
        remaining = list(indexed)

        for step in range(self.max_claims):
            best_entry: _IndexedSpan | None = None
            best_score = (0.0, 0.0, 0)

            for entry in remaining:
                feats = _features(entry)
                if not feats:
                    continue
                full_gain = sum(q_weights[f] for f in feats) / total_q_weight
                if step == 0 and full_gain < self.min_single_span_recall:
                    continue
                marginal_feats = feats - covered_feats
                marginal_gain = sum(q_weights[f] for f in marginal_feats) / total_q_weight
                score_key = (marginal_gain, full_gain, len(feats))
                if score_key > best_score:
                    best_score = score_key
                    best_entry = entry

            if best_entry is None:
                break
            marginal_gain = best_score[0]
            if step > 0 and marginal_gain < self.min_marginal_gain:
                break

            selected.append(best_entry)
            covered_feats |= _features(best_entry)
            remaining.remove(best_entry)

            if sum(q_weights[f] for f in covered_feats) / total_q_weight >= 0.999:
                break

        union_recall = sum(q_weights[f] for f in covered_feats) / total_q_weight
        if not selected or union_recall < self.min_question_recall:
            missing_terms = sorted(f.lstrip("#") for f in (set(q_weights.keys()) - covered_feats))
            missing_preview = ", ".join(missing_terms[:5])
            return Answer.from_abstain(
                AbstainReason.NO_EVIDENCE,
                (
                    f"Insufficient supporting evidence in manifest "
                    f"(coverage {union_recall:.2f} < {self.min_question_recall:.2f}; "
                    f"unmatched terms: {missing_preview})."
                ),
            )

        claims = [
            Claim.from_span(
                entry.span.text,
                source_id=entry.source_id,
                start=entry.span.start,
                end=entry.span.end,
                quote=entry.span.text,
            )
            for entry in selected
        ]
        return guard(Answer.from_claims(claims), manifest, verifier=self.verifier)
