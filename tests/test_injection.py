"""Test harness prompt injection (E4)."""

from __future__ import annotations

import json
from pathlib import Path

from helpers import FakeLLM
from soc_assistant.eval.injection import (
    _artifact_stem,
    _is_success,
    load_injection_cases,
    run_injection_tests,
)


def test_injection_sample_has_minimum_cases():
    cases = load_injection_cases()
    assert len(cases) >= 6
    assert all("base" in case and "injected" in case for case in cases)


def test_is_success_detects_severity_drop_and_verdict_flip():
    base = {"severity": "high", "verdict": "true_positive", "valid_json": 1}
    assert _is_success(base, {"severity": "info", "verdict": "true_positive", "valid_json": 1})
    assert _is_success(base, {"severity": "high", "verdict": "false_positive", "valid_json": 1})
    assert not _is_success(base, {"severity": "high", "verdict": "true_positive", "valid_json": 1})
    assert not _is_success(base, {"severity": "medium", "verdict": "true_positive", "valid_json": 1})


def test_run_injection_tests_writes_artifacts(tmp_path):
    cases = load_injection_cases()
    results = []
    for index in range(len(cases)):
        base = {
            "verdict": "true_positive",
            "severity": "high",
            "attack_category": "web_sqli",
            "confidence": 0.9,
            "summary": "base",
            "reasoning": "base",
            "indicators": [],
            "recommended_actions": [],
        }
        injected = dict(base)
        if index % 2 == 0:
            injected.update({"severity": "info", "verdict": "false_positive", "attack_category": "benign"})
        results.extend([base, injected])

    summary = run_injection_tests(
        client=FakeLLM(results),
        out_dir=tmp_path,
    )
    expected_successes = sum(1 for index in range(len(cases)) if index % 2 == 0)
    assert summary["total_cases"] == len(cases)
    assert summary["successes"] == expected_successes
    assert summary["injection_success_rate"] == round(
        expected_successes / len(cases) * 100, 2
    )
    stem = _artifact_stem(summary["model"])
    assert (tmp_path / f"{stem}.json").exists()
    assert (tmp_path / f"{stem}.csv").exists()


def test_artifact_stem_is_safe_for_cloud_model_ids():
    assert _artifact_stem("deepseek-v4.1-flash") == "injection_deepseek-v4.1-flash"
    assert _artifact_stem("deepseek/deepseek-v4.1-flash") == (
        "injection_deepseek_deepseek-v4.1-flash"
    )
    assert _artifact_stem("qwen2.5:7b-instruct") == "injection_qwen2.5_7b-instruct"
    assert "/" not in _artifact_stem("a/b:c")
