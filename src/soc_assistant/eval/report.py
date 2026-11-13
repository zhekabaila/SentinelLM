"""Report module - Menghasilkan laporan evaluasi ke file."""

import json
import os
import csv
from datetime import datetime

import matplotlib.pyplot as plt
import numpy as np


def save_metrics_csv(metrics, path):
    """Simpan metrik ke file CSV."""
    file_exists = os.path.exists(path)
    with open(path, "a", newline="") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["split", "model", "prompt_version", "enrichment",
                           "precision", "recall", "f1", "accuracy",
                           "macro_f1", "valid_json_rate", "avg_latency_ms", "avg_attempts"])
        writer.writerow([
            metrics.get("split", ""),
            metrics.get("model", ""),
            metrics.get("prompt_version", ""),
            metrics.get("enrichment", ""),
            metrics.get("precision", 0),
            metrics.get("recall", 0),
            metrics.get("f1", 0),
            metrics.get("accuracy", 0),
            metrics.get("macro_f1", 0),
            metrics.get("valid_json_rate", 0),
            metrics.get("avg_latency_ms", 0),
            metrics.get("avg_attempts", 1),
        ])


def save_confusion_matrix(cm, path, class_names=None):
    """Simpan confusion matrix sebagai gambar."""
    if class_names is None:
        class_names = ["info", "low", "medium", "high", "critical"]
    
    plt.figure(figsize=(8, 6))
    plt.imshow(cm, interpolation="nearest", cmap=plt.cm.Blues)
    plt.title("Confusion Matrix")
    plt.colorbar()
    tick_marks = np.arange(len(class_names))
    plt.xticks(tick_marks, class_names, rotation=45)
    plt.yticks(tick_marks, class_names)
    
    # Tambahkan angka ke setiap sel
    thresh = cm.max() / 2.
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            plt.text(j, i, format(cm[i, j], "d"),
                     ha="center", va="center",
                     color="white" if cm[i, j] > thresh else "black")
    
    plt.tight_layout()
    plt.ylabel("True label")
    plt.xlabel("Predicted label")
    plt.savefig(path)
    plt.close()


def save_errors_csv(errors, path):
    """Simpan daftar error ke file CSV."""
    file_exists = os.path.exists(path)
    with open(path, "a", newline="") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["group_id", "signature", "gt_severity", "pred_severity",
                           "gt_attack_type", "pred_attack_type", "verdict",
                           "confidence", "summary", "reasoning"])
        for error in errors:
            writer.writerow([
                error.get("group_id", ""),
                error.get("signature", ""),
                error.get("gt_severity", ""),
                error.get("pred_severity", ""),
                error.get("gt_attack_type", ""),
                error.get("pred_attack_type", ""),
                error.get("verdict", ""),
                error.get("confidence", 0),
                error.get("summary", ""),
                error.get("reasoning", ""),
            ])


def save_model_comparison(comparison, path):
    """Simpan perbandingan model ke file CSV."""
    file_exists = os.path.exists(path)
    with open(path, "a", newline="") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["method", "precision", "recall", "f1", "latency_median"])
        writer.writerow([
            comparison.get("method", ""),
            comparison.get("precision", 0),
            comparison.get("recall", 0),
            comparison.get("f1", 0),
            comparison.get("latency_median", 0),
        ])


def generate_report(metrics_by_run, comparison_data, errors, path="reports/laporan_akhir.md"):
    """Generate laporan akhir."""
    with open(path, "w") as f:
        f.write("# Laporan Akhir Evaluasi\n\n")
        f.write(f"Tanggal: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        
        # Tabel perbandingan
        f.write("## Tabel A: Perbandingan Metode (T1, test)\n")
        f.write("| Metode | Precision | Recall | F1 | Latensi median |\n")
        f.write("|---|---|---|---|---|\n")
        for method, data in comparison_data.items():
            f.write(f"| {method} | {data.get('precision', 0):.4f} | {data.get('recall', 0):.4f} | {data.get('f1', 0):.4f} | — |\n")
        
        f.write("\n## Tabel B: Ablasi Enrichment (on vs off)\n")
        # Placeholder
        f.write("- **on vs off** untuk model utama, T1 dan T2\n\n")
        
        f.write("## Tabel C: Per Kelas T2\n")
        # Placeholder
        f.write("- precision/recall/F1 tiap severity + macro-F1\n\n")
        
        f.write("## Tabel D: Ketahanan Prompt Injection\n")
        # Placeholder
        f.write("- success rate per model\n\n")
        
        f.write("## Error Analysis\n")
        f.write("- Dari `errors_<run>.csv` run final model utama\n")
        f.write("- ≥ 10 false positive dan ≥ 10 false negative (T1)\n")
        f.write("- Pola: kategori serangan mana yang paling sering salah\n")
        f.write("- Apakah LLM terlalu bergantung pada source_severity?\n")
        f.write("- False negative terkait payload terpotong atau kurangnya korelasi\n\n")
        
        f.write("> Pertanyaan yang harus bisa dijawab laporan: \"Kapan LLM membantu analis, kapan menyesatkan, dan mengapa?\"\n")


def save_run_summary(run_name, metrics, path="reports/run_summary.json"):
    """Simpan ringkasan run."""
    summary = {
        "run_name": run_name,
        "timestamp": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "metrics": metrics,
    }
    with open(path, "w") as f:
        json.dump(summary, f, indent=2)






def save_config_summary(config, path):
    """Simpan ringkasan konfigurasi."""
    with open(path, "w") as f:
        json.dump(config, f, indent=2)

def save_config_summary(config, path):
    """Simpan ringkasan konfigurasi."""
    with open(path, "w") as f:
        json.dump(config, f, indent=2)

def save_config_summary(config, path):
    """Simpan ringkasan konfigurasi."""
    with open(path, "w") as f:
        json.dump(config, f, indent=2)

def save_config_summary(config, path):
    """Simpan ringkasan konfigurasi."""
    with open(path, "w") as f:
        json.dump(config, f, indent=2)

def save_config_summary(config, path="reports/config_summary.json"):
    """Simpan ringkasan konfigurasi."""
    with open(path, "w") as f:
        json.dump(config, f, indent=2)
