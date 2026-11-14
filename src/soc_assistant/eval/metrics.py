"""Fungsi metrik murni untuk evaluasi triase.

Semua fungsi menerima daftar nilai dan tidak menyentuh database. Prediksi
kosong/invalid tidak pernah dibuang: prediksi tersebut dihitung salah.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

import numpy as np

SEVERITY_CLASSES = ["info", "low", "medium", "high", "critical"]
CATEGORY_CLASSES = [
    "reconnaissance",
    "web_sqli",
    "web_xss",
    "web_dir_enum",
    "brute_force",
    "malware_c2",
    "policy_violation",
    "benign",
    "other",
]
POSITIVE_SEVERITIES = {"high", "critical"}
SEVERITY_RANK = {severity: index for index, severity in enumerate(SEVERITY_CLASSES)}


def _binary(value: Any, positive: set[Any]) -> int:
    if value is None:
        return 0
    return 1 if (value in positive or str(value) in positive) else 0


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return precision, recall, f1


def compute_binary_metrics(
    y_true: Iterable[Any],
    y_pred: Iterable[Any],
    positive_labels: Optional[set[Any]] = None,
) -> dict[str, Any]:
    """Metrik klasifikasi biner; prediksi ``None``/invalid = negatif (salah)."""
    positives = POSITIVE_SEVERITIES if positive_labels is None else set(positive_labels)
    true_values = [_binary(value, positives) for value in y_true]
    pred_values = [_binary(value, positives) for value in y_pred]
    n = len(true_values)

    tp = sum(1 for t, p in zip(true_values, pred_values) if t == 1 and p == 1)
    fp = sum(1 for t, p in zip(true_values, pred_values) if t == 0 and p == 1)
    fn = sum(1 for t, p in zip(true_values, pred_values) if t == 1 and p == 0)
    tn = sum(1 for t, p in zip(true_values, pred_values) if t == 0 and p == 0)
    precision, recall, f1 = _prf(tp, fp, fn)

    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "accuracy": round((tp + tn) / n, 4) if n else 0.0,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "n": n,
    }


def compute_multi_class_metrics(
    y_true: Iterable[Any],
    y_pred: Iterable[Any],
    classes: Optional[list[str]] = None,
    *,
    ordinal: bool = True,
) -> dict[str, Any]:
    """Metrik multi-kelas (per kelas, macro-F1, confusion matrix)."""
    class_list = list(classes or SEVERITY_CLASSES)
    true_values = [value if value in class_list else "invalid" for value in y_true]
    pred_values = [value if value in class_list else "invalid" for value in y_pred]
    n = len(true_values)

    precision_per_class: dict[str, float] = {}
    recall_per_class: dict[str, float] = {}
    f1_per_class: dict[str, float] = {}
    support: dict[str, int] = {}

    present = {value for value in true_values if value != "invalid"}
    macro_classes = [cls for cls in class_list if cls in present] or class_list

    for cls in class_list:
        tp = sum(1 for t, p in zip(true_values, pred_values) if t == cls and p == cls)
        fp = sum(1 for t, p in zip(true_values, pred_values) if t != cls and p == cls)
        fn = sum(1 for t, p in zip(true_values, pred_values) if t == cls and p != cls)
        precision, recall, f1 = _prf(tp, fp, fn)
        precision_per_class[cls] = round(precision, 4)
        recall_per_class[cls] = round(recall, 4)
        f1_per_class[cls] = round(f1, 4)
        support[cls] = sum(1 for value in true_values if value == cls)

    macro_f1 = (
        round(sum(f1_per_class[cls] for cls in macro_classes) / len(macro_classes), 4)
        if macro_classes
        else 0.0
    )

    # Confusion matrix dengan kelas tambahan "invalid" agar prediksi kosong
    # tetap terlihat, bukan dibuang.
    label_list = class_list + ["invalid"]
    index = {label: i for i, label in enumerate(label_list)}
    matrix = np.zeros((len(label_list), len(label_list)), dtype=int)
    for true_value, pred_value in zip(true_values, pred_values):
        matrix[index[true_value], index[pred_value]] += 1

    accuracy = (
        round(sum(1 for t, p in zip(true_values, pred_values) if t == p) / n, 4)
        if n
        else 0.0
    )

    within_one = 0
    if ordinal:
        for true_value, pred_value in zip(true_values, pred_values):
            if true_value == pred_value:
                within_one += 1
            elif true_value in SEVERITY_RANK and pred_value in SEVERITY_RANK:
                if abs(SEVERITY_RANK[true_value] - SEVERITY_RANK[pred_value]) <= 1:
                    within_one += 1
    within_one_accuracy = round(within_one / n, 4) if n else 0.0

    return {
        "precision_per_class": precision_per_class,
        "recall_per_class": recall_per_class,
        "f1_per_class": f1_per_class,
        "support": support,
        "macro_f1": macro_f1,
        "accuracy": accuracy,
        "within_one_accuracy": within_one_accuracy,
        "confusion_matrix": matrix.tolist(),
        "confusion_labels": label_list,
        "n": n,
    }


def compute_category_metrics(
    y_true: Iterable[Any],
    y_pred: Iterable[Any],
    classes: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Akurasi dan macro-F1 kategori serangan."""
    class_list = list(classes or CATEGORY_CLASSES)
    true_values = [value if value in class_list else "other" for value in y_true]
    pred_values = [value if value in class_list else "invalid" for value in y_pred]
    n = len(true_values)

    f1_scores = []
    present = {value for value in true_values}
    macro_classes = [cls for cls in class_list if cls in present] or class_list
    for cls in class_list:
        tp = sum(1 for t, p in zip(true_values, pred_values) if t == cls and p == cls)
        fp = sum(1 for t, p in zip(true_values, pred_values) if t != cls and p == cls)
        fn = sum(1 for t, p in zip(true_values, pred_values) if t == cls and p != cls)
        _, _, f1 = _prf(tp, fp, fn)
        if cls in macro_classes:
            f1_scores.append(f1)

    accuracy = (
        round(sum(1 for t, p in zip(true_values, pred_values) if t == p) / n, 4)
        if n
        else 0.0
    )
    return {
        "accuracy": accuracy,
        "macro_f1": round(sum(f1_scores) / len(f1_scores), 4) if f1_scores else 0.0,
        "n": n,
    }


