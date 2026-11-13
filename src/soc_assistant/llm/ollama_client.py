import time
import json
from typing import Any, Dict, Optional

import httpx
from pydantic import BaseModel, ValidationError

from soc_assistant.triage.schema import TriageOutput


class OllamaClient:
    """Klien Ollama dengan structured output, retry, dan timeout."""

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "qwen2.5:7b-instruct", timeout: int = 120):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def _build_payload(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "format": TriageOutput.model_json_schema(),
            "stream": False,
            "options": {
                "temperature": 0,
                "seed": 42,
                "num_ctx": 4096,
                "num_predict": 600,
            },
        }

    def _parse_content_to_triage(self, content: Any) -> Optional[TriageOutput]:
        """
        Parse konten respons Ollama menjadi TriageOutput.
        Mencoba beberapa strategi:
        1. Jika content sudah berupa dict -> model_validate langsung
        2. Jika content berupa string -> json.loads lalu model_validate
        3. Jika content sudah JSON-valid string -> model_validate_json
        """
        try:
            # Strategy 1: content sudah dict
            if isinstance(content, dict):
                return TriageOutput.model_validate(content)

            # Strategy 2: content adalah string, coba json.loads lalu model_validate
            if isinstance(content, str):
                # Coba parse dulu sebagai JSON
                try:
                    content_dict = json.loads(content)
                    if isinstance(content_dict, dict):
                        return TriageOutput.model_validate(content_dict)
                except (json.JSONDecodeError, ValueError):
                    pass

                # Fallback: coba model_validate_json langsung
                try:
                    return TriageOutput.model_validate_json(content)
                except Exception:
                    pass

                return None

            # Strategy 3: data langsung adalah dict
            if isinstance(content, TriageOutput):
                return content

            return None
        except (ValidationError, Exception):
            return None

    def triage(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        """
        Jalankan triase ke Ollama dengan retry dan timeout.
        """
        start_ms = time.time() * 1000
        last_raw = ""
        valid_json = 0
        attempts = 0

        for attempt in range(3):
            attempts = attempt + 1
            payload = self._build_payload(system_prompt, user_prompt)
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.post(f"{self.base_url}/api/chat", json=payload)
                    if resp.status_code != 200:
                        last_raw = resp.text
                        if attempt < 2:
                            user_prompt = "Keluaran sebelumnya tidak valid. Balas hanya JSON sesuai skema."
                            continue
                        return self._build_result(valid_json, attempts, int((time.time() * 1000) - start_ms), last_raw)

                    data = resp.json()
                    last_raw = str(data) if data else ""

                    # Extract content from Ollama response
                    msg = data.get("message", {}) if isinstance(data, dict) else {}
                    if isinstance(msg, dict):
                        content = msg.get("content", "")
                    else:
                        content = str(msg)

                    # Coba parse konten
                    parsed = self._parse_content_to_triage(content)

                    if parsed is not None:
                        valid_json = 1
                        latency_ms = int((time.time() * 1000) - start_ms)
                        return {
                            "verdict": parsed.verdict,
                            "severity": parsed.severity,
                            "attack_category": parsed.attack_category,
                            "confidence": parsed.confidence,
                            "summary": parsed.summary,
                            "reasoning": parsed.reasoning,
                            "indicators": parsed.indicators,
                            "recommended_actions": parsed.recommended_actions,
                            "valid_json": valid_json,
                            "attempts": attempts,
                            "latency_ms": latency_ms,
                            "raw_response": last_raw,
                        }
                    else:
                        # Gagal parse, retry if under limit
                        if attempt < 2:
                            user_prompt = "Keluaran sebelumnya tidak valid. Balas hanya JSON sesuai skema."
                            continue
                        valid_json = 0
                        latency_ms = int((time.time() * 1000) - start_ms)
                        return self._build_result(valid_json, attempts, latency_ms, last_raw)

            except httpx.TimeoutException:
                last_raw = "Timeout reaching Ollama"
                if attempt < 2:
                    user_prompt = "Keluaran sebelumnya tidak valid. Balas hanya JSON sesuai skema."
                    continue
                return self._build_result(valid_json, attempts, int((time.time() * 1000) - start_ms), last_raw)
            except Exception as e:
                last_raw = str(e)
                if attempt < 2:
                    user_prompt = "Keluaran sebelumnya tidak valid. Balas hanya JSON sesuai skema."
                    continue
                valid_json = 0
                latency_ms = int((time.time() * 1000) - start_ms)
                return self._build_result(valid_json, attempts, latency_ms, last_raw)

        latency_ms = int((time.time() * 1000) - start_ms)
        return self._build_result(valid_json, attempts, latency_ms, last_raw)

    def _build_result(
        self,
        valid_json: int,
        attempts: int,
        latency_ms: int,
        last_raw: str,
    ) -> Dict[str, Any]:
        return {
            "verdict": None if valid_json == 0 else "",
            "severity": None if valid_json == 0 else "",
            "attack_category": None if valid_json == 0 else "",
            "confidence": None if valid_json == 0 else 0.0,
            "summary": None if valid_json == 0 else "",
            "reasoning": None if valid_json == 0 else "",
            "indicators": None if valid_json == 0 else [],
            "recommended_actions": None if valid_json == 0 else [],
            "valid_json": valid_json,
            "attempts": attempts,
            "latency_ms": latency_ms,
            "raw_response": last_raw,
        }