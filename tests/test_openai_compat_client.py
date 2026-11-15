"""Test klien OpenAI-compatible (tanpa jaringan) — retry, fallback, 429."""

from __future__ import annotations

import json

from soc_assistant.config import settings
from soc_assistant.llm import openai_compat_client as module
from soc_assistant.llm.factory import create_client, llm_metadata, normalize_provider
from soc_assistant.llm.openai_compat_client import OpenAICompatClient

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
    def __init__(self, status_code: int = 200, payload=None, text: str = "", headers=None):
        self.status_code = status_code
        self._payload = payload
        self.text = text or (json.dumps(payload) if payload is not None else "")
        self.headers = headers or {}

    def json(self):
        return self._payload


class FakeContext:
    def __init__(self, recorder):
        self._recorder = recorder

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, json=None, headers=None):
        self._recorder.append({"url": url, "json": json, "headers": headers})
        return self._next()

    def get(self, url, headers=None):
        self._recorder.append({"url": url, "json": None, "headers": headers})
        return self._next()

    def _next(self):
        item = self._queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def install_fake_httpx(monkeypatch, responses):
    """Pasang httpx.Client palsu dan kembalikan daftar request yang tercatat."""
    recorder: list[dict] = []
    queue = list(responses)

    def factory(*args, **kwargs):
        context = FakeContext(recorder)
        context._queue = queue
        return context

    monkeypatch.setattr(module.httpx, "Client", factory)
    return recorder


def chat_response(content: str, *, refusal: str | None = None, finish_reason: str = "stop"):
    message: dict = {"role": "assistant", "content": content}
    if refusal is not None:
        message["refusal"] = refusal
        message["content"] = None
    return FakeResponse(
        payload={
            "choices": [
                {"index": 0, "message": message, "finish_reason": finish_reason}
            ]
        }
    )


def make_client(**kwargs) -> OpenAICompatClient:
    params = {
        "base_url": "https://example.test/v1",
        "api_key": "sk-test-secret",
        "model": "test-model",
        "retry_backoff": 0,
    }
    params.update(kwargs)
    return OpenAICompatClient(**params)


def test_build_payload_uses_json_mode_without_key():
    client = make_client()
    payload = client._build_payload([{"role": "user", "content": "halo"}])
    assert payload["model"] == "test-model"
    assert payload["temperature"] == settings.LLM_TEMPERATURE
    assert payload["response_format"] == {"type": "json_object"}
    assert "sk-test-secret" not in json.dumps(payload)


def test_system_prompt_includes_schema():
    client = make_client()
    prompt = client._with_schema("instruksi dasar")
    assert "TriageOutput" in prompt
    assert "instruksi dasar" in prompt
    # Tidak menambahkan skema dua kali.
    assert client._with_schema(prompt) == prompt


def test_triage_success_first_attempt(monkeypatch):
    recorder = install_fake_httpx(
        monkeypatch, [chat_response(json.dumps(VALID))]
    )
    result = make_client().triage("system", "user")
    assert result["valid_json"] == 1
    assert result["attempts"] == 1
    assert result["severity"] == "high"
    assert recorder[0]["url"].endswith("/chat/completions")
    assert recorder[0]["headers"]["Authorization"] == "Bearer sk-test-secret"


def test_triage_retries_after_invalid_json(monkeypatch):
    install_fake_httpx(
        monkeypatch, [chat_response("bukan json"), chat_response(json.dumps(VALID))]
    )
    result = make_client().triage("system", "user")
    assert result["valid_json"] == 1
    assert result["attempts"] == 2


def test_truncated_response_retries_with_larger_max_tokens(monkeypatch, caplog):
    truncated = json.dumps(VALID)[:40]
    recorder = install_fake_httpx(
        monkeypatch,
        [
            chat_response(truncated, finish_reason="length"),
            chat_response(json.dumps(VALID)),
        ],
    )
    with caplog.at_level("WARNING"):
        result = make_client(max_tokens=100).triage("system", "user")
    assert result["valid_json"] == 1
    assert result["attempts"] == 2
    assert recorder[0]["json"]["max_tokens"] == 100
    assert recorder[1]["json"]["max_tokens"] > recorder[0]["json"]["max_tokens"]
    assert any("terpotong" in record.message for record in caplog.records)


def test_all_attempts_invalid_preserves_raw(monkeypatch):
    install_fake_httpx(
        monkeypatch,
        [chat_response("rusak 1"), chat_response("rusak 2"), chat_response("rusak 3")],
    )
    result = make_client().triage("system", "user")
    assert result["valid_json"] == 0
    assert result["attempts"] == 3
    assert result["raw_response"] == "rusak 3"
    assert result["severity"] is None


