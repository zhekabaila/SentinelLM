"""Test untuk Fase 3 modul: triage engine, evaluasi."""

import json
import os
import sys
import tempfile

# Add project root to path
sys.path.insert(0, "/Users/zhekabaila/SentinelLM")

from soc_assistant.triage.engine import OllamaClient, TriageEngine
from soc_assistant.triage.schema import TriageOutput
from soc_assistant.eval import compute_metrics, evaluate_split


def test_triage_engine_initialization():
    """Test TriageEngine initialization."""
    client = OllamaClient(base_url="http://localhost:11434", model="qwen2.5:7b-instruct")
    engine = TriageEngine(ollama_client=client, system_prompt="Test system prompt", output_language="id")
    assert engine is not None
    assert engine.output_language == "id"
    print("✓ test_triage_engine_initialization lolos")


def test_ollama_client_schema():
    """Test Ollama client menghasilkan schema yang valid."""
    client = OllamaClient(base_url="http://localhost:11434", model="qwen2.5:7b-instruct")
    
    # Test bahwa model_json_schema menghasilkan schema yang valid
    schema = client._build_payload("System prompt", "User prompt")
    assert "format" in schema
    assert schema["format"] == TriageOutput.model_json_schema()
    print("✓ test_ollama_client_schema lolos")


def test_compute_metrics():
    """Test komputasi metrik evaluasi."""
    # Buat data uji sederhana
    triage_results = [
        {
            "group_id": 1,
            "verdict": "true_positive",
            "severity": "high",
            "attack_category": "web_sqli",
            "confidence": 0.9,
            "summary": "Test summary",
            "reasoning": "Test reasoning",
            "indicators": ["test"],
            "recommended_actions": ["test"],
            "valid_json": 1,
            "attempts": 1,
            "latency_ms": 100,
        },
        {
            "group_id": 2,
            "verdict": "false_positive",
            "severity": "info",
            "attack_category": "benign",
            "confidence": 0.8,
            "summary": "Test summary 2",
            "reasoning": "Test reasoning 2",
            "indicators": ["test2"],
            "recommended_actions": ["test2"],
            "valid_json": 1,
            "attempts": 1,
            "latency_ms": 150,
        },
    ]
    
    labels = [
        {
            "group_id": 1,
            "gt_is_attack": 1,
            "gt_attack_type": "web_sqli",
            "gt_severity": "high",
        },
        {
            "group_id": 2,
            "gt_is_attack": 0,
            "gt_attack_type": "benign",
            "gt_severity": "info",
        },
    ]
    
    metrics = compute_metrics(triage_results, labels, "dev")
    
    # Cek bahwa metrik tersedia
    assert "f1_binary" in metrics
    assert "recall_binary" in metrics
    assert "precision_binary" in metrics
    assert "macro_f1" in metrics
    print("✓ test_compute_metrics lolos")


def test_evaluate_split():
    """Test evaluate_split fungsi."""
    # Buat file JSON sementara
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump([
            {"group_id": 1, "verdict": "true_positive", "severity": "high"},
            {"group_id": 2, "verdict": "false_positive", "severity": "info"}
        ], f)
        triage_path = f.name
    
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump([
            {"group_id": 1, "gt_is_attack": 1, "gt_attack_type": "web_sqli", "gt_severity": "high"},
            {"group_id": 2, "gt_is_attack": 0, "gt_attack_type": "benign", "gt_severity": "info"}
        ], f)
        labels_path = f.name
    
    try:
        metrics = evaluate_split(triage_path, labels_path, "dev")
        assert "split" in metrics
        assert metrics["split"] == "dev"
        print("✓ test_evaluate_split lolos")
    finally:
        os.unlink(triage_path)
        os.unlink(labels_path)


def test_sha1_deterministik_from_engine():
    """Test deterministik sha1 dari engine."""
    from soc_assistant.normalize import sha1_deterministik
    
    ts = "2026-11-20T08:15:00.123Z"
    flow_id = "172.28.0.10:49723->172.28.0.20:80"
    sig_id = 2024311
    src = "172.28.0.10"
    dst = "172.28.0.20"
    
    result = sha1_deterministik(ts, flow_id, sig_id, src, dst)
    result2 = sha1_deterministik(ts, flow_id, sig_id, src, dst)
    assert result == result2
    assert len(result) == 40
    print("✓ test_sha1_deterministik_from_engine lolos")


if __name__ == "__main__":
    test_triage_engine_initialization()
    test_ollama_client_schema()
    test_compute_metrics()
    test_evaluate_split()
    test_sha1_deterministik_from_engine()
    print("\nSemua test Fase 3 lolos!")