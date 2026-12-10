"""Offline tests for optional LLM engine and OpenAI-compatible client errors."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evidor import LLMEngine, Manifest
from evidor.llm import OpenAICompatibleClient

REPO_DOCS = Path(__file__).resolve().parent.parent / "docs"


class _StubLLM:
    def __init__(self, text: str) -> None:
        self._text = text

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        return self._text


def test_openai_compatible_client_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EVIDOR_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="Missing API key"):
        OpenAICompatibleClient(model="test-model")


def test_llm_engine_abstain_json_passthrough() -> None:
    manifest = Manifest.from_directory(REPO_DOCS)
    payload = json.dumps(
        {
            "claims": [],
            "abstain": {"reason": "no_evidence", "detail": "Documents silent."},
        }
    )
    ans = LLMEngine(_StubLLM(payload)).answer("Any question?", manifest)
    assert ans.is_abstained
    assert ans.abstain is not None
    assert ans.abstain.reason.value == "no_evidence"