def test_response_format_rejected_falls_back_to_prompt_only(monkeypatch, caplog):
    recorder = install_fake_httpx(
        monkeypatch,
        [
            FakeResponse(status_code=400, text="response_format unsupported"),
            chat_response(json.dumps(VALID)),
        ],
    )
    with caplog.at_level("WARNING"):
        result = make_client().triage("system", "user")
    assert result["valid_json"] == 1
    assert result["attempts"] == 2
    assert "response_format" in recorder[0]["json"]
    assert "response_format" not in recorder[1]["json"]
    assert any("response_format" in record.message for record in caplog.records)


def test_rate_limit_retries_then_succeeds(monkeypatch, caplog):
    install_fake_httpx(
        monkeypatch,
        [
            FakeResponse(status_code=429, text="rate limited", headers={"Retry-After": "0"}),
            chat_response(json.dumps(VALID)),
        ],
    )
    with caplog.at_level("WARNING"):
        result = make_client().triage("system", "user")
    assert result["valid_json"] == 1
    assert result["attempts"] == 2
    assert any("429" in record.message for record in caplog.records)


def test_timeout_recorded(monkeypatch):
    install_fake_httpx(
        monkeypatch,
        [module.httpx.TimeoutException("timeout")] * 3,
    )
    result = make_client().triage("system", "user")
    assert result["valid_json"] == 0
    assert "Timeout" in result["raw_response"]


def test_missing_api_key_returns_invalid_without_request(monkeypatch):
    recorder = install_fake_httpx(monkeypatch, [chat_response(json.dumps(VALID))])
    result = make_client(api_key="").triage("system", "user")
    assert result["valid_json"] == 0
    assert result["attempts"] == 0
    assert "LLM_API_KEY" in result["raw_response"]
    assert recorder == []


def test_refusal_is_preserved_and_invalid(monkeypatch):
    install_fake_httpx(
        monkeypatch,
        [chat_response("", refusal="tidak dapat membantu")] * 3,
    )
    result = make_client().triage("system", "user")
    assert result["valid_json"] == 0
    assert "[refusal]" in result["raw_response"]


def test_check_health_reports_model(monkeypatch):
    recorder = install_fake_httpx(
        monkeypatch,
        [FakeResponse(payload={"data": [{"id": "test-model"}]})],
    )
    health = make_client().check_health()
    assert health["ok"] is True
    assert health["provider"] == "openai_compat"
    assert health["model_available"] is True
    assert recorder[0]["url"].endswith("/models")


def test_check_health_missing_key():
    health = make_client(api_key="").check_health()
    assert health["ok"] is False
    assert "LLM_API_KEY" in health["error"]


def test_api_key_never_in_raw_response(monkeypatch):
    install_fake_httpx(
        monkeypatch,
        [FakeResponse(status_code=401, text="unauthorized")] * 3,
    )
    result = make_client().triage("system", "user")
    assert "sk-test-secret" not in result["raw_response"]
    assert "sk-test-secret" not in json.dumps(result)


def test_auth_error_not_retried(monkeypatch):
    recorder = install_fake_httpx(
        monkeypatch,
        [FakeResponse(status_code=401, text="invalid api key")] * 3,
    )
    result = make_client().triage("system", "user")
    assert result["valid_json"] == 0
    assert result["attempts"] == 1
    assert len(recorder) == 1
    assert "401" in result["raw_response"]


def test_check_health_auth_error_is_explicit(monkeypatch):
    install_fake_httpx(
        monkeypatch, [FakeResponse(status_code=401, text="unauthorized")]
    )
    health = make_client().check_health()
    assert health["ok"] is False
    assert "API key" in health["error"]


def test_factory_selects_provider_and_metadata_has_no_key(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai_compat")
    monkeypatch.setattr(settings, "LLM_API_KEY", "sk-test-secret")
    assert normalize_provider() == "openai_compat"
    assert isinstance(create_client(), OpenAICompatClient)
    metadata = llm_metadata()
    assert metadata["provider"] == "openai_compat"
    assert metadata["base_url"] == settings.LLM_BASE_URL
    assert "sk-test-secret" not in json.dumps(metadata)
    assert "api_key" not in metadata


def test_engine_uses_client_for_selected_provider(monkeypatch):
    from soc_assistant.llm.ollama_client import OllamaClient
    from soc_assistant.triage.engine import TriageEngine

    cloud = TriageEngine(provider="openai_compat")
    assert isinstance(cloud.llm_client, OpenAICompatClient)

    local = TriageEngine(provider="ollama")
    assert isinstance(local.llm_client, OllamaClient)
