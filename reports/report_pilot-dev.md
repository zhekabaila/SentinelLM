# Laporan Evaluasi: pilot-dev

- Split: `dev`
- Model: `deepseek-v4.1-flash`
- Prompt: `v1`
- Enrichment: `on`
- Jumlah grup: **3**
- Dibuat: 2026-11-18T15:01:25

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 0.5000 | 1.0000 | 0.6667 | 0.6667 | [0.0000, 1.0000] | 1 | 1 | 0 | 1 |

## T2 — Severity multi-kelas

- Macro-F1: **0.2222**
- Within-one accuracy: **1.0000**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 0.0000 | 0.0000 | 0.0000 | 0 |
| low | 0.0000 | 0.0000 | 0.0000 | 1 |
| medium | 0.0000 | 0.0000 | 0.0000 | 1 |
| high | 0.5000 | 1.0000 | 0.6667 | 1 |
| critical | 0.0000 | 0.0000 | 0.0000 | 0 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 1.0000 | 1.0000 | 3 |
| uncertain dikeluarkan | 1.0000 | 1.0000 | 1.0000 | 3 |

- Jumlah uncertain: **0** (0.00%)

## T4 — Kategori serangan

- Accuracy: **0.6667**
- Macro-F1: **0.6667**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 100.00% |
| inconsistency_rate | 0.00% |
| avg latency | 14719 ms |
| median latency | 16985 ms |
| p95 latency | 18070 ms |
| avg attempts | 1.67 |

## Analisis error (T1)

- False positive: **1**
- False negative: **0**

### False positive (prediksi high/critical, GT bukan)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 5 | ET WEB DVWA Login Brute Force Attempt | medium | high | Terdeteksi percobaan brute force login DVWA dari sumber tidak dikenal ke web server internal berkrit |

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
