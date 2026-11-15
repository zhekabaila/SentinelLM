"""Antarmuka dan helper bersama untuk klien LLM.

Dua implementasi tersedia:

- :class:`soc_assistant.llm.ollama_client.OllamaClient` — model lokal.
- :class:`soc_assistant.llm.openai_compat_client.OpenAICompatClient` — API
  OpenAI-compatible (mis. ai.databyte.co.id).

Keduanya memakai kontrak :class:`LLMClient` sehingga ``TriageEngine`` tidak
perlu tahu provider mana yang aktif.
"""

from __future__ import annotations

import json
from typing import Any, Optional, Protocol, runtime_checkable

from pydantic import ValidationError

from soc_assistant.triage.schema import TriageOutput

CORRECTION_MESSAGE = (
    "Keluaran sebelumnya tidak valid. Balas hanya JSON sesuai skema."
)


@runtime_checkable
class LLMClient(Protocol):
    """Kontrak minimal klien LLM yang dipakai ``TriageEngine``."""

    provider: str
    model: str

    def triage(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        model: Optional[str] = None,
    ) -> dict[str, Any]: ...

    def check_health(self) -> dict[str, Any]: ...


class BaseLLMClient:
    """Helper parsing/validasi yang dipakai kedua implementasi."""

    provider = "base"

    @staticmethod
    def parse_content(content: str) -> Optional[TriageOutput]:
        """Parse konten JSON menjadi ``TriageOutput`` atau ``None``.

        Toleran terhadap pembungkus markdown ```json ... ``` yang kadang
        ditambahkan model.
        """
        if not content:
            return None
        text = content.strip()
        if text.startswith("```"):
            text = text.strip("`").strip()
            if text.lower().startswith("json"):
                text = text[4:]
            text = text.strip()
        try:
            parsed = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            return None
        if not isinstance(parsed, dict):
            return None
        try:
            return TriageOutput.model_validate(parsed)
        except ValidationError:
            return None

    @staticmethod
    def _result_dict(parsed: TriageOutput) -> dict[str, Any]:
        return {
            "verdict": parsed.verdict,
            "severity": parsed.severity,
            "attack_category": parsed.attack_category,
            "confidence": parsed.confidence,
            "summary": parsed.summary,
            "reasoning": parsed.reasoning,
            "indicators": list(parsed.indicators),
            "recommended_actions": list(parsed.recommended_actions),
            "valid_json": 1,
            "inconsistent": 0,
        }

    @staticmethod
    def _empty_result() -> dict[str, Any]:
        return {
            "verdict": None,
            "severity": None,
            "attack_category": None,
            "confidence": None,
            "summary": None,
            "reasoning": None,
            "indicators": None,
            "recommended_actions": None,
            "valid_json": 0,
            "inconsistent": 0,
        }
