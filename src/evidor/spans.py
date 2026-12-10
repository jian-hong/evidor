"""Character-span extraction, quote location, and sentence segmentation utilities."""

from __future__ import annotations

import re
from typing import NamedTuple


class AmbiguousSpanError(ValueError):
    """Raised when a quote matches multiple distinct spans and uniqueness is required."""


class TextSpan(NamedTuple):
    """Exact half-open character slice [start, end) into a source string."""

    start: int
    end: int
    text: str


_HEADING_OR_BULLET_PREFIX = re.compile(r"^(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+)")
_ABBREVIATIONS = frozenset(
    {
        "mr",
        "mrs",
        "ms",
        "dr",
        "prof",
        "sr",
        "jr",
        "inc",
        "ltd",
        "corp",
        "co",
        "vs",
        "etc",
        "e.g",
        "i.e",
    }
)


def validate_span_bounds(doc_text: str, start: int, end: int) -> bool:
    """Return True iff [start, end) is a valid non-empty slice of doc_text."""
    return 0 <= start < end <= len(doc_text)


def extract_span(doc_text: str, start: int, end: int) -> str:
    """Return doc_text[start:end], raising ValueError if out of bounds."""
    if not validate_span_bounds(doc_text, start, end):
        msg = f"Invalid span [{start}, {end}) for document of length {len(doc_text)}."
        raise ValueError(msg)
    return doc_text[start:end]


def find_all_quote_spans(
    doc_text: str,
    quote: str,
    *,
    allow_whitespace_norm: bool = True,
) -> list[TextSpan]:
    """Find all non-overlapping occurrences of quote in doc_text with exact char offsets."""
    cleaned = quote.strip()
    if not cleaned:
        return []

    exact_matches: list[TextSpan] = []
    pos = 0
    while True:
        idx = doc_text.find(quote, pos)
        if idx == -1:
            break
        end = idx + len(quote)
        exact_matches.append(TextSpan(start=idx, end=end, text=doc_text[idx:end]))
        pos = end
    if exact_matches:
        return exact_matches

    if quote != cleaned:
        pos = 0
        while True:
            idx = doc_text.find(cleaned, pos)
            if idx == -1:
                break
            end = idx + len(cleaned)
            exact_matches.append(TextSpan(start=idx, end=end, text=doc_text[idx:end]))
            pos = end
        if exact_matches:
            return exact_matches

    if not allow_whitespace_norm:
        return []

    parts = [re.escape(part) for part in cleaned.split()]
    pattern = re.compile(r"\s+".join(parts))
    return [
        TextSpan(start=m.start(), end=m.end(), text=doc_text[m.start() : m.end()])
        for m in pattern.finditer(doc_text)
    ]


def find_quote_span(
    doc_text: str,
    quote: str,
    *,
    allow_whitespace_norm: bool = True,
    near_offset: int | None = None,
    require_unique: bool = False,
) -> TextSpan | None:
    """Locate a quote inside doc_text and return its exact character span."""
    matches = find_all_quote_spans(
        doc_text,
        quote,
        allow_whitespace_norm=allow_whitespace_norm,
    )
    if not matches:
        return None
    if len(matches) > 1 and require_unique:
        msg = f"Quote matched {len(matches)} spans in document; provide explicit offsets."
        raise AmbiguousSpanError(msg)
    if near_offset is not None and len(matches) > 1:
        return min(matches, key=lambda span: abs(span.start - near_offset))
    return matches[0]


def _trim_span(
    doc_text: str, start: int, end: int, *, strip_prefix: bool = False
) -> TextSpan | None:
    while start < end and doc_text[start].isspace():
        start += 1
    while end > start and doc_text[end - 1].isspace():
        end -= 1
    if start >= end:
        return None
    if strip_prefix:
        prefix_match = _HEADING_OR_BULLET_PREFIX.match(doc_text[start:end])
        if prefix_match:
            start += prefix_match.end()
            while start < end and doc_text[start].isspace():
                start += 1
    if start >= end:
        return None
    return TextSpan(start=start, end=end, text=doc_text[start:end])


def _is_sentence_boundary(line: str, idx: int) -> bool:
    """Return True if line[idx] ends a sentence inside a single line."""
    ch = line[idx]
    if ch not in ".?!":
        return False
    if idx + 1 >= len(line):
        return True
    nxt = line[idx + 1]
    if not nxt.isspace():
        return False
    if ch == ".":
        # Avoid splitting on abbreviations ("Inc.", "Dr.") or single-letter initials.
        word_start = idx - 1
        while word_start >= 0 and (line[word_start].isalpha() or line[word_start] == "."):
            word_start -= 1
        prev_token = line[word_start + 1 : idx].lower().strip(".")
        if prev_token in _ABBREVIATIONS or (len(prev_token) == 1 and prev_token.isalpha()):
            return False
    # Next non-space character should look like the start of a new sentence.
    lookahead = idx + 1
    while lookahead < len(line) and line[lookahead].isspace():
        lookahead += 1
    if lookahead >= len(line):
        return True
    return line[lookahead].isupper() or line[lookahead].isdigit() or line[lookahead] in "\"'(["


def iter_sentence_spans(doc_text: str, *, include_headings: bool = False) -> list[TextSpan]:
    """Split Markdown or plain text into sentence/bullet spans with exact char offsets."""
    spans: list[TextSpan] = []
    offset = 0
    for raw_line in doc_text.splitlines(keepends=True):
        line_start = offset
        line_end = offset + len(raw_line)
        offset = line_end

        stripped_left = raw_line.lstrip()
        if not stripped_left:
            continue
        if stripped_left.startswith("#") and not include_headings:
            continue
        if stripped_left.startswith("```") or stripped_left.startswith("---"):
            continue

        trimmed_line = _trim_span(doc_text, line_start, line_end, strip_prefix=True)
        if trimmed_line is None:
            continue

        rel_text = trimmed_line.text
        seg_start = 0
        for idx in range(len(rel_text)):
            if _is_sentence_boundary(rel_text, idx):
                cand = _trim_span(
                    doc_text,
                    trimmed_line.start + seg_start,
                    trimmed_line.start + idx + 1,
                    strip_prefix=False,
                )
                if cand is not None:
                    spans.append(cand)
                seg_start = idx + 1

        if seg_start < len(rel_text):
            tail = _trim_span(
                doc_text,
                trimmed_line.start + seg_start,
                trimmed_line.end,
                strip_prefix=False,
            )
            if tail is not None:
                spans.append(tail)

    return spans
