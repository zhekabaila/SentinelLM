"""Penulisan artefak evaluasi ke ``reports/``."""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional

import matplotlib

matplotlib.use("Agg")  # backend non-interaktif
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from soc_assistant.config import PROJECT_ROOT  # noqa: E402
from soc_assistant.eval.metrics import flatten_metrics  # noqa: E402

REPORTS_DIR = PROJECT_ROOT / "reports"

METRIC_FIELDS = [
    "run",
    "name",
    "split",
    "model",
    "prompt_version",
    "enrichment",
    "n",
    "precision",
    "recall",
    "f1",
    "f1_ci_low",
    "f1_ci_high",
    "accuracy",
    "tp",
    "fp",
    "fn",
    "tn",
    "macro_f1",
    "within_one_accuracy",
    "t3_precision",
    "t3_recall",
    "t3_f1",
    "t4_accuracy",
    "t4_macro_f1",
    "valid_json_rate",
    "inconsistency_rate",
    "avg_latency_ms",
    "median_latency_ms",
    "p95_latency_ms",
    "avg_attempts",
]


def _ensure_dir(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)


def save_metrics_csv(metrics: dict[str, Any], path: Path, **context: Any) -> Path:
    """Tulis satu baris metrik ke CSV (header dibuat sekali)."""
    _ensure_dir(path.parent)
    flat = flatten_metrics(metrics)
    ci = metrics.get("f1_ci", {})
    row = {field: "" for field in METRIC_FIELDS}
    row.update(context)
    row.update(flat)
    row["f1_ci_low"] = ci.get("low", "")
    row["f1_ci_high"] = ci.get("high", "")
    exists = path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=METRIC_FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerow({key: row.get(key, "") for key in METRIC_FIELDS})
    return path


def save_confusion_matrix(
    matrix: Iterable[Iterable[int]],
    labels: list[str],
    path: Path,
    title: str = "Confusion Matrix",
) -> Path:
    """Simpan confusion matrix sebagai PNG."""
    _ensure_dir(path.parent)
    values = np.asarray(list(matrix), dtype=int)
    if values.size == 0:
        values = np.zeros((len(labels), len(labels)), dtype=int)

    fig, ax = plt.subplots(figsize=(8, 6))
    image = ax.imshow(values, interpolation="nearest", cmap=plt.cm.Blues)
    fig.colorbar(image, ax=ax)
    ax.set_title(title)
    ticks = np.arange(len(labels))
    ax.set_xticks(ticks)
    ax.set_yticks(ticks)
    ax.set_xticklabels(labels, rotation=45, ha="right")
    ax.set_yticklabels(labels)
    threshold = values.max() / 2 if values.size else 0
    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            ax.text(
                j,
                i,
                str(values[i, j]),
                ha="center",
                va="center",
                color="white" if values[i, j] > threshold else "black",
            )
    ax.set_ylabel("Ground truth")
    ax.set_xlabel("Prediksi")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)
    return path


