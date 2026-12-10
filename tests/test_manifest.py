"""Unit tests for session Manifest binding, SHA-256 integrity, and directory loading."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from evidor import Document, Manifest


def test_manifest_deterministic_fingerprint_and_duplicate_rejection() -> None:
    m1 = Manifest.from_texts({"b.md": "Beta", "a.md": "Alpha"})
    m2 = Manifest.from_texts({"a.md": "Alpha", "b.md": "Beta"})
    assert m1.source_ids == ("a.md", "b.md")
    assert m1.fingerprint == m2.fingerprint

    with pytest.raises(ValueError, match="Duplicate source_id"):
        Manifest([Document(source_id="a.md", text="One"), Document(source_id="a.md", text="Two")])


def test_document_digest_verification_detects_tampering() -> None:
    doc = Document(source_id="sla.md", text="99.95% uptime")
    manifest = Manifest([doc])
    assert manifest.verify_document_integrity("sla.md", "99.95% uptime")
    assert not manifest.verify_document_integrity("sla.md", "99.99% uptime")
    assert not manifest.verify_document_integrity("missing.md", "99.95% uptime")

    with pytest.raises(ValidationError, match="SHA-256 mismatch"):
        Document(source_id="sla.md", text="tampered", sha256=doc.sha256)


def test_manifest_from_directory_refuses_symlink_outside_root(tmp_path: Path) -> None:
    outside = tmp_path / "secret.md"
    outside.write_text("Top secret outside session.", encoding="utf-8")

    session_dir = tmp_path / "session_docs"
    session_dir.mkdir()
    (session_dir / "allowed.md").write_text("Allowed session fact.", encoding="utf-8")
    (session_dir / "escape.md").symlink_to(outside)

    with pytest.raises(ValueError, match="outside manifest root"):
        Manifest.from_directory(session_dir)
