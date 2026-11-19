"""Test artefak perbandingan model (`model_comparison.csv`).

Perbandingan model dipakai untuk Bab III, jadi kolom `provider` dan `model`
harus ikut tersimpan. Tanpa itu, dua model dari provider berbeda (mis. Ollama
lokal vs cloud) tidak bisa dibedakan saat menulis laporan.
"""

from __future__ import annotations

import csv

from soc_assistant.eval.report import save_model_comparison


def row(run_name: str, *, model: str, provider: str, f1: float) -> dict:
    return {
        "method": run_name,
        "provider": provider,
        "model": model,
        "split": "test",
        "n": 110,
        "precision": 0.9,
        "recall": 0.7,
        "f1": f1,
        "macro_f1": 0.72,
        "within_one_accuracy": 0.93,
        "median_latency_ms": 15000,
    }


def read_rows(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_comparison_csv_has_provider_and_model(tmp_path):
    path = tmp_path / "model_comparison.csv"
    save_model_comparison(
        row("cmp-qwen2.5-3b-instruct", model="qwen2.5:3b-instruct", provider="ollama", f1=0.7),
        path,
    )
    save_model_comparison(
        row("cmp-deepseek-v4.1-flash", model="deepseek-v4.1-flash", provider="openai_compat", f1=0.8),
        path,
    )

    rows = read_rows(path)
    assert [r["method"] for r in rows] == ["cmp-qwen2.5-3b-instruct", "cmp-deepseek-v4.1-flash"]
    assert rows[0]["provider"] == "ollama"
    assert rows[0]["model"] == "qwen2.5:3b-instruct"
    assert rows[1]["provider"] == "openai_compat"


def test_comparison_csv_replaces_same_run_name(tmp_path):
    path = tmp_path / "model_comparison.csv"
    save_model_comparison(
        row("cmp-qwen2.5-7b-instruct", model="qwen2.5:7b-instruct", provider="ollama", f1=0.6),
        path,
    )
    # Run diulang (mis. setelah --limit diubah) → baris lama harus diganti,
    # bukan ditambah, agar laporan tidak memuat dua versi run yang sama.
    save_model_comparison(
        row("cmp-qwen2.5-7b-instruct", model="qwen2.5:7b-instruct", provider="ollama", f1=0.65),
        path,
    )

    rows = read_rows(path)
    assert len(rows) == 1
    assert rows[0]["f1"] == "0.65"
