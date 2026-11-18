# Laporan Evaluasi: full-test

- Split: `test`
- Model: `deepseek-v4.1-flash`
- Prompt: `v1`
- Enrichment: `on`
- Jumlah grup: **4**
- Dibuat: 2026-11-18T15:01:05

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 1.0000 | 1.0000 | 1.0000 | 1.0000 | [1.0000, 1.0000] | 3 | 0 | 0 | 1 |

## T2 — Severity multi-kelas

- Macro-F1: **1.0000**
- Within-one accuracy: **1.0000**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 0.0000 | 0.0000 | 0.0000 | 0 |
| low | 1.0000 | 1.0000 | 1.0000 | 1 |
| medium | 0.0000 | 0.0000 | 0.0000 | 0 |
| high | 1.0000 | 1.0000 | 1.0000 | 3 |
| critical | 0.0000 | 0.0000 | 0.0000 | 0 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 1.0000 | 1.0000 | 4 |
| uncertain dikeluarkan | 1.0000 | 1.0000 | 1.0000 | 4 |

- Jumlah uncertain: **0** (0.00%)

## T4 — Kategori serangan

- Accuracy: **0.7500**
- Macro-F1: **0.9000**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 100.00% |
| inconsistency_rate | 0.00% |
| avg latency | 15284 ms |
| median latency | 13954 ms |
| p95 latency | 22692 ms |
| avg attempts | 2.00 |

## Analisis error (T1)

- False positive: **0**
- False negative: **0**

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
