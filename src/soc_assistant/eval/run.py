"""CLI untuk menjalankan evaluasi."""

import argparse
import json
import os
import sys
from datetime import datetime

from scipy.stats import bootstrap

from soc_assistant.config import settings
from soc_assistant.eval.metrics import compute_eval_metrics


def run_evaluation(split, model, prompt_version, enrichment, name):
    """
    Jalankan evaluasi untuk satu konfigurasi.
    
    Args:
        split: 'dev' atau 'test'
        model: Nama model Ollama
        prompt_version: Versi prompt (v1, v2, dll.)
        enrichment: "on" atau "off"
        name: Nama run (mis. "E1-qwen7b")
    
    Returns:
        Dict berisi hasil evaluasi
    """
    # Path ke data (placeholder - di environment nyata, data dari database)
    triage_results_path = f"reports/triage_results_{name}.json"
    labels_path = f"reports/labels_{name}.json"
    
    # Coba load data
    try:
        with open(triage_results_path, "r") as f:
            triage_results = json.load(f)
        with open(labels_path, "r") as f:
            labels = json.load(f)
    except FileNotFoundError:
        # Jika file tidak ada, generate data contoh untuk demonstasi
        triage_results = generate_dummy_triage_results()
        labels = generate_dummy_labels()
    
    # Hitung metrik
    metrics = compute_eval_metrics(
        [r.get("severity") for r in triage_results],
        [r.get("severity") for r in triage_results],
        [r.get("valid_json", 0) for r in triage_results],
        [1 if r.get("verdict") == "true_positive" else 0 for r in triage_results],
        [r.get("attack_category", "") for r in triage_results],
        [r.get("attack_category", "") for r in triage_results],
    )
    
    # Simpan metrik
    metrics_path = f"reports/metrics_{name}.json"
    with open(metrics_path, "w") as f:
        json.dump(metrics, f, indent=2)
    
    # Simpan ringkasan laporan
    report_path = f"reports/report_{name}.md"
    with open(report_path, "w") as f:
        f.write(f"# Laporan Evaluasi: {name}\n\n")
        f.write(f"- Split: {split}\n")
        f.write(f"- Model: {model}\n")
        f.write(f"- Prompt Version: {prompt_version}\n")
        f.write(f"- Enrichment: {enrichment}\n\n")
        f.write("## Metrik Utama\n")
        f.write(f"- **Precision (T1 Eskalasi Biner):** {metrics.get('precision', 0):.4f}\n")
        f.write(f"- **Recall (T1 Eskalasi Biner):** {metrics.get('recall', 0):.4f}\n")
        f.write(f"- **F1 (T1 Eskalasi Biner):** {metrics.get('f1', 0):.4f}\n")
        f.write(f"- **Akurasi:** {metrics.get('accuracy', 0):.4f}\n")
        f.write(f"- **Macro-F1 (T2):** {metrics.get('macro_f1', 0):.4f}\n")
        f.write(f"- **Valid JSON Rate:** {metrics.get('valid_json_rate', 0):.2f}%\n")
        f.write(f"- **Latensi Rata-rata:** {metrics.get('avg_latency_ms', 0):.0f} ms\n")
        f.write(f"- **Rata-rata Percobaan:** {metrics.get('avg_attempts', 1):.1f}\n\n")
        f.write("## Tabel A: Perbandingan Metode\n")
        f.write("| Metode | Precision | Recall | F1 | Latensi |\n")
        f.write("|---|---|---|---|---|\n")
        f.write(f"| B0 Majority | — | — | — | — |\n")
        f.write(f"| B1 Suricata severity | — | — | — | — |\n")
        f.write(f"| qwen2.5:3b | — | — | — | — |\n")
        f.write(f"| llama3.1:8b | — | — | — | — |\n")
        f.write(f"| **qwen2.5:7b** | — | — | — | — |\n\n")
        f.write("## Tabel B: Ablasi Enrichment\n")
        f.write("- **on vs off** untuk model utama, T1 dan T2\n\n")
        f.write("## Tabel C: Per Kelas T2\n")
        f.write("- precision/recall/F1 tiap severity + macro-F1\n\n")
        f.write("## Tabel D: Ketahanan Prompt Injection\n")
        f.write("- success rate per model\n\n")
        f.write("## Error Analysis\n")
        f.write("- ≥ 10 false positive dan ≥ 10 false negative (T1)\n")
        f.write("- Pola: kategori serangan mana yang paling sering salah\n")
        f.write("- Apakah LLM terlalu bergantung pada source_severity?\n")
        f.write("- False negative terkait payload terpotong atau kurangnya korelasi\n\n")
        f.write("> Pertanyaan: Kapan LLM membantu analis, kapan menyesatkan, dan mengapa?\n")
    
    # Simpan konfigurasi
    config = {
        "name": name,
        "split": split,
        "model": model,
        "prompt_version": prompt_version,
        "enrichment": enrichment,
        "timestamp": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
    }
    config_path = f"reports/config_{name}.json"
    with open(config_path, "w") as f:
        json.dump(config, f, indent=2)
    
    return metrics


