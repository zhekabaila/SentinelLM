"""Modul evaluasi: adapter database di atas fungsi metrik murni."""

from __future__ import annotations

import json
from typing import Any

from soc_assistant.db import repo
from soc_assistant.eval.metrics import (  # re-export
    CATEGORY_CLASSES,
    POSITIVE_SEVERITIES,
    SEVERITY_CLASSES,
    bootstrap_f1_ci,
    compute_binary_metrics,
    compute_category_metrics,
    compute_eval_metrics,
    compute_multi_class_metrics,
    compute_operational_metrics,
    flatten_metrics,
)

__all__ = [
    "CATEGORY_CLASSES",
    "POSITIVE_SEVERITIES",
    "SEVERITY_CLASSES",
    "bootstrap_f1_ci",
    "compute_binary_metrics",
    "compute_category_metrics",
    "compute_eval_metrics",
    "compute_multi_class_metrics",
    "compute_operational_metrics",
    "compute_metrics",
    "evaluate_run",
    "evaluate_split",
    "flatten_metrics",
]


def evaluate_run(conn, run_id: int) -> dict[str, Any]:
    """Hitung metrik untuk satu ``eval_runs.id`` dari database."""
    rows = repo.triage_rows_for_run(conn, run_id)
    metrics = compute_eval_metrics(rows)
    metrics["f1_ci"] = bootstrap_f1_ci(
        [row.get("gt_severity") for row in rows],
        [row.get("severity") for row in rows],
    )
    return metrics


def evaluate_split(conn, split: str) -> dict[str, Any]:
    """Hitung metrik dari hasil triase terbaru untuk grup pada satu split."""
    rows = [
        dict(row)
        for row in conn.execute(
            """SELECT t.*, l.gt_is_attack, l.gt_attack_type, l.gt_severity
               FROM labels l
               LEFT JOIN triage_results t ON t.id = (
                   SELECT id FROM triage_results
                   WHERE group_id = l.group_id ORDER BY id DESC LIMIT 1
               )
               WHERE l.split = ?""",
            (split,),
        ).fetchall()
    ]
    return compute_eval_metrics(rows)


def compute_metrics(
    triage_results: list[dict[str, Any]],
    labels: list[dict[str, Any]],
    split: str = "dev",
) -> dict[str, Any]:
    """Adapter lama: gabungkan daftar triage dan label berdasarkan group_id."""
    labels_by_group = {
        int(label["group_id"]): label
        for label in labels
        if label.get("group_id") is not None
    }
    triage_by_group = {
        int(item["group_id"]): item
        for item in triage_results
        if item.get("group_id") is not None
    }
    rows = []
    for group_id, label in labels_by_group.items():
        triage = triage_by_group.get(group_id, {})
        rows.append(
            {
                **triage,
                "group_id": group_id,
                "gt_is_attack": label.get("gt_is_attack", 0),
                "gt_attack_type": label.get("gt_attack_type", ""),
                "gt_severity": label.get("gt_severity", "info"),
            }
        )
    metrics = compute_eval_metrics(rows)
    metrics["split"] = split
    return metrics
