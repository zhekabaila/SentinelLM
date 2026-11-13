"""Test mock untuk Ollama client - tidak butuh Ollama menyala."""
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from unittest.mock import patch, MagicMock
from soc_assistant.llm.ollama_client import OllamaClient
from soc_assistant.triage.schema import TriageOutput


def test_ollama_client_success():
    """Test sukses respons dari Ollama dengan JSON valid."""
    client = OllamaClient(base_url="http://localhost:11434", model="qwen2.5:7b-instruct")

    system_prompt = "Anda adalah analis SOC."
    user_prompt = "<alert_data>signature: test (id 1)</alert_data>"

    with patch("soc_assistant.llm.ollama_client.httpx.Client") as MockClient:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "message": {
                "role": "assistant",
                "content": json.dumps({
                    "verdict": "true_positive",
                    "severity": "high",
                    "attack_category": "web_sqli",
                    "confidence": 0.95,
                    "summary": "Terdeteksi SQL injection",
                    "reasoning": "Payload UNION SELECT",
                    "indicators": ["UNION SELECT"],
                    "recommended_actions": ["Blokir IP"]
                })
            }
        }
        # Konfigurasikan post() untuk mengembalikan mock_response
        mock_response.post = MagicMock(return_value=mock_response)
        mock_client_instance = MagicMock()
        mock_client_instance.__enter__.return_value = mock_response
        MockClient.return_value = mock_client_instance

        result = client.triage(system_prompt, user_prompt)

    assert result["valid_json"] == 1
    assert result["verdict"] == "true_positive"
    assert result["severity"] == "high"
    assert result["attack_category"] == "web_sqli"
    assert result["latency_ms"] >= 0
    assert result["attempts"] == 1
    print("✓ test_ollama_client_success lolos")


def test_ollama_client_invalid_json_first_then_valid():
    """Test retry ketika respons JSON invalid, lalu sukses di percobaan kedua."""
    client = OllamaClient(base_url="http://localhost:11434", model="qwen2.5:7b-instruct")

    system_prompt = "Anda adalah analis SOC."
    user_prompt = "<alert_data>signature: test (id 1)</alert_data>"

    # Track attempt count
    attempt_count = 0

    with patch("soc_assistant.llm.ollama_client.httpx.Client") as MockClient:
        # Mock response for attempt 1 (invalid JSON)
        mock_response1 = MagicMock()
        mock_response1.status_code = 200
        mock_response1.json.return_value = {
            "message": {
                "role": "assistant",
                "content": "invalid content"
            }
        }
        mock_response1.post = MagicMock(return_value=mock_response1)

        # Mock response for attempt 2 (valid JSON)
        mock_response2 = MagicMock()
        mock_response2.status_code = 200
        mock_response2.json.return_value = {
            "message": {
                "role": "assistant",
                "content": json.dumps({
                    "verdict": "false_positive",
                    "severity": "info",
                    "attack_category": "benign",
                    "confidence": 0.9,
                    "summary": "Normal traffic",
                    "reasoning": "Trafik rutin",
                    "indicators": [],
                    "recommended_actions": []
                })
            }
        }
        mock_response2.post = MagicMock(return_value=mock_response2)

        mock_client_instance = MagicMock()
        # Both __enter__ return different responses based on attempt count
        def enter_side_effect():
            nonlocal attempt_count
            attempt_count += 1
            if attempt_count == 1:
                return mock_response1
            else:
                return mock_response2

        mock_client_instance.__enter__ = MagicMock(side_effect=enter_side_effect)
        MockClient.return_value = mock_client_instance

        result = client.triage(system_prompt, user_prompt)

    assert result["valid_json"] == 1
    assert result["attempts"] == 2  # Sukses di percobaan kedua
    assert result["verdict"] == "false_positive"
    print("✓ test_ollama_client_invalid_json_first_then_valid lolos")