def save_errors_csv(errors: Iterable[dict[str, Any]], path: Path) -> Path:
    """Tulis daftar FP/FN ke CSV."""
    _ensure_dir(path.parent)
    fields = [
        "group_id",
        "signature",
        "error_type",
        "gt_severity",
        "pred_severity",
        "gt_attack_type",
        "pred_attack_type",
        "verdict",
        "confidence",
        "summary",
        "reasoning",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for error in errors:
            writer.writerow({key: error.get(key, "") for key in fields})
    return path


def save_model_comparison(row: dict[str, Any], path: Path) -> Path:
    """Tambahkan/repalce satu baris perbandingan model."""
    _ensure_dir(path.parent)
    fields = [
        "method",
        "provider",
        "model",
        "split",
        "enrichment",
        "n",
        "precision",
        "recall",
        "f1",
        "macro_f1",
        "within_one_accuracy",
        "median_latency_ms",
    ]
    rows: list[dict[str, Any]] = []
    if path.exists():
        with path.open("r", newline="", encoding="utf-8") as handle:
            rows = [
                existing
                for existing in csv.DictReader(handle)
                if existing.get("method") != row.get("method")
            ]
    rows.append({key: row.get(key, "") for key in fields})
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _metric_table(metrics: dict[str, Any]) -> str:
    t2 = metrics.get("t2", {})
    lines = [
        "| Kelas | Precision | Recall | F1 | Support |",
        "|---|---|---|---|---|",
    ]
    for cls in t2.get("confusion_labels", []):
        if cls == "invalid":
            continue
        lines.append(
            f"| {cls} | {t2['precision_per_class'].get(cls, 0):.4f} | "
            f"{t2['recall_per_class'].get(cls, 0):.4f} | "
            f"{t2['f1_per_class'].get(cls, 0):.4f} | "
            f"{t2.get('support', {}).get(cls, 0)} |"
        )
    return "\n".join(lines)


def write_run_report(
    run_name: str,
    metrics: dict[str, Any],
    errors: list[dict[str, Any]],
    config: dict[str, Any],
    path: Path,
    *,
    comparison_path: Optional[Path] = None,
) -> Path:
    """Tulis laporan markdown berdasarkan angka nyata."""
    _ensure_dir(path.parent)
    flat = flatten_metrics(metrics)
    ci = metrics.get("f1_ci", {})
    t3 = metrics.get("t3", {})
    t3_main = t3.get("uncertain_as_negative", {})
    t3_excluded = t3.get("uncertain_excluded", {})
    t4 = metrics.get("t4", {})
    ops = metrics.get("operational", {})
    fps = [error for error in errors if error.get("error_type") == "FP"]
    fns = [error for error in errors if error.get("error_type") == "FN"]

    lines = [
        f"# Laporan Evaluasi: {run_name}",
        "",
        f"- Split: `{config.get('split')}`",
        f"- Model: `{config.get('model')}`",
        f"- Prompt: `{config.get('prompt_version')}`",
        f"- Enrichment: `{config.get('enrichment')}`",
        f"- Jumlah grup: **{metrics.get('n', 0)}**",
        f"- Dibuat: {datetime.now().isoformat(timespec='seconds')}",
        "",
        "## T1 — Eskalasi biner (metrik utama)",
        "",
        "| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |",
        "|---|---|---|---|---|---|---|---|---|",
        f"| {flat['precision']:.4f} | {flat['recall']:.4f} | {flat['f1']:.4f} | "
        f"{flat['accuracy']:.4f} | [{ci.get('low', 0):.4f}, {ci.get('high', 0):.4f}] | "
        f"{flat['tp']} | {flat['fp']} | {flat['fn']} | {flat['tn']} |",
        "",
        "## T2 — Severity multi-kelas",
        "",
        f"- Macro-F1: **{flat['macro_f1']:.4f}**",
        f"- Within-one accuracy: **{flat['within_one_accuracy']:.4f}**",
        "",
        _metric_table(metrics),
        "",
        "## T3 — Verdict",
        "",
        "| Varian | Precision | Recall | F1 | N |",
        "|---|---|---|---|---|",
        f"| uncertain = negatif | {t3_main.get('precision', 0):.4f} | "
        f"{t3_main.get('recall', 0):.4f} | {t3_main.get('f1', 0):.4f} | "
        f"{t3_main.get('n', 0)} |",
        f"| uncertain dikeluarkan | {t3_excluded.get('precision', 0):.4f} | "
        f"{t3_excluded.get('recall', 0):.4f} | {t3_excluded.get('f1', 0):.4f} | "
        f"{t3_excluded.get('n', 0)} |",
        "",
        f"- Jumlah uncertain: **{t3_main.get('uncertain_count', 0)}** "
        f"({t3_main.get('uncertain_pct', 0):.2f}%)",
        "",
        "## T4 — Kategori serangan",
        "",
        f"- Accuracy: **{t4.get('accuracy', 0):.4f}**",
        f"- Macro-F1: **{t4.get('macro_f1', 0):.4f}**",
        "",
        "## Metrik operasional",
        "",
        "| Metrik | Nilai |",
        "|---|---|",
        f"| valid_json_rate | {ops.get('valid_json_rate', 0):.2f}% |",
        f"| inconsistency_rate | {ops.get('inconsistency_rate', 0):.2f}% |",
        f"| avg latency | {ops.get('avg_latency_ms', 0):.0f} ms |",
        f"| median latency | {ops.get('median_latency_ms', 0):.0f} ms |",
        f"| p95 latency | {ops.get('p95_latency_ms', 0):.0f} ms |",
        f"| avg attempts | {ops.get('avg_attempts', 0):.2f} |",
        "",
        "## Analisis error (T1)",
        "",
        f"- False positive: **{len(fps)}**",
        f"- False negative: **{len(fns)}**",
        "",
    ]

    if fps:
        lines.append("### False positive (prediksi high/critical, GT bukan)")
        lines.append("")
        lines.append("| Group | Signature | GT | Prediksi | Ringkasan |")
        lines.append("|---|---|---|---|---|")
        for error in fps[:10]:
            lines.append(
                f"| {error.get('group_id')} | {error.get('signature', '')[:60]} | "
                f"{error.get('gt_severity')} | {error.get('pred_severity')} | "
                f"{(error.get('summary') or '')[:100]} |"
            )
        lines.append("")
    if fns:
        lines.append("### False negative (GT high/critical, prediksi lebih rendah)")
        lines.append("")
        lines.append("| Group | Signature | GT | Prediksi | Ringkasan |")
        lines.append("|---|---|---|---|---|")
        for error in fns[:10]:
            lines.append(
                f"| {error.get('group_id')} | {error.get('signature', '')[:60]} | "
                f"{error.get('gt_severity')} | {error.get('pred_severity')} | "
                f"{(error.get('summary') or '')[:100]} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Perbandingan model",
            "",
            f"Lihat `{comparison_path.name if comparison_path else 'model_comparison.csv'}`.",
            "",
            "## Catatan validitas",
            "",
            "- Angka diambil dari database hasil triase nyata, bukan data dummy.",
            "- Split test hanya boleh dijalankan sekali per konfigurasi final.",
            "- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada "
            "`errors_*.csv`.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_run_artifacts(
    *,
    run_name: str,
    run_id: int,
    metrics: dict[str, Any],
    errors: list[dict[str, Any]],
    config: dict[str, Any],
    out_dir: Optional[Path] = None,
) -> dict[str, Path]:
    """Tulis semua artefak standar untuk satu run."""
    directory = out_dir or REPORTS_DIR
    _ensure_dir(directory)
    flat = flatten_metrics(metrics)
    comparison = directory / "model_comparison.csv"

    paths = {
        "metrics_csv": save_metrics_csv(
            metrics,
            directory / "metrics_runs.csv",
            run=run_id,
            name=run_name,
            **{
                key: config.get(key, "")
                for key in ("split", "model", "prompt_version", "enrichment")
            },
        ),
        "confusion_png": save_confusion_matrix(
            metrics.get("t2", {}).get("confusion_matrix", []),
            metrics.get("t2", {}).get("confusion_labels", []),
            directory / f"confusion_{run_name}.png",
            title=f"Confusion Matrix — {run_name}",
        ),
        "errors_csv": save_errors_csv(errors, directory / f"errors_{run_name}.csv"),
        "config_json": directory / f"config_{run_name}.json",
        "comparison_csv": save_model_comparison(
            {
                "method": run_name,
                "provider": config.get("provider"),
                "model": config.get("model"),
                "split": config.get("split"),
                "enrichment": config.get("enrichment"),
                "n": flat["n"],
                "precision": flat["precision"],
                "recall": flat["recall"],
                "f1": flat["f1"],
                "macro_f1": flat["macro_f1"],
                "within_one_accuracy": flat["within_one_accuracy"],
                "median_latency_ms": flat["median_latency_ms"],
            },
            comparison,
        ),
    }
    paths["config_json"].write_text(
        json.dumps({"run_id": run_id, **config}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    paths["report_md"] = write_run_report(
        run_name,
        metrics,
        errors,
        config,
        directory / f"report_{run_name}.md",
        comparison_path=paths["comparison_csv"],
    )
    return paths
