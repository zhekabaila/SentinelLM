"""Evaluation module - Menghitung metrik evaluasi untuk hasil triase."""

import json
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

import numpy as np
from sklearn.metrics import precision_recall_fscore_support, confusion_matrix

from soc_assistant.config import settings


def compute_metrics(triage_results: List[dict], labels: List[dict], split: str) -> dict:
    """
    Hitung metrik evaluasi (precision, recall, F1) untuk hasil triase.

    Args:
        triage_results: List of triage result dicts dari database
        labels: List of label dicts dari database
        split: 'dev' atau 'test'

    Returns:
        Dict berisi metrik evaluasi
    """
    # Build lookup maps
    # Group triage results by group_id
    triage_by_group = {}
    for result in triage_results:
        group_id = result.get("group_id")
        if group_id is not None:
            triage_by_group[group_id] = result

    # Group labels by group_id
    labels_by_group = {}
    for label in labels:
        group_id = label.get("group_id")
        if group_id is not None:
            labels_by_group[group_id] = label

    # Hitung metrik eskalasi biner (T1)
    # Positif = severity ∈ {high, critical}
    y_true_binary = []
    y_pred_binary = []
    y_true_multi = []
    y_pred_multi = []

    fp_count = 0  # False positive: prediksi positif tapi ground truth negatif
    fn_count = 0  # False negative: prediksi negatif tapi ground truth positif
    tp_count = 0  # True positive
    tn_count = 0  # True negative
    uncertain_count = 0  # uncertain predictions

    # Multi-class severity metrics
    severity_classes = ["info", "low", "medium", "high", "critical"]
    severity_true_counts = defaultdict(int)
    severity_pred_counts = defaultdict(int)
    severity_correct = defaultdict(int)

    # Verdict metrics
    verdict_true_pos = 0  # verdict=true_positive AND gt_is_attack=1
    verdict_false_pos = 0  # verdict=true_positive AND gt_is_attack=0
    verdict_uncertain = 0  # verdict=uncertain
    verdict_total = 0

    # Attack category metrics
    category_true_counts = defaultdict(int)
    category_pred_counts = defaultdict(int)
    category_correct = defaultdict(int)

    for group_id, label in labels_by_group.items():
        gt_is_attack = label.get("gt_is_attack", 0)
        gt_severity = label.get("gt_severity", "info")
        gt_attack_type = label.get("gt_attack_type", "")

        triage_result = triage_by_group.get(group_id)

        if triage_result is None:
            # No triage result for this group - count as FN for binary, negatif for multi
            y_true_binary.append(1 if gt_is_attack == 1 else 0)
            y_pred_binary.append(0)  # Count as negative
            y_true_multi.append(gt_severity)
            y_pred_multi.append("info")  # Count as info
            fn_count += 1 if gt_is_attack == 1 else 0
            continue

        verdict = triage_result.get("verdict", "")
        severity = triage_result.get("severity", "info")
        attack_category = triage_result.get("attack_category", "")

        verdict_total += 1

        # T1: Eskalasi biner
        true_positive_bin = gt_is_attack == 1
        pred_positive_bin = severity in ("high", "critical")

        if true_positive_bin and pred_positive_bin:
            tp_count += 1
        elif true_positive_bin and not pred_positive_bin:
            fn_count += 1
        elif not true_positive_bin and pred_positive_bin:
            fp_count += 1
        else:
            tn_count += 1

        # T1: Track uncertain
        if verdict == "uncertain":
            uncertain_count += 1

        # T1: Verdict details
        if verdict == "true_positive" and gt_is_attack == 1:
            verdict_true_pos += 1
        elif verdict == "true_positive" and gt_is_attack == 0:
            verdict_false_pos += 1

        # T2: Multi-class severity
        if gt_severity in severity_classes:
            severity_true_counts[gt_severity] += 1
        if severity in severity_classes:
            severity_pred_counts[severity] += 1
        if gt_severity == severity:
            severity_correct[gt_severity] += 1

        # T3: Verdict details
        if verdict == "true_positive":
            if gt_is_attack == 1:
                verdict_true_pos += 1
            elif gt_is_attack == 0:
                verdict_false_pos += 1

        # T4: Attack category
        if gt_attack_type:
            category_true_counts[gt_attack_type] += 1
        if attack_category:
            category_pred_counts[attack_category] += 1
        if gt_attack_type == attack_category:
            category_correct[gt_attack_type] += 1

    # Hitung precision, recall, F1 untuk binary classification
    if tp_count + fp_count > 0:
        precision_binary = tp_count / (tp_count + fp_count)
    else:
        precision_binary = 0.0

    if tp_count + fn_count > 0:
        recall_binary = tp_count / (tp_count + fn_count)
    else:
        recall_binary = 0.0

    if precision_binary + recall_binary > 0:
        f1_binary = 2 * precision_binary * recall_binary / (precision_binary + recall_binary)
    else:
        f1_binary = 0.0

    # Hitung macro-F1 untuk multi-class severity
    f1_per_class = {}
    all_classes = list(severity_true_counts.keys()) + list(severity_pred_counts.keys())
    all_classes = list(set(all_classes))

    for cls in all_classes:
        true_pos_for_class = severity_correct.get(cls, 0)
        false_pos_for_class = severity_pred_counts.get(cls, 0) - severity_correct.get(cls, 0)
        false_neg_for_class = severity_true_counts.get(cls, 0) - severity_correct.get(cls, 0)

        if precision := (true_pos_for_class / (true_pos_for_class + false_pos_for_class)) if (true_pos_for_class + false_pos_for_class) > 0 else 0.0:
            pass
        else:
            precision = 0.0

        if recall := (true_pos_for_class / (true_pos_for_class + false_neg_for_class)) if (true_pos_for_class + false_neg_for_class) > 0 else 0.0:
            pass
        else:
            recall = 0.0

        if f1 := (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0:
            f1_per_class[cls] = round(f1, 4)
        else:
            f1_per_class[cls] = 0.0

    # Hitung macro-F1
    if f1_per_class:
        macro_f1 = round(sum(f1_per_class.values()) / len(f1_per_class), 4)
    else:
        macro_f1 = 0.0

    # Hitung confusion matrix untuk multi-class
    cm = confusion_matrix(
        [severity_true_counts.get(c, "info") for c in y_true_multi],
        [y_pred_multi] if y_pred_multi else ["info"],
        labels=severity_classes,
    ) if y_true_multi else np.zeros((5, 5))

    # Hitung valid_json_rate
    total_results = len(triage_results)
    valid_json_count = sum(1 for r in triage_results if r.get("valid_json", 0) == 1)
    valid_json_rate = round(valid_json_count / total_results * 100, 2) if total_results > 0 else 0.0

    # Hitung rata-rata latensi
    latencies = [r.get("latency_ms", 0) for r in triage_results if r.get("latency_ms") is not None]
    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

    # Hitung rata-rata percobaan
    avg_attempts = round(sum(r.get("attempts", 1) for r in triage_results) / len(triage_results), 2) if triage_results else 0.0

    # Build result dict
    metrics = {
        "split": split,
        "total_groups": len(labels_by_group) if 'labels_by_group' in dir() else 0,
        "total_triage_results": total_results,
        "valid_json_rate": valid_json_rate,
        "avg_latency_ms": avg_latency,
        "avg_attempts": avg_attempts,

        # T1: Eskalasi biner
        "precision_binary": round(precision_binary, 4),
        "recall_binary": round(recall_binary, 4),
        "f1_binary": round(f1_binary, 4),
        "tp_count": tp_count,
        "fp_count": fp_count,
        "fn_count": fn_count,
        "tn_count": tn_count,
        "uncertain_count": uncertain_count,
        "verdict_true_pos": verdict_true_pos,
        "verdict_false_pos": verdict_false_pos,

        # T2: Multi-class severity
        "macro_f1": round(macro_f1, 4),
        "f1_per_class": f1_per_class,
        "severity_true_counts": dict(severity_true_counts),
        "severity_pred_counts": dict(severity_pred_counts),
        "severity_correct": dict(severity_correct),

        # T3: Verdict
        "verdict_uncertain_count": uncertain_count,

        # T4: Attack category
        "category_true_counts": dict(category_true_counts),
        "category_pred_counts": dict(category_pred_counts),
        "category_correct": dict(category_correct),
    }

    return metrics


def evaluate_split(triage_results_path: str, labels_path: str, split: str) -> dict:
    """
    Evaluasi satu split (dev/test).

    Args:
        triage_results_path: Path ke file JSON hasil triase
        labels_path: Path ke file JSON label
        split: 'dev' atau 'test'

    Returns:
        Dict metrik evaluasi
    """
    # Load data dari file
    try:
        with open(triage_results_path, "r") as f:
            triage_results = json.load(f)
        with open(labels_path, "r") as f:
            labels = json.load(f)
    except FileNotFoundError:
        # Return empty metrics if files don't exist
        return {
            "split": split,
            "total_groups": 0,
            "total_triage_results": 0,
            "valid_json_rate": 0.0,
            "avg_latency_ms": 0.0,
            "avg_attempts": 0.0,
            "precision_binary": 0.0,
            "recall_binary": 0.0,
            "f1_binary": 0.0,
            "macro_f1": 0.0,
        }

    return compute_metrics(triage_results, labels, split)