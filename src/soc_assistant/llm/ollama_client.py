"""Klien Ollama lokal (``POST /api/chat``) dengan retry dan validasi."""

from __future__ import annotations

import json
import time
from typing import Any, Optional

import httpx

from soc_assistant.config import settings
from soc_assistant.llm.base import CORRECTION_MESSAGE, BaseLLMClient
from soc_assistant.triage.schema import TriageOutput

__all__ = ["CORRECTION_MESSAGE", "OllamaClient"]


class OllamaClient(BaseLLMClient):
    """Klien ``POST /api/chat`` Ollama."""

    provider = "ollama"

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
        temperature: Optional[float] = None,
        seed: Optional[int] = None,
        num_ctx: Optional[int] = None,
        num_predict: Optional[int] = None,
    ) -> None:
        self.base_url = (base_url or settings.OLLAMA_URL).rstrip("/")
        self.model = model or settings.OLLAMA_MODEL
        self.timeout = int(timeout or settings.OLLAMA_TIMEOUT_SECONDS)
        self.temperature = (
            settings.LLM_TEMPERATURE if temperature is None else temperature
        )
        self.seed = settings.LLM_SEED if seed is None else seed
        self.num_ctx = settings.LLM_NUM_CTX if num_ctx is None else num_ctx
        self.num_predict = (
            settings.LLM_NUM_PREDICT if num_predict is None else num_predict
        )

    # ------------------------------------------------------------------
    def _build_payload(
        self, messages: list[dict[str, str]], *, model: Optional[str] = None
    ) -> dict[str, Any]:
        return {
            "model": model or self.model,
            "messages": messages,
            "format": TriageOutput.model_json_schema(),
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "seed": self.seed,
                "num_ctx": self.num_ctx,
                "num_predict": self.num_predict,
            },
        }

    @staticmethod
    def _extract_content(data: Any) -> str:
        if not isinstance(data, dict):
            return str(data) if data is not None else ""
        message = data.get("message")
        if isinstance(message, dict):
            content = message.get("content", "")
        elif message is not None:
            content = str(message)
        else:
            content = data.get("response", "")
        if isinstance(content, (dict, list)):
            return json.dumps(content, ensure_ascii=False)
        return "" if content is None else str(content)

    # ------------------------------------------------------------------
    def triage(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        model: Optional[str] = None,
    ) -> dict[str, Any]:
        """Jalankan triase dengan maksimal 3 percobaan (1 + 2 retry)."""
        started = time.time() * 1000
        base_messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        messages = list(base_messages)
        last_raw = ""
        last_content = ""
        attempts = 0

        for attempt in range(3):
            attempts = attempt + 1
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    response = client.post(
                        f"{self.base_url}/api/chat",
                        json=self._build_payload(messages, model=model),
                    )
                if response.status_code != 200:
                    last_raw = response.text
                    last_content = ""
                else:
                    data = response.json()
                    last_content = self._extract_content(data)
                    last_raw = last_content or response.text
                    parsed = self.parse_content(last_content)
                    if parsed is not None:
                        result = self._result_dict(parsed)
                        result.update(
                            {
                                "attempts": attempts,
                                "latency_ms": int(time.time() * 1000 - started),
                                "raw_response": last_raw,
                            }
                        )
                        return result
            except httpx.TimeoutException:
                last_raw = "Timeout reaching Ollama"
                last_content = ""
            except Exception as exc:  # jaringan, JSON rusak, dll.
                last_raw = str(exc)
                last_content = ""

            if attempt < 2:
                messages = list(base_messages)
                if last_content:
                    messages.append({"role": "assistant", "content": last_content})
                messages.append({"role": "user", "content": CORRECTION_MESSAGE})

        result = self._empty_result()
        result.update(
            {
                "attempts": attempts,
                "latency_ms": int(time.time() * 1000 - started),
                "raw_response": last_raw,
            }
        )
        return result

    def check_health(self) -> dict[str, Any]:
        """Cek ketersediaan Ollama dan model."""
        try:
            with httpx.Client(timeout=3) as client:
                response = client.get(f"{self.base_url}/api/tags")
            if response.status_code != 200:
                return {
                    "ok": False,
                    "provider": self.provider,
                    "error": f"HTTP {response.status_code}",
                }
            names = {
                item.get("name")
                for item in (response.json().get("models") or [])
                if isinstance(item, dict)
            }
            return {
                "ok": True,
                "provider": self.provider,
                "model_available": self.model in names,
                "models": sorted(name for name in names if name),
            }
        except Exception as exc:
            return {"ok": False, "provider": self.provider, "error": str(exc)}
