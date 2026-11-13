"""Test untuk Fase 5 modul: evaluasi, baselines, laporan."""

import json
import os
import sys
import tempfile

# Add project root to path
sys.path.insert(0, "/Users/zhekabaila/SentinelLM")

from soc_assistant.eval.metrics import compute_binary_metrics, compute_multi_class_metrics, compute_eval_metrics
from soc_assistant.eval.baselines import baseline_majority, baseline_suricata_severity, baseline_category_rule
from soc_assistant.eval.report import save_metrics_csv, save_model_comparison, save_errors_csv, save_run_summary, save_config_summary


def test_compute_binary_metrics():
    """Test metrik eskalasi biner."""
    y_true = ["high", "medium", "low", "high", "critical", "high"]
    y_pred = ["high", "low", "low", "critical", "critical", "high"]
    
    metrics = compute_binary_metrics(y_true, y_pred, ["high", "critical"])
    assert "precision" in metrics
    assert "recall" in metrics
    assert "f1" in metrics
    assert "accuracy" in metrics
    print("✓ test_compute_binary_metrics lolos")


def test_compute_multi_class_metrics():
    """Test metrik multi-class severity."""
    y_true = ["high", "medium", "low", "high", "critical", "info"]
    y_pred = ["high", "low", "medium", "high", "critical", "low"]
    
    metrics = compute_multi_class_metrics(y_true, y_pred)
    assert "f1_per_class" in metrics
    assert "macro_f1" in metrics
    assert "within_one_accuracy" in metrics
    print("✓ test_compute_multi_class_metrics lolos")


def test_compute_eval_metrics():
    """Test komputasi metrik evaluasi lengkap."""
    y_true_severity = ["high", "medium", "low", "high", "critical"]
    y_pred_severity = ["high", "low", "low", "critical", "critical"]
    y_true_attack = [1, 0, 1, 1, 0]
    y_pred_attack = [1, 0, 0, 1, 0]
    y_true_category = ["web_sqli", "benign", "brute_force", "web_sqli", "malware_c2"]
    y_pred_category = ["web_sqli", "benign", "web_sqli", "malware_c2", "malware_c2"]
    
    metrics = compute_eval_metrics(
        y_true_severity, y_pred_severity,
        y_true_attack, y_pred_attack,
        y_true_category, y_pred_category
    )
    
    # Cek bahwa metrik tersedia
    required_keys = ["precision", "recall", "f1", "macro_f1"]
    for key in required_keys:
        assert key in metrics, f"Key {key} tidak ditemukan dalam metrics"
    print("✓ test_compute_eval_metrics lolos")


def test_baseline_majority():
    """Test baseline majority."""
    y_true = [1, 0, 1, 1, 0, 1]
    predictions = baseline_majority(y_true)
    # Mayoritas adalah 1 (3 dari 6 adalah 1)
    assert all(p == 1 for p in predictions)
    print("✓ test_baseline_majority lolos")


def test_baseline_suricata_severity():
    """Test baseline suricata severity."""
    # Baseline B1 peta source_severity integer ke severity string
    y_true = [1, 2, 3, 1]  # 1=tinggi, 2=sedang, 3=rendah
    predictions = baseline_suricata_severity(y_true)
    expected = ["high", "medium", "low", "high"]
    assert predictions == expected
    print("✓ test_baseline_suricata_severity lolos")


def test_baseline_category_rule():
    """Test baseline kategori rule."""
    y_true = ["web_sqli", "benign", "brute_force"]
    category_map = {"web_sqli": "high", "benign": "info", "brute_force": "medium"}
    predictions = baseline_category_rule(y_true, category_map)
    expected = ["high", "info", "medium"]
    assert predictions == expected
    print("✓ test_baseline_category_rule lolos")


def test_save_metrics_csv():
    """Test simpan metrik ke CSV."""
    metrics = {
        "split": "test",
        "model": "qwen2.5:7b",
        "prompt_version": "v1",
        "enrichment": "on",
        "precision": 0.85,
        "recall": 0.80,
        "f1": 0.82,
        "accuracy": 0.83,
        "macro_f1": 0.78,
        "valid_json_rate": 95.5,
        "avg_latency_ms": 120,
        "avg_attempts": 1.0,
    }
    
    path = tempfile.mktemp(suffix=".csv")
    try:
        save_metrics_csv(metrics, path)
        # Baca file kembali
        with open(path, "r") as f:
            content = f.read()
        assert "precision" in content
        assert "0.85" in content
        os.unlink(path)
        print("✓ test_save_metrics_csv lolos")
    finally:
        if os.path.exists(path):
            os.unlink(path)


def test_save_run_summary():
    """Test simpan ringkasan run."""
    metrics = {
        "precision": 0.85,
        "recall": 0.80,
        "f1": 0.82,
    }
    config = {"model": "qwen2.5:7b", "split": "test"}
    
    path = tempfile.mktemp(suffix=".json")
    try:
        save_run_summary("E1-qwen7b", metrics, path)
        with open(path, "r") as f:
            summary = json.load(f)
        assert summary["run_name"] == "E1-qwen7b"
        assert summary["metrics"]["precision"] == 0.85
        os.unlink(path)
        print("✓ test_save_run_summary lolos")
    finally:
        if os.path.exists(path):
            os.unlink(path)


def test_save_config_summary():
    """Simpan ringkasan konfigurasi."""
    config = {"model": "qwen2.5:7b", "split": "test", "enrichment": "on"}
    path = tempfile.mktemp(suffix=".json")
    try:
        save_config_summary(config, path)
        with open(path, "r") as f:
            loaded = json.load(f)
        assert loaded["model"] == "qwen2.5:7b"
        os.unlink(path)
        print("✓ test_save_config_summary lolos")
    finally:
        if os.path.exists(path):
            os.unlink(path)


if __name__ == "__main__":
    test_compute_binary_metrics()
    test_compute_multi_class_metrics()
    test_compute_eval_metrics()
    test_baseline_majority()
    test_baseline_suricata_severity()
    test_baseline_category_rule()
    test_save_metrics_csv()
    test_save_run_summary()
    test_save_config_summary()
    print("\nSemua test Fase 5 lolos!")