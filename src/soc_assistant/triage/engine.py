"""Triage Engine: konteks -> prompt -> Ollama -> hasil tervalidasi."""

from __future__ import annotations

from typing import Any, Optional

from soc_assistant.config import settings
from soc_assistant.llm.ollama_client import OllamaClient
from soc_assistant.triage.prompt import load_system_prompt, render_user_prompt

_POSITIVE_FP_SEVERITIES = {"info", "low"}


def is_inconsistent(
    verdict: Optional[str], attack_category: Optional[str], severity: Optional[str]
) -> bool:
    """Aturan LLM_SPEC bagian 3: false_positive wajib benign + info/low."""
    if verdict != "false_positive":
        return False
    return attack_category != "benign" or severity not in _POSITIVE_FP_SEVERITIES


class TriageEngine:
    """Bangun prompt dari TriageContext dan panggil Ollama."""

    def __init__(
        self,
        ollama_client: Optional[OllamaClient] = None,
        system_prompt: Optional[str] = None,
        output_language: Optional[str] = None,
        prompt_version: Optional[str] = None,
    ) -> None:
        self.ollama_client = ollama_client or OllamaClient()
        self.prompt_version = prompt_version or settings.PROMPT_VERSION
        self.output_language = output_language or settings.OUTPUT_LANGUAGE
        self.system_prompt = system_prompt or load_system_prompt(
            self.prompt_version, self.output_language
        )

    def render_user_prompt(self, context: dict[str, Any]) -> str:
        return render_user_prompt(context, version=self.prompt_version)

    def execute(
        self, context: dict[str, Any], *, model: Optional[str] = None
    ) -> dict[str, Any]:
        """Triase satu konteks dan kembalikan hasil + metadata."""
        user_prompt = self.render_user_prompt(context)
        result = self.ollama_client.triage(
            self.system_prompt, user_prompt, model=model
        )
        result["inconsistent"] = int(
            is_inconsistent(
                result.get("verdict"),
                result.get("attack_category"),
                result.get("severity"),
            )
        )
        result["prompt_version"] = self.prompt_version
        result["output_language"] = self.output_language
        return result
