"""Triage Engine - Core triase logik menggunakan Ollama dengan structured output.

Mengimplementasikan speifikasi LLM_SPEC.md bagian 2-5:
- Structured output via Ollama API parameter `format`
- Temperature=0, seed=42 untuk deterministik
- Retry maksimal 2 kali pada JSON tidak valid atau validasi Pydantic gagal
- Ukur latency_ms dari total waktu semua percobaan
- Simpan raw_response terakhir (termasuk saat JSON tidak valid)
- valid_json=0 jika semua percobaan gagal
"""

import json
import time
import asyncio
from typing import Any, Dict, Optional, Tuple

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

    def triage(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        """
        Jalankan triase ke Ollama dengan retry dan timeout.

        Mengembalikan dict dengan kunci:
        - verdict, severity, attack_category, confidence, summary, reasoning, indicators, recommended_actions
        - valid_json (int: 1 or 0)
        - attempts (int: 1, 2, atau 3)
        - latency_ms (total waktu semua percobaan)
        - raw_response (str: respons mentah terakhir)
        """
        start_ms = time.time() * 1000
        last_raw = ""
        valid_json = 0
        attempts = 0

        for attempt in range(3):  # max 3 attempts: initial + 2 retries
            attempts = attempt + 1
            payload = self._build_payload(system_prompt, user_prompt)
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.post(f"{self.base_url}/api/chat", json=payload)
                    if resp.status_code != 200:
                        last_raw = resp.text
                        if attempt < 2:
                            # Add retry prompt instruction
                            user_prompt = "Keluaran sebelumnya tidak valid. Balas hanya JSON sesuai skema."
                            continue
                        valid_json = 0
                        latency_ms = int((time.time() * 1000) - start_ms)
                        return self._build_result(
                            valid_json, attempts, latency_ms, last_raw
                        )

                    data = resp.json()
                    last_raw = str(data) if data else ""

                    # Try to validate with Pydantic
                    try:
                        msg = data.get("message", {}) if isinstance(data, dict) else {}
                        if isinstance(msg, dict):
                            content = msg.get("content", "")
                        else:
                            content = str(msg)

                        # Strategy 1: content is a JSON string -> model_validate_json
                        if isinstance(content, str):
                            try:
                                parsed = TriageOutput.model_validate_json(content)
                            except Exception:
                                # Fallback: try json.loads then model_validate
                                try:
                                    content_dict = json.loads(content)
                                    parsed = TriageOutput.model_validate(content_dict)
                                except Exception:
                                    parsed = None
                        # Strategy 2: content is already a dict -> model_validate
                        elif isinstance(content, dict):
                            parsed = TriageOutput.model_validate(content)
                        # Strategy 3: data itself is a dict
                        else:
                            parsed = None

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
                            # Failed to parse, retry if under limit
                            if attempt < 2:
                                user_prompt = "Keluaran sebelumnya tidak valid. Balas hanya JSON sesuai skema."
                                continue
                            valid_json = 0
                            latency_ms = int((time.time() * 1000) - start_ms)
                            return self._build_result(valid_json, attempts, latency_ms, last_raw)

                    except ValidationError:
                        # Validasi Pydantic gagal, retry if under limit
                        if attempt < 2:
                            user_prompt = "Keluaran sebelumnya tidak valid. Balas hanya JSON sesuai skema."
                            continue
                        valid_json = 0
                        latency_ms = int((time.time() * 1000) - start_ms)
                        return self._build_result(valid_json, attempts, latency_ms, last_raw)
                    except Exception:
                        # Exception lain, retry if under limit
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

        # Fallback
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


class TriageEngine:
    """Engine triase yang membangun prompt dari TriageContext dan memanggil Ollama."""

    def __init__(self, ollama_client: OllamaClient, system_prompt: str, output_language: str = "id"):
        self.ollama_client = ollama_client
        self.system_prompt = system_prompt
        self.output_language = output_language

    def _render_user_prompt(self, context: Dict[str, Any]) -> str:
        """Render user prompt dari TriageContext menggunakan Jinja2."""
        from jinja2 import Template

        # Siapkan data untuk rendering
        http_method = context.get("http_method", "")
        http_url = context.get("http_url", "")
        http_status = context.get("http_status", "")
        user_agent = context.get("user_agent", "")
        related_signatures = context.get("related_signatures", [])
        payload_excerpt = context.get("payload_excerpt", "")

        # Sanitasi payload_excerpt: netralkan </alert_data>
        safe_payload_excerpt = payload_excerpt.replace("</alert_data>", "</alert_data_>") if payload_excerpt else ""

        # Render template
        template_str = """<alert_data>
signature: {{ signature }} (id {{ signature_id }})
category: {{ category }}
suricata_severity: {{ source_severity }}   # 1=tinggi, 2=sedang, 3=rendah
jumlah_alert: {{ alert_count }} dalam {{ duration_seconds }} detik
src: {{ src_ip }} (peran: {{ src_role }})
dst: {{ dst_ip }}:{{ dst_ports }} (peran: {{ dst_role }}, kritikalitas: {{ dst_criticality }}, layanan: {{ dst_service }})
{% if http_method %}http: {{ http_method }} {{ http_url }} -> status {{ http_status }}, user-agent: {{ user_agent }}{% endif %}
alert_terkait_dari_src_10_menit_terakhir: {{ related_signatures | tojson }}
payload_excerpt: <<<{{ payload_excerpt }}>>>
</alert_data>"""

        template = Template(template_str)
        return template.render(
            signature=context.get("signature", ""),
            signature_id=context.get("signature_id", 0),
            category=context.get("category", ""),
            source_severity=context.get("source_severity", 0),
            alert_count=context.get("alert_count", 1),
            duration_seconds=context.get("duration_seconds", 0),
            src_ip=context.get("src_ip", ""),
            src_role=context.get("src_role", ""),
            dst_ip=context.get("dst_ip", ""),
            dst_ports=context.get("dst_ports", []),
            dst_role=context.get("dst_role", ""),
            dst_criticality=context.get("dst_criticality", ""),
            dst_service=context.get("dst_service", ""),
            http_method=http_method if http_method else None,
            http_url=http_url if http_url else None,
            http_status=http_status if http_status else None,
            user_agent=user_agent if user_agent else None,
            related_signatures=related_signatures,
            payload_excerpt=safe_payload_excerpt,
        )

    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Eksekusi triase satu grup alert.

        Args:
            context: Dict berisi TriageContext fields:
                - signature, category, source_severity
                - alert_count, duration_seconds
                - src_ip, src_role
                - dst_ip, dst_ports, dst_role, dst_criticality, dst_service
                - http_method, http_url, http_status, user_agent
                - related_signatures
                - payload_excerpt

        Returns:
            Dict dengan hasil triase dan metadata:
                - verdict, severity, attack_category, confidence
                - summary, reasoning, indicators, recommended_actions
                - valid_json, attempts, latency_ms, raw_response
        """
        # Render user prompt
        user_prompt = self._render_user_prompt(context)

        # Eksekusi ke Ollama
        result = self.ollama_client.triage(self.system_prompt, user_prompt)

        # Tambah context ke result
        result["output_language"] = self.output_language

        return result