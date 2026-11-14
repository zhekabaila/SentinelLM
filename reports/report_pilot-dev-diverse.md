# Laporan Evaluasi: pilot-dev-diverse

- Split: `dev`
- Model: `qwen2.5:7b-instruct`
- Prompt: `v1`
- Enrichment: `on`
- Jumlah grup: **7**
- Dibuat: 2026-11-14T21:42:49

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 1.0000 | 0.5000 | 0.6667 | 0.8571 | [0.0000, 1.0000] | 1 | 0 | 1 | 5 |

## T2 — Severity multi-kelas

- Macro-F1: **0.3143**
- Within-one accuracy: **0.8571**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 0.0000 | 0.0000 | 0.0000 | 1 |
| low | 0.0000 | 0.0000 | 0.0000 | 2 |
| medium | 0.4000 | 1.0000 | 0.5714 | 2 |
| high | 1.0000 | 1.0000 | 1.0000 | 1 |
| critical | 0.0000 | 0.0000 | 0.0000 | 1 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 0.8333 | 0.9091 | 7 |
| uncertain dikeluarkan | 1.0000 | 1.0000 | 1.0000 | 6 |

- Jumlah uncertain: **1** (14.29%)

## T4 — Kategori serangan

- Accuracy: **0.8571**
- Macro-F1: **0.8095**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 100.00% |
| inconsistency_rate | 14.29% |
| avg latency | 117916 ms |
| median latency | 112026 ms |
| p95 latency | 191969 ms |
| avg attempts | 1.14 |

## Analisis error (T1)

- False positive: **0**
- False negative: **1**

### False negative (GT high/critical, prediksi lebih rendah)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 127 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Alert ini mencurigakan karena ada dua beacon C2 yang diamati dari web server internal (172.28.0.20)  |

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
