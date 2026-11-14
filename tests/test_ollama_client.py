"""Test klien Ollama (tanpa jaringan) — retry, validasi, raw response."""

from __future__ import annotations

import json

import pytest

from soc_assistant.config import settings
from soc_assistant.llm import ollama_client as module
from soc_assistant.llm.ollama_client import OllamaClient
from soc_assistant.triage.schema import TriageOutput

VALID = {
    "verdict": "true_positive",
    "severity": "high",
    "attack_category": "web_sqli",
    "confidence": 0.91,
    "summary": "SQL injection terdeteksi",
    "reasoning": "Payload UNION SELECT pada parameter id",
    "indicators": ["UNION SELECT"],
    "recommended_actions": ["periksa log aplikasi"],
}


class FakeResponse:
    def __init__(self, status_code: int = 200, payload=None, text: str = ""):
        self.status_code = status_code
        self._payload = payload
        self.text = text or (json.dumps(payload) if payload is not None else "")

    def json(self):
        return self._payload


class FakeContext:
    def __init__(self, response_factory):
        self._response_factory = response_factory

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, json=None):
        return self._response_factory(url, json)

    def get(self, url):
        return self._response_factory(url, None)


def install_fake_httpx(monkeypatch, responses):
    """Pasang httpx.Client palsu yang mengembalikan respons berurutan."""
    queue = list(responses)

    def factory(*args, **kwargs):
        def respond(url, payload):
            if not queue:
                return FakeResponse(status_code=500, text="no response")
            item = queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        return FakeContext(respond)

    monkeypatch.setattr(module.httpx, "Client", factory)


def chat_response(content: str) -> FakeResponse:
    return FakeResponse(
        payload={"message": {"role": "assistant", "content": content}}
    )


def test_build_payload_uses_settings_and_schema():
    client = OllamaClient()
    payload = client._build_payload(
        [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "user"},
        ]
    )
    assert payload["model"] == settings.OLLAMA_MODEL
    assert payload["stream"] is False
    assert payload["options"]["temperature"] == settings.LLM_TEMPERATURE
    assert payload["options"]["seed"] == settings.LLM_SEED
    assert payload["format"]["title"] == "TriageOutput"


def test_triage_success_first_attempt(monkeypatch):
    install_fake_httpx(monkeypatch, [chat_response(json.dumps(VALID))])
    result = OllamaClient().triage("system", "user")
    assert result["valid_json"] == 1
    assert result["attempts"] == 1
    assert result["severity"] == "high"
    assert json.loads(result["raw_response"])["severity"] == "high"


def test_triage_retries_after_invalid_json(monkeypatch):
    responses = [
        chat_response("bukan json"),
        chat_response(json.dumps(VALID)),
    ]
    install_fake_httpx(monkeypatch, responses)
    client = OllamaClient()
    result = client.triage("system", "user")
    assert result["valid_json"] == 1
    assert result["attempts"] == 2
    assert json.loads(result["raw_response"])["verdict"] == "true_positive"


def test_triage_all_attempts_invalid_preserves_raw(monkeypatch):
    install_fake_httpx(
        monkeypatch,
        [chat_response("rusak 1"), chat_response("rusak 2"), chat_response("rusak 3")],
    )
    result = OllamaClient().triage("system", "user")
    assert result["valid_json"] == 0
    assert result["attempts"] == 3
    assert result["raw_response"] == "rusak 3"
    assert result["severity"] is None


def test_triage_http_error_recorded(monkeypatch):
    install_fake_httpx(
        monkeypatch,
        [FakeResponse(status_code=500, text="internal error")] * 3,
    )
    result = OllamaClient().triage("system", "user")
    assert result["valid_json"] == 0
    assert result["raw_response"] == "internal error"


def test_triage_timeout_recorded(monkeypatch):
    install_fake_httpx(
        monkeypatch,
        [module.httpx.TimeoutException("timeout")] * 3,
    )
    result = OllamaClient().triage("system", "user")
    assert result["valid_json"] == 0
    assert "Timeout" in result["raw_response"]


def test_parse_content_valid_and_invalid():
    assert OllamaClient.parse_content(json.dumps(VALID)) is not None
    assert OllamaClient.parse_content("not json") is None
    assert OllamaClient.parse_content(json.dumps({**VALID, "severity": "unknown"})) is None
    assert OllamaClient.parse_content(json.dumps({**VALID, "confidence": 101})) is None


def test_check_health_reports_model(monkeypatch):
    install_fake_httpx(
        monkeypatch,
        [
            FakeResponse(
                payload={"models": [{"name": settings.OLLAMA_MODEL}]},
            )
        ],
    )
    health = OllamaClient().check_health()
    assert health["ok"] is True
    assert health["model_available"] is True


def test_check_health_handles_connection_error(monkeypatch):
    install_fake_httpx(monkeypatch, [RuntimeError("connection refused")])
    health = OllamaClient().check_health()
    assert health["ok"] is False
    assert "connection refused" in health["error"]


def test_triage_output_schema_limits():
    with pytest.raises(Exception):
        TriageOutput.model_validate({**VALID, "summary": "x" * 401})
