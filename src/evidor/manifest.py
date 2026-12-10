"""In-session document manifest enforcing which sources may be cited."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Iterator, Mapping, Sequence
from fnmatch import fnmatch
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Document(BaseModel):
    """A single source document registered in a session Manifest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: str = Field(min_length=1)
    text: str
    sha256: str = ""
    path: str | None = None

    @model_validator(mode="after")
    def _populate_or_verify_digest(self) -> Document:
        if not self.source_id.strip():
            raise ValueError("Document source_id must not be blank.")
        computed = _sha256_text(self.text)
        if not self.sha256:
            object.__setattr__(self, "sha256", computed)
        elif self.sha256 != computed:
            msg = (
                f"SHA-256 mismatch for '{self.source_id}': "
                f"expected {self.sha256}, computed {computed}."
            )
            raise ValueError(msg)
        return self


class Manifest:
    """Immutable registry of documents allowed in the current answering session."""

    def __init__(self, documents: Iterable[Document]) -> None:
        by_id: dict[str, Document] = {}
        for doc in documents:
            if doc.source_id in by_id:
                msg = f"Duplicate source_id in manifest: '{doc.source_id}'."
                raise ValueError(msg)
            by_id[doc.source_id] = doc
        self._docs: dict[str, Document] = dict(sorted(by_id.items()))
        digest = hashlib.sha256()
        for source_id, doc in self._docs.items():
            digest.update(f"{source_id}:{doc.sha256}\n".encode())
        self._fingerprint = digest.hexdigest()

    @classmethod
    def from_texts(cls, texts: Mapping[str, str]) -> Manifest:
        """Build a Manifest from a {source_id: text} mapping."""
        return cls(Document(source_id=sid, text=txt) for sid, txt in texts.items())

    @classmethod
    def from_directory(
        cls,
        directory: str | Path,
        *,
        patterns: Sequence[str] = ("*.md", "*.txt", "*.rst"),
        recursive: bool = True,
    ) -> Manifest:
        """Load matching UTF-8 text files under directory into a session Manifest."""
        root = Path(directory).resolve(strict=True)
        if not root.is_dir():
            msg = f"Manifest path is not a directory: '{directory}'."
            raise ValueError(msg)

        candidates = sorted(root.rglob("*") if recursive else root.glob("*"))
        docs: list[Document] = []
        for path in candidates:
            if not path.is_file():
                continue
            resolved = path.resolve(strict=True)
            if not resolved.is_relative_to(root):
                msg = f"Refusing symlinked file outside manifest root: '{path}'."
                raise ValueError(msg)
            rel_posix = resolved.relative_to(root).as_posix()
            if not any(fnmatch(path.name, pat) or fnmatch(rel_posix, pat) for pat in patterns):
                continue
            docs.append(
                Document(
                    source_id=rel_posix,
                    text=resolved.read_text(encoding="utf-8"),
                    path=str(resolved),
                )
            )
        return cls(docs)

    @property
    def fingerprint(self) -> str:
        """Deterministic SHA-256 digest over all (source_id, sha256) pairs in session."""
        return self._fingerprint

    @property
    def source_ids(self) -> tuple[str, ...]:
        return tuple(self._docs.keys())

    @property
    def documents(self) -> tuple[Document, ...]:
        return tuple(self._docs.values())

    def get(self, source_id: str) -> Document | None:
        return self._docs.get(source_id)

    def require(self, source_id: str) -> Document:
        if source_id not in self._docs:
            msg = f"Source '{source_id}' is not registered in the session manifest."
            raise KeyError(msg)
        return self._docs[source_id]

    def verify_document_integrity(self, source_id: str, current_text: str) -> bool:
        """Return True iff source_id is in-session and matches its recorded SHA-256."""
        doc = self._docs.get(source_id)
        if doc is None:
            return False
        return doc.sha256 == _sha256_text(current_text)

    def __contains__(self, source_id: object) -> bool:
        return isinstance(source_id, str) and source_id in self._docs

    def __len__(self) -> int:
        return len(self._docs)

    def __iter__(self) -> Iterator[Document]:
        return iter(self._docs.values())
