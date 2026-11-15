"""Klien API LLM OpenAI-compatible (mis. ai.databyte.co.id).

Request: ``POST {base_url}/chat/completions`` dengan header
``Authorization: Bearer <LLM_API_KEY>``. API key hanya dibaca dari ``.env``
dan tidak pernah ditulis ke database, log, atau respons mentah.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Optional

import httpx

from soc_assistant.config import settings
from soc_assistant.llm.base import CORRECTION_MESSAGE, BaseLLMClient
from soc_assistant.triage.schema import TriageOutput

logger = logging.getLogger(__name__)

# Status yang menandakan ``response_format`` tidak didukung provider.
_RESPONSE_FORMAT_REJECTED = {400, 404, 422, 501}

# Batas maksimum jeda backoff (detik) agar evaluasi tidak menggantung.
MAX_BACKOFF_SECONDS = 30.0

# Batas atas output token saat retry karena respons terpotong (finish_reason=length).
MAX_OUTPUT_TOKENS = 4096

__all__ = ["OpenAICompatClient"]


class OpenAICompatClient(BaseLLMClient):
    """Klien ``POST /chat/completions`` untuk provider OpenAI-compatible."""

    provider = "openai_compat"

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        retry_backoff: float = 1.0,
    ) -> None:
        self.base_url = (base_url or settings.LLM_BASE_URL).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.LLM_API_KEY
        self.model = model or settings.LLM_MODEL
        self.timeout = int(timeout or settings.LLM_TIMEOUT_SECONDS)
        self.temperature = (
            settings.LLM_TEMPERATURE if temperature is None else temperature
        )
        self.max_tokens = (
            settings.LLM_NUM_PREDICT if max_tokens is None else max_tokens
        )
        self.retry_backoff = max(0.0, float(retry_backoff))

    # ------------------------------------------------------------------
    @property
    def _endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _build_payload(
        self,
        messages: list[dict[str, str]],
        *,
        model: Optional[str] = None,
        json_mode: bool = True,
        max_tokens: Optional[int] = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model or self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
            "stream": False,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        return payload

    @staticmethod
    def _with_schema(system_prompt: str) -> str:
        """Sertakan skema JSON eksplisit di system prompt."""
        if "TriageOutput" in system_prompt:
            return system_prompt
        schema = json.dumps(
            TriageOutput.model_json_schema(), ensure_ascii=False, indent=2
        )
        return (
            f"{system_prompt}\n\n"
            "SKEMA JSON KELUARAN (wajib, tanpa field tambahan):\n"
            f"{schema}"
        )

    @staticmethod
    def _extract_content(data: Any) -> str:
        """Ambil teks dari ``choices[0].message.content`` (atau varian lain)."""
        if not isinstance(data, dict):
            return str(data) if data is not None else ""
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            return ""
        choice = choices[0]
        if not isinstance(choice, dict):
            return str(choice) if choice is not None else ""
        message = choice.get("message")
        content: Any = None
        refusal: Any = None
        if isinstance(message, dict):
            content = message.get("content")
            refusal = message.get("refusal")
        if not content and refusal:
            # Model menolak permintaan. Simpan alasannya sebagai respons mentah
            # agar dapat diaudit; hasilnya tetap dihitung tidak valid.
            content = f"[refusal] {refusal}"
        if content is None and message is not None:
            content = message.get("reasoning_content")
        if content is None:
            content = choice.get("text", "")
        if isinstance(content, list):
            # Beberapa provider mengembalikan list part: [{"type": "text", ...}]
            parts = [
                str(part.get("text", ""))
                for part in content
                if isinstance(part, dict)
            ]
            content = "".join(parts)
        if isinstance(content, (dict, list)):
            return json.dumps(content, ensure_ascii=False)
        return "" if content is None else str(content)

    def _retry_delay(self, attempt: int, response: Any) -> float:
        """Hitung jeda backoff; hormati header ``Retry-After`` bila ada."""
        delay = self.retry_backoff * (2 ** attempt)
        try:
            header = response.headers.get("Retry-After")
            if header is not None:
                delay = float(header)
        except (AttributeError, TypeError, ValueError):
            pass
        return min(max(delay, 0.0), MAX_BACKOFF_SECONDS)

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
            {"role": "system", "content": self._with_schema(system_prompt)},
            {"role": "user", "content": user_prompt},
        ]
        messages = list(base_messages)
        last_raw = ""
        last_content = ""
        attempts = 0
        json_mode = True
        max_tokens = self.max_tokens

        if not self.api_key:
            result = self._empty_result()
            result.update(
                {
                    "attempts": 0,
                    "latency_ms": 0,
                    "raw_response": (
                        "LLM_API_KEY belum diset. Isi kunci API provider di .env."
                    ),
                }
            )
            return result

        for attempt in range(3):
            attempts = attempt + 1
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    response = client.post(
                        self._endpoint,
                        json=self._build_payload(
                            messages,
                            model=model,
                            json_mode=json_mode,
                            max_tokens=max_tokens,
                        ),
                        headers=self._headers(),
                    )
            except httpx.TimeoutException:
                last_raw = "Timeout reaching OpenAI-compatible provider"
                last_content = ""
                if attempt < 2:
                    time.sleep(self.retry_backoff * (2 ** attempt))
                continue
            except Exception as exc:  # jaringan, JSON rusak, dll.
                last_raw = str(exc)
                last_content = ""
                if attempt < 2:
                    time.sleep(self.retry_backoff * (2 ** attempt))
                continue

            status = getattr(response, "status_code", 0)

            if status in (401, 403):
                # Kunci tidak valid/kedaluwarsa: retry tidak akan membantu.
                last_raw = f"HTTP {status}: {response.text}"
                last_content = ""
                logger.warning(
                    "Autentikasi provider %s gagal (HTTP %s); periksa LLM_API_KEY",
                    self.base_url,
                    status,
                )
                break

            if status == 429:
                delay = self._retry_delay(attempt, response)
                logger.warning(
                    "Rate limit 429 dari provider %s (model=%s); retry dalam %.1fs",
                    self.base_url,
                    model or self.model,
                    delay,
                )
                last_raw = response.text
                last_content = ""
                if attempt < 2:
                    time.sleep(delay)
                continue

            if status in _RESPONSE_FORMAT_REJECTED and json_mode:
                logger.warning(
                    "Provider %s menolak response_format (HTTP %s); "
                    "fallback ke prompt-only + skema JSON di system prompt",
                    self.base_url,
                    status,
                )
                json_mode = False
                last_raw = response.text
                last_content = ""
                continue

            if status != 200:
                last_raw = response.text
                last_content = ""
            else:
                data = response.json()
                finish_reason = self._finish_reason(data)
                self._log_finish_reason(data, model)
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
                if finish_reason == "length" and max_tokens < MAX_OUTPUT_TOKENS:
                    # Respons terpotong (sering karena model reasoning memakai
                    # jatah token untuk reasoning_content). Naikkan batas output
                    # sebelum retry agar percobaan berikutnya tidak terpotong.
                    max_tokens = min(max(max_tokens * 2, max_tokens + 256), MAX_OUTPUT_TOKENS)
                    logger.warning(
                        "Respons provider %s terpotong (finish_reason=length, "
                        "model=%s); retry dengan max_tokens=%d",
                        self.base_url,
                        model or self.model,
                        max_tokens,
                    )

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

    @staticmethod
    def _finish_reason(data: Any) -> Optional[str]:
        """Ambil ``choices[0].finish_reason`` bila ada."""
        if not isinstance(data, dict):
            return None
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            return None
        choice = choices[0]
        if not isinstance(choice, dict):
            return None
        reason = choice.get("finish_reason")
        return reason if isinstance(reason, str) else None

    def _log_finish_reason(self, data: Any, model: Optional[str]) -> None:
        finish_reason = self._finish_reason(data)
        if finish_reason in {"content_filter", "refusal", "length"}:
            logger.warning(
                "Provider %s menghentikan respons (finish_reason=%s, model=%s)",
                self.base_url,
                finish_reason,
                model or self.model,
            )

    def check_health(self) -> dict[str, Any]:
        """Cek ketersediaan provider cloud dan model."""
        if not self.api_key:
            return {
                "ok": False,
                "provider": self.provider,
                "error": "LLM_API_KEY belum diset",
            }
        try:
            with httpx.Client(timeout=10) as client:
                response = client.get(
                    f"{self.base_url}/models", headers=self._headers()
                )
            if response.status_code != 200:
                error = f"HTTP {response.status_code}"
                if response.status_code in (401, 403):
                    error += " (API key ditolak/kedaluwarsa)"
                return {
                    "ok": False,
                    "provider": self.provider,
                    "error": error,
                }
            payload = response.json()
            items = payload.get("data") if isinstance(payload, dict) else None
            names = {
                item.get("id")
                for item in (items or [])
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