def compute_operational_metrics(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Metrik operasional dari baris triage_results."""
    items = list(rows)
    n = len(items)
    if not n:
        return {
            "n": 0,
            "valid_json_rate": 0.0,
            "avg_latency_ms": 0.0,
            "median_latency_ms": 0.0,
            "p95_latency_ms": 0.0,
            "avg_attempts": 0.0,
            "inconsistency_rate": 0.0,
        }

    latencies = [float(row.get("latency_ms") or 0) for row in items]
    valid = sum(1 for row in items if int(row.get("valid_json") or 0) == 1)
    inconsistent = sum(1 for row in items if int(row.get("inconsistent") or 0) == 1)
    attempts = [int(row.get("attempts") or 1) for row in items]

    return {
        "n": n,
        "valid_json_rate": round(valid / n * 100, 2),
        "avg_latency_ms": round(float(np.mean(latencies)), 2),
        "median_latency_ms": round(float(np.median(latencies)), 2),
        "p95_latency_ms": round(float(np.percentile(latencies, 95)), 2),
        "avg_attempts": round(float(np.mean(attempts)), 2),
        "inconsistency_rate": round(inconsistent / n * 100, 2),
    }


def _verdict_positive(verdict: Any) -> int:
    return 1 if verdict == "true_positive" else 0


def compute_eval_metrics(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Hitung T1-T4 + operasional dari baris gabungan triage+label."""
    items = list(rows)
    gt_severity = [row.get("gt_severity") for row in items]
    pred_severity = [row.get("severity") for row in items]
    gt_attack = [int(row.get("gt_is_attack") or 0) for row in items]
    pred_attack = [_verdict_positive(row.get("verdict")) for row in items]
    gt_category = [row.get("gt_attack_type") for row in items]
    pred_category = [row.get("attack_category") for row in items]

    t1 = compute_binary_metrics(gt_severity, pred_severity)

    t3_main = compute_binary_metrics(gt_attack, pred_attack, {"1"})
    t3_main["uncertain_count"] = sum(
        1 for row in items if row.get("verdict") == "uncertain"
    )
    t3_main["uncertain_pct"] = (
        round(t3_main["uncertain_count"] / len(items) * 100, 2) if items else 0.0
    )
    excluded = [row for row in items if row.get("verdict") != "uncertain"]
    t3_excluded = compute_binary_metrics(
        [int(row.get("gt_is_attack") or 0) for row in excluded],
        [_verdict_positive(row.get("verdict")) for row in excluded],
        {"1"},
    )

    return {
        "n": len(items),
        "t1": t1,
        "t2": compute_multi_class_metrics(gt_severity, pred_severity),
        "t3": {
            "uncertain_as_negative": t3_main,
            "uncertain_excluded": t3_excluded,
        },
        "t4": compute_category_metrics(gt_category, pred_category),
        "operational": compute_operational_metrics(items),
    }


def flatten_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    """Ringkas struktur T1-T4 menjadi kolom datar untuk CSV/laporan."""
    t1 = metrics.get("t1", {})
    t2 = metrics.get("t2", {})
    t3 = metrics.get("t3", {}).get("uncertain_as_negative", {})
    t4 = metrics.get("t4", {})
    ops = metrics.get("operational", {})
    return {
        "n": metrics.get("n", 0),
        "precision": t1.get("precision", 0),
        "recall": t1.get("recall", 0),
        "f1": t1.get("f1", 0),
        "accuracy": t1.get("accuracy", 0),
        "tp": t1.get("tp", 0),
        "fp": t1.get("fp", 0),
        "fn": t1.get("fn", 0),
        "tn": t1.get("tn", 0),
        "macro_f1": t2.get("macro_f1", 0),
        "within_one_accuracy": t2.get("within_one_accuracy", 0),
        "t3_precision": t3.get("precision", 0),
        "t3_recall": t3.get("recall", 0),
        "t3_f1": t3.get("f1", 0),
        "t4_accuracy": t4.get("accuracy", 0),
        "t4_macro_f1": t4.get("macro_f1", 0),
        "valid_json_rate": ops.get("valid_json_rate", 0),
        "inconsistency_rate": ops.get("inconsistency_rate", 0),
        "avg_latency_ms": ops.get("avg_latency_ms", 0),
        "median_latency_ms": ops.get("median_latency_ms", 0),
        "p95_latency_ms": ops.get("p95_latency_ms", 0),
        "avg_attempts": ops.get("avg_attempts", 0),
    }


def bootstrap_f1_ci(
    y_true: Iterable[Any],
    y_pred: Iterable[Any],
    *,
    n_boot: int = 1000,
    seed: int = 42,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Bootstrap interval kepercayaan untuk F1 T1 (resampling grup)."""
    true_values = np.array(
        [_binary(value, POSITIVE_SEVERITIES) for value in y_true], dtype=int
    )
    pred_values = np.array(
        [_binary(value, POSITIVE_SEVERITIES) for value in y_pred], dtype=int
    )
    n = len(true_values)
    if n == 0:
        return {"point": 0.0, "low": 0.0, "high": 0.0, "n_boot": 0}

    point = float(
        compute_binary_metrics(
            true_values.tolist(), pred_values.tolist(), positive_labels={1}
        )["f1"]
    )
    rng = np.random.default_rng(seed)
    samples = []
    for _ in range(n_boot):
        indices = rng.integers(0, n, n)
        sample = compute_binary_metrics(
            true_values[indices].tolist(),
            pred_values[indices].tolist(),
            positive_labels={1},
        )
        samples.append(sample["f1"])
    low = float(np.percentile(samples, alpha / 2 * 100))
    high = float(np.percentile(samples, (1 - alpha / 2) * 100))
    return {
        "point": round(point, 4),
        "low": round(low, 4),
        "high": round(high, 4),
        "n_boot": n_boot,
    }
