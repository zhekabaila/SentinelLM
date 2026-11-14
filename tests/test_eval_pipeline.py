"""Test pipeline evaluasi berbasis database dan artefak laporan."""

from __future__ import annotations

import json
from datetime import timedelta

from helpers import BASE_TS, FakeLLM, add_group, add_label, add_run, add_triage, iso
from soc_assistant.db import repo
from soc_assistant.eval import evaluate_run, evaluate_split
from soc_assistant.eval.baselines import evaluate_baselines, write_baselines_csv
from soc_assistant.eval.report import write_run_artifacts
from soc_assistant.eval.run import evaluate_existing, run_evaluation


def seed_eval_rows(conn):
    run_id = add_run(conn)
    rows = [
        ("high", "high", "web_sqli", "true_positive", 1),
        ("high", "medium", "web_sqli", "true_positive", 1),
        ("low", "high", "benign", "true_positive", 0),
    ]
    for index, (gt, pred, attack_type, verdict, is_attack) in enumerate(rows):
        group_id = add_group(
            conn,
            group_key=f"g{index}",
            first_ts=iso(BASE_TS + timedelta(minutes=index)),
            signature_id=100 + index,
        )
        add_label(
            conn,
            group_id,
            gt_severity=gt,
            gt_attack_type=attack_type,
            gt_is_attack=is_attack,
            split="test",
        )
        add_triage(
            conn,
            group_id,
            run_id,
            severity=pred,
            verdict=verdict,
            attack_category=attack_type,
        )
    return run_id


def test_evaluate_run_metrics(conn):
    run_id = seed_eval_rows(conn)
    metrics = evaluate_run(conn, run_id)
    assert metrics["n"] == 3
    assert metrics["t1"]["tp"] == 1
    assert metrics["t1"]["fn"] == 1
    assert metrics["t1"]["fp"] == 1
    assert metrics["t1"]["f1"] == 0.5
    assert metrics["operational"]["valid_json_rate"] == 100.0


def test_evaluate_split_uses_latest_triage(conn):
    run_id = seed_eval_rows(conn)
    group_id = conn.execute("SELECT id FROM alert_groups ORDER BY id LIMIT 1").fetchone()[0]
    newer_run = add_run(conn, name="newer")
    add_triage(conn, group_id, newer_run, severity="low", verdict="false_positive")
    metrics = evaluate_split(conn, "test")
    assert metrics["n"] == 3
    # Grup pertama sekarang diprediksi low, sehingga TP turun.
    assert metrics["t1"]["tp"] == 0


def test_list_run_errors(conn):
    run_id = seed_eval_rows(conn)
    errors = repo.list_run_errors(conn, run_id)
    types = {error["error_type"] for error in errors}
    assert types == {"FP", "FN"}
    assert len(errors) == 2


def test_report_artifacts_written(conn, tmp_path):
    run_id = seed_eval_rows(conn)
    metrics = evaluate_run(conn, run_id)
    errors = repo.list_run_errors(conn, run_id)
    paths = write_run_artifacts(
        run_name="unit-test",
        run_id=run_id,
        metrics=metrics,
        errors=errors,
        config={
            "split": "test",
            "model": "test-model",
            "prompt_version": "v1",
            "enrichment": "on",
        },
        out_dir=tmp_path,
    )
    for key, path in paths.items():
        assert path.exists(), key
    report = paths["report_md"].read_text(encoding="utf-8")
    assert "0.5000" in report
    assert "False positive" in report
    assert "False negative" in report
    assert json.loads(paths["config_json"].read_text(encoding="utf-8"))["run_id"] == run_id


def test_baselines(conn, tmp_path):
    for index in range(6):
        group_id = add_group(
            conn,
            group_key=f"b{index}",
            first_ts=iso(BASE_TS + timedelta(minutes=index)),
            signature_id=200 + index,
            category="web_sqli" if index % 2 else "benign",
            source_severity=1 if index % 2 else 3,
        )
        add_label(
            conn,
            group_id,
            gt_severity="high" if index % 2 else "info",
            gt_attack_type="web_sqli" if index % 2 else "benign",
            split="test",
        )
    results = evaluate_baselines(conn, "test")
    assert set(results) == {"B0_majority", "B1_suricata_severity", "B2_category_rule"}
    path = write_baselines_csv(results, "test", tmp_path / "baselines.csv")
    assert path.exists()
    assert "B1_suricata_severity" in path.read_text(encoding="utf-8")


def test_run_evaluation_with_fake_client(conn, tmp_path):
    from helpers import make_event
    from soc_assistant.grouping import persist_groups
    from soc_assistant.ingest import ingest_events

    ingest_events(conn, [make_event(flow_id=1)])
    persist_groups(conn)
    group_id = int(conn.execute("SELECT id FROM alert_groups").fetchone()[0])
    add_label(conn, group_id, gt_severity="high", gt_attack_type="web_sqli", split="test")

    output = run_evaluation(
        split="test",
        name="fake-run",
        client=FakeLLM(),
        out_dir=tmp_path,
    )
    assert output["metrics"]["n"] == 1
    assert output["metrics"]["t1"]["tp"] == 1
    assert output["paths"]["report_md"].endswith("report_fake-run.md")

    again = evaluate_existing(output["run_id"], out_dir=tmp_path)
    assert again["metrics"]["n"] == 1


def test_run_evaluation_requires_labels(conn, tmp_path):
    import pytest

    with pytest.raises(ValueError):
        run_evaluation(split="test", client=FakeLLM(), out_dir=tmp_path)
