"""Compliance-oriented audit bundle export for grounded answers."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from evidor.manifest import Manifest
from evidor.models import Answer, VerificationReport

AUDIT_SCHEMA_VERSION = "evidor.audit.v1"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_audit_bundle(
    *,
    question: str,
    manifest: Manifest,
    answer: Answer,
    report: VerificationReport,
    engine: str = "evidor",
    policy: str | None = None,
    include_bundle_hash: bool = False,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build a versioned audit JSON object suitable for compliance demos."""
    documents = [
        {
            "source_id": doc.source_id,
            "sha256": doc.sha256,
            "byte_length": len(doc.text.encode("utf-8")),
            "path": doc.path,
        }
        for doc in manifest.documents
    ]
    payload: dict[str, Any] = {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "generated_at": generated_at or datetime.now(tz=UTC).isoformat(),
        "engine": engine,
        "policy": policy,
        "question": question,
        "manifest_fingerprint": manifest.fingerprint,
        "documents": documents,
        "answer": answer.model_dump(mode="json"),
        "verification": report.model_dump(mode="json"),
    }
    if include_bundle_hash:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        payload["bundle_sha256"] = _sha256_bytes(canonical)
    return payload


def export_audit_json(
    *,
    question: str,
    manifest: Manifest,
    answer: Answer,
    report: VerificationReport,
    engine: str = "evidor",
    policy: str | None = None,
    indent: int = 2,
    generated_at: str | None = None,
) -> str:
    """Serialize an audit bundle to a stable JSON string."""
    bundle = build_audit_bundle(
        question=question,
        manifest=manifest,
        answer=answer,
        report=report,
        engine=engine,
        policy=policy,
        include_bundle_hash=True,
        generated_at=generated_at,
    )
    return json.dumps(bundle, indent=indent, sort_keys=True)