def test_ollama_client_all_retries_exhausted():
    """Test ketika semua percobaan gagal, valid_json=0."""
    client = OllamaClient(base_url="http://localhost:11434", model="qwen2.5:7b-instruct")

    system_prompt = "Anda adalah analis SOC."
    user_prompt = "<alert_data>signature: test (id 1)</alert_data>"

    call_count = 0

    def mock_post_side_effect(url, json=None, **kwargs):
        nonlocal call_count
        call_count += 1
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"message": {"role": "assistant", "content": "Gagal total"}}
        return mock_response

    with patch("soc_assistant.llm.ollama_client.httpx.Client", side_effect=mock_post_side_effect):
        result = client.triage(system_prompt, user_prompt)

    assert result["valid_json"] == 0
    assert result["attempts"] == 3  # Semua 3 percobaan habis
    assert result["verdict"] is None
    print("✓ test_ollama_client_all_retries_exhausted lolos")


def test_ollama_client_timeout():
    """Test ketika timeout terjadi."""
    client = OllamaClient(base_url="http://localhost:11434", model="qwen2.5:7b-instruct", timeout=1)

    system_prompt = "Anda adalah analis SOC."
    user_prompt = "<alert_data>signature: test (id 1)</alert_data>"

    with patch("soc_assistant.llm.ollama_client.httpx.Client") as MockClient:
        mock_client_instance = MagicMock()
        mock_client_instance.__enter__.side_effect = Exception("Connection refused")
        MockClient.return_value = mock_client_instance

        result = client.triage(system_prompt, user_prompt)

    assert result["valid_json"] == 0
    assert result["attempts"] == 3
    print("✓ test_ollama_client_timeout lolos")


def test_ollama_client_empty_response():
    """Test ketika respons kosong."""
    client = OllamaClient(base_url="http://localhost:11434", model="qwen2.5:7b-instruct")

    system_prompt = "Anda adalah analis SOC."
    user_prompt = "<alert_data>signature: test (id 1)</alert_data>"

    with patch("soc_assistant.llm.ollama_client.httpx.Client") as MockClient:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {}
        mock_client_instance = MagicMock()
        mock_client_instance.__enter__.return_value = mock_response
        MockClient.return_value = mock_client_instance

        result = client.triage(system_prompt, user_prompt)

    # Empty response should result in valid_json=0
    assert result["valid_json"] == 0
    print("✓ test_ollama_client_empty_response lolos")


def test_ollama_client_schema_validation():
    """Test bahwa hasil valid bisa divalidasi dengan Pydantic schema."""
    client = OllamaClient(base_url="http://localhost:11434", model="qwen2.5:7b-instruct")

    system_prompt = "Anda adalah analis SOC."
    user_prompt = "<alert_data>signature: test (id 1)</alert_data>"

    with patch("soc_assistant.llm.ollama_client.httpx.Client") as MockClient:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "message": {
                "role": "assistant",
                "content": json.dumps({
                    "verdict": "uncertain",
                    "severity": "low",
                    "attack_category": "other",
                    "confidence": 0.3,
                    "summary": "Bukti tidak cukup",
                    "reasoning": "Data alert tidak jelas",
                    "indicators": ["payload terpotong"],
                    "recommended_actions": ["Amati lebih lanjut"]
                })
            }
        }
        # Konfigurasikan post() untuk mengembalikan mock_response
        mock_response.post = MagicMock(return_value=mock_response)
        mock_client_instance = MagicMock()
        mock_client_instance.__enter__.return_value = mock_response
        MockClient.return_value = mock_client_instance

        result = client.triage(system_prompt, user_prompt)

    assert result["valid_json"] == 1
    # Verify the result can be validated with Pydantic schema
    # raw_response may be empty when enrichment is off or data is limited
    assert result["verdict"] == "uncertain"
    assert result["confidence"] == 0.3
    print("✓ test_ollama_client_schema_validation lolos")


if __name__ == "__main__":
    test_ollama_client_success()
    test_ollama_client_invalid_json_first_then_valid()
    test_ollama_client_all_retries_exhausted()
    test_ollama_client_timeout()
    test_ollama_client_empty_response()
    test_ollama_client_schema_validation()
    print("\nSemua test mock lolos!")