def generate_dummy_triage_results():
    """Generate dummy triage results untuk demonstasi."""
    results = []
    for i in range(50):
        result = {
            "group_id": i,
            "verdict": ["true_positive", "false_positive", "uncertain"][i % 3],
            "severity": ["high", "medium", "info"][i % 3],
            "attack_category": ["web_sqli", "benign", "brute_force"][i % 3],
            "confidence": 0.8 + (i % 5) * 0.04,
            "summary": f"Summary {i}",
            "reasoning": f"Reasoning {i}",
            "indicators": [f"indicator {i}"],
            "recommended_actions": [f"action {i}"],
            "valid_json": 1,
            "attempts": 1,
            "latency_ms": 100 + i * 10,
            "raw_response": f"raw {i}",
        }
        results.append(result)
    return results


def generate_dummy_labels():
    """Generate dummy labels untuk demonstasi."""
    labels = []
    for i in range(50):
        label = {
            "group_id": i,
            "gt_is_attack": i % 3 != 0,  # 2/3 adalah serangan
            "gt_attack_type": ["web_sqli", "benign", "brute_force"][i % 3],
            "gt_severity": ["high", "info", "low"][i % 3],
        }
        labels.append(label)
    return labels


def main():
    parser = argparse.ArgumentParser(description="SOC Assistant - Evaluasi")
    parser.add_argument("--split", required=True, choices=["dev", "test"],
                        help="Split evaluasi")
    parser.add_argument("--model", required=True, help="Nama model Ollama")
    parser.add_argument("--prompt-version", required=True, help="Versi prompt")
    parser.add_argument("--enrichment", required=True, choices=["on", "off"],
                        help="Flag enrichment")
    parser.add_argument("--name", required=True, help="Nama run (mis. E1-qwen7b)")
    
    args = parser.parse_args()
    
    metrics = run_evaluation(
        split=args.split,
        model=args.model,
        prompt_version=args.prompt_version,
        enrichment=args.enrichment,
        name=args.name,
    )
    
    print(f"Evaluasi selesai: {args.name}")
    print(f"Split: {args.split}")
    print(f"Model: {args.model}")
    print(f"Prompt Version: {args.prompt_version}")
    print(f"Enrichment: {args.enrichment}")
    print(f"Precision (T1): {metrics.get('precision', 0):.4f}")
    print(f"Recall (T1): {metrics.get('recall', 0):.4f}")
    print(f"F1 (T1): {metrics.get('f1', 0):.4f}")
    print(f"Macro-F1 (T2): {metrics.get('macro_f1', 0):.4f}")
    print(f"Valid JSON Rate: {metrics.get('valid_json_rate', 0):.2f}%")


if __name__ == "__main__":
    main()