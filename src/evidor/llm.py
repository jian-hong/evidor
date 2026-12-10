"""Optional LLM-backed responder constrained by manifest and span verification."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Protocol

from evidor.manifest import Manifest
from evidor.models import AbstainReason, Answer
from evidor.verifier import Verifier, guard_draft

_SYSTEM_PROMPT = """You are an evidence-bound answering engine.
Use ONLY the provided session documents. Never guess, extrapolate, or cite outside sources.
Respond strictly with a single JSON object matching ONE of these two shapes:

1) Grounded answer (every claim quotes an exact verbatim substring from one source_id):
{
  "claims": [
    {
      "text": "<concise factual claim>",
      "source_id": "<exact source_id>",
      "quote": "<exact verbatim substring>"
    }
  ],
  "abstain": null
}

2) Abstain (when the documents do not directly support a complete answer):
{
  "claims": [],
  "abstain": {"reason": "no_evidence", "detail": "<why the documents cannot answer>"}
}
"""


class LLMClient(Protocol):
    """Minimal protocol for plugging any LLM client into LLMEngine."""

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        """Return raw model completion text."""


class OpenAICompatibleClient:
    """Zero-dependency OpenAI-compatible chat completions client over stdlib HTTP."""

    def __init__(
        self,
        *,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        resolved_key = (
            api_key or os.environ.get("EVIDOR_API_KEY") or os.environ.get("OPENAI_API_KEY")
        )
        if not resolved_key:
            raise ValueError(
                "Missing API key for LLM mode. Set EVIDOR_API_KEY or OPENAI_API_KEY, "
                "or omit --llm-model to use offline extractive mode."
            )
        self.model = model
        self._api_key = resolved_key
        self.base_url = (
            base_url or os.environ.get("EVIDOR_BASE_URL") or "https://api.openai.com/v1"
        ).rstrip("/")
        self.timeout_seconds = timeout_seconds

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        payload = json.dumps(
            {
                "model": self.model,
                "temperature": 0.0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            msg = f"LLM HTTP request failed: {exc}"
            raise RuntimeError(msg) from exc

        try:
            return str(body["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            msg = "Unexpected response payload from OpenAI-compatible endpoint."
            raise RuntimeError(msg) from exc


def _strip_code_fence(raw: str) -> str:
    stripped = raw.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 2 and lines[-1].strip() == "```":
            return "\n".join(lines[1:-1]).strip()
    return stripped


class LLMEngine:
    """LLM-assisted generator whose draft claims are strictly gated by Verifier."""

    def __init__(
        self,
        client: LLMClient,
        *,
        verifier: Verifier | None = None,
    ) -> None:
        self.client = client
        self.verifier = verifier or Verifier()

    @staticmethod
    def build_user_prompt(question: str, manifest: Manifest) -> str:
        blocks = [f"=== SOURCE: {doc.source_id} ===\n{doc.text}" for doc in manifest]
        joined_docs = "\n\n".join(blocks)
        return f"Session Documents:\n{joined_docs}\n\nQuestion: {question}"

    def answer(self, question: str, manifest: Manifest) -> Answer:
        if len(manifest) == 0:
            return Answer.from_abstain(
                AbstainReason.NO_EVIDENCE,
                "Session manifest contains no documents.",
            )

        raw = self.client.complete(_SYSTEM_PROMPT, self.build_user_prompt(question, manifest))
        cleaned = _strip_code_fence(raw)
        try:
            parsed: dict[str, Any] = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            return Answer.from_abstain(
                AbstainReason.MALFORMED_OUTPUT,
                f"LLM returned invalid JSON: {exc.msg}.",
            )

        if not isinstance(parsed, dict):
            return Answer.from_abstain(
                AbstainReason.MALFORMED_OUTPUT,
                "LLM JSON root must be an object.",
            )

        abstain_obj = parsed.get("abstain")
        claims_obj = parsed.get("claims")
        if abstain_obj is not None and not claims_obj:
            if isinstance(abstain_obj, dict):
                detail = str(
                    abstain_obj.get("detail") or "Model abstained due to lack of evidence."
                )
                raw_reason = str(abstain_obj.get("reason") or AbstainReason.NO_EVIDENCE.value)
                try:
                    reason = AbstainReason(raw_reason)
                except ValueError:
                    reason = AbstainReason.NO_EVIDENCE
                return Answer.from_abstain(reason, detail)
            return Answer.from_abstain(
                AbstainReason.NO_EVIDENCE,
                str(abstain_obj),
            )

        if not isinstance(claims_obj, list):
            return Answer.from_abstain(
                AbstainReason.MALFORMED_OUTPUT,
                "LLM JSON must include a 'claims' list or an 'abstain' object.",
            )

        if not all(isinstance(item, dict) for item in claims_obj):
            return Answer.from_abstain(
                AbstainReason.MALFORMED_OUTPUT,
                "Every item in 'claims' must be an object.",
            )

        return guard_draft(claims_obj, manifest, verifier=self.verifier)
