"""Baseline B0/B1/B2 dan CLI-nya."""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path
from typing import Any, Optional

from soc_assistant.config import PROJECT_ROOT
from soc_assistant.db import repo
from soc_assistant.db.schema import get_connection, init_db
from soc_assistant.eval.metrics import compute_eval_metrics, flatten_metrics

SURICATA_SEVERITY_MAP = {1: "high", 2: "medium", 3: "low"}
CATEGORY_SEVERITY_MAP = {
    # Nama kategori EVE Suricata (hasil classification.config).
    "Web Application Attack": "high",
    "Attempted Information Leak": "low",
    "Attempted User Privilege Gain": "medium",
    "Successful User Privilege Gain": "high",
    "Trojan Activity": "critical",
    "Not Suspicious Traffic": "info",
    "Unknown Traffic": "info",
    # Nama klasifikasi ringkas (kompatibilitas sample lama).
    "attempted-recon": "low",
    "attempted-user": "medium",
    "trojan-activity": "critical",
    "not-suspicious": "info",
    "web-application-attack": "high",
    # Nama attack_type internal.
    "reconnaissance": "low",
    "web_sqli": "high",
    "web_xss": "medium",
    "web_dir_enum": "low",
    "brute_force": "medium",
    "malware_c2": "critical",
    "policy_violation": "low",
    "benign": "info",
    "other": "low",
}


def baseline_majority(y_true: list[Any]) -> list[Any]:
    """B0: prediksi kelas terbanyak."""
    if not y_true:
        return []
    if all(isinstance(value, (int, float)) and value in (0, 1) for value in y_true):
        majority = 1 if sum(y_true) >= len(y_true) / 2 else 0
        return [majority] * len(y_true)
    return [Counter(y_true).most_common(1)[0][0]] * len(y_true)


def baseline_suricata_severity(
    source_severities: list[Any],
    mapping: Optional[dict[int, str]] = None,
) -> list[str]:
    """B1: peta severity Suricata (1/2/3) ke severity model."""
    table = SURICATA_SEVERITY_MAP if mapping is None else mapping
    result = []
    for value in source_severities:
        try:
            result.append(table.get(int(value), "info"))
        except (TypeError, ValueError):
            result.append("info")
    return result


def baseline_category_rule(
    categories: list[Any], mapping: Optional[dict[str, str]] = None
) -> list[str]:
    """B2: peta kategori Suricata ke severity dengan tabel statis."""
    table = CATEGORY_SEVERITY_MAP if mapping is None else mapping
    return [table.get(str(value), "info") for value in categories]


def _rows_with_predictions(
    rows: list[dict[str, Any]], severities: list[str]
) -> list[dict[str, Any]]:
    result = []
    for row, severity in zip(rows, severities):
        result.append(
            {
                **row,
                "severity": severity,
                "verdict": (
                    "true_positive"
                    if severity in {"high", "critical"}
                    else "false_positive"
                ),
                "attack_category": "benign"
                if severity in {"info", "low"}
                else row.get("gt_attack_type"),
                "valid_json": 1,
                "attempts": 1,
                "latency_ms": 0,
                "inconsistent": 0,
            }
        )
    return result


def evaluate_baselines(conn, split: str = "test") -> dict[str, dict[str, Any]]:
    """Hitung B0/B1/B2 pada split tertentu."""
    rows = repo.groups_for_split(conn, split)
    if not rows:
        return {}

    dev_severity = [
        row["gt_severity"] for row in repo.groups_for_split(conn, "dev")
    ]
    majority_severity = (
        Counter(dev_severity).most_common(1)[0][0] if dev_severity else "info"
    )

    predictions = {
        "B0_majority": [majority_severity] * len(rows),
        "B1_suricata_severity": baseline_suricata_severity(
            [row.get("source_severity") for row in rows]
        ),
        "B2_category_rule": baseline_category_rule(
            [row.get("category") for row in rows]
        ),
    }

    results: dict[str, dict[str, Any]] = {}
    for name, severities in predictions.items():
        metrics = compute_eval_metrics(_rows_with_predictions(rows, severities))
        metrics["flat"] = flatten_metrics(metrics)
        results[name] = metrics
    return results


def write_baselines_csv(
    results: dict[str, dict[str, Any]],
    split: str,
    path: Optional[Path] = None,
) -> Path:
    target = path or PROJECT_ROOT / "reports" / f"baselines_{split}.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "method",
        "split",
        "n",
        "precision",
        "recall",
        "f1",
        "accuracy",
        "macro_f1",
        "within_one_accuracy",
        "t3_f1",
        "t4_accuracy",
    ]
    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for method, metrics in results.items():
            flat = metrics["flat"]
            writer.writerow({"method": method, "split": split, **{k: flat[k] for k in fields[2:]}})
    return target


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SOC Assistant - Baseline evaluasi")
    parser.add_argument("--split", default="test", choices=["dev", "test"])
    parser.add_argument("--db", default=None)
    args = parser.parse_args(argv)

    init_db(args.db)
    conn = get_connection(args.db)
    try:
        results = evaluate_baselines(conn, args.split)
        if not results:
            print(f"Tidak ada label pada split {args.split}.")
            return 1
        path = write_baselines_csv(results, args.split)
        for method, metrics in results.items():
            flat = metrics["flat"]
            print(
                f"{method}: P={flat['precision']:.4f} R={flat['recall']:.4f} "
                f"F1={flat['f1']:.4f} macroF1={flat['macro_f1']:.4f}"
            )
        print(f"Ditulis: {path}")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
