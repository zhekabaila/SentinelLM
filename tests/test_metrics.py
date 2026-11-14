"""Test fungsi metrik murni T1-T4 dan operasional."""

from __future__ import annotations

from soc_assistant.eval.metrics import (
    bootstrap_f1_ci,
    compute_binary_metrics,
    compute_category_metrics,
    compute_eval_metrics,
    compute_multi_class_metrics,
    compute_operational_metrics,
    flatten_metrics,
)


def test_binary_metrics_known_values():
    metrics = compute_binary_metrics(
        ["high", "critical", "low", "medium", "high"],
        ["high", "medium", "low", "high", "low"],
    )
    assert metrics["tp"] == 1
    assert metrics["fp"] == 1
    assert metrics["fn"] == 2
    assert metrics["tn"] == 1
    assert metrics["precision"] == 0.5
    assert metrics["recall"] == 0.3333
    assert metrics["f1"] == 0.4
    assert metrics["accuracy"] == 0.4


def test_binary_metrics_invalid_prediction_counts_as_negative():
    metrics = compute_binary_metrics(["high"], [None])
    assert metrics["fn"] == 1
    assert metrics["recall"] == 0.0


def test_multi_class_metrics_and_invalid_bucket():
    metrics = compute_multi_class_metrics(
        ["high", "low", "medium"], ["high", "low", None]
    )
    assert metrics["accuracy"] == 0.6667
    assert "invalid" in metrics["confusion_labels"]
    invalid_index = metrics["confusion_labels"].index("invalid")
    medium_index = metrics["confusion_labels"].index("medium")
    assert metrics["confusion_matrix"][medium_index][invalid_index] == 1
    assert 0.0 <= metrics["macro_f1"] <= 1.0
    assert 0.0 <= metrics["within_one_accuracy"] <= 1.0


def test_category_metrics():
    metrics = compute_category_metrics(
        ["web_sqli", "web_xss", "benign"], ["web_sqli", "brute_force", "benign"]
    )
    assert metrics["accuracy"] == 0.6667
    assert metrics["n"] == 3


def test_operational_metrics():
    rows = [
        {"valid_json": 1, "latency_ms": 100, "attempts": 1, "inconsistent": 0},
        {"valid_json": 0, "latency_ms": 300, "attempts": 3, "inconsistent": 1},
        {"valid_json": 1, "latency_ms": 200, "attempts": 1, "inconsistent": 0},
    ]
    metrics = compute_operational_metrics(rows)
    assert metrics["valid_json_rate"] == 66.67
    assert metrics["avg_latency_ms"] == 200.0
    assert metrics["median_latency_ms"] == 200.0
    assert metrics["avg_attempts"] == 1.67
    assert metrics["inconsistency_rate"] == 33.33


def test_eval_metrics_structure_and_t3_variants():
    rows = [
        {
            "gt_severity": "high",
            "severity": "high",
            "gt_is_attack": 1,
            "verdict": "true_positive",
            "gt_attack_type": "web_sqli",
            "attack_category": "web_sqli",
            "valid_json": 1,
            "latency_ms": 100,
        },
        {
            "gt_severity": "medium",
            "severity": "low",
            "gt_is_attack": 1,
            "verdict": "uncertain",
            "gt_attack_type": "brute_force",
            "attack_category": "brute_force",
            "valid_json": 1,
            "latency_ms": 200,
        },
        {
            "gt_severity": "info",
            "severity": "high",
            "gt_is_attack": 0,
            "verdict": "true_positive",
            "gt_attack_type": "benign",
            "attack_category": "web_sqli",
            "valid_json": 1,
            "latency_ms": 150,
        },
    ]
    metrics = compute_eval_metrics(rows)
    assert metrics["n"] == 3
    assert metrics["t1"]["tp"] == 1
    assert metrics["t1"]["fp"] == 1
    assert metrics["t1"]["fn"] == 0
    assert metrics["t3"]["uncertain_as_negative"]["n"] == 3
    assert metrics["t3"]["uncertain_excluded"]["n"] == 2
    assert metrics["t3"]["uncertain_as_negative"]["uncertain_count"] == 1
    assert metrics["t3"]["uncertain_as_negative"]["uncertain_pct"] == 33.33
    assert metrics["t3"]["uncertain_as_negative"]["tp"] == 1
    assert metrics["t3"]["uncertain_as_negative"]["fp"] == 1
    assert metrics["t3"]["uncertain_as_negative"]["fn"] == 1
    flat = flatten_metrics(metrics)
    assert flat["n"] == 3
    assert flat["precision"] == 0.5
    assert "median_latency_ms" in flat


def test_bootstrap_ci_perfect_prediction():
    result = bootstrap_f1_ci(["high", "low", "critical"], ["high", "low", "critical"], n_boot=50)
    assert result["point"] == 1.0
    assert result["low"] == 1.0
    assert result["high"] == 1.0
