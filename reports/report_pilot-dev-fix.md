# Laporan Evaluasi: pilot-dev-fix

- Split: `dev`
- Model: `deepseek/deepseek-v4.1-flash`
- Prompt: `v1`
- Enrichment: `on`
- Jumlah grup: **4**
- Dibuat: 2026-11-15T07:43:45

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 0.3333 | 1.0000 | 0.5000 | 0.5000 | [0.0000, 1.0000] | 1 | 2 | 0 | 1 |

## T2 — Severity multi-kelas

- Macro-F1: **0.3889**
- Within-one accuracy: **0.7500**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 0.0000 | 0.0000 | 0.0000 | 0 |
| low | 1.0000 | 0.5000 | 0.6667 | 2 |
| medium | 0.0000 | 0.0000 | 0.0000 | 1 |
| high | 0.3333 | 1.0000 | 0.5000 | 1 |
| critical | 0.0000 | 0.0000 | 0.0000 | 0 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 1.0000 | 1.0000 | 4 |
| uncertain dikeluarkan | 1.0000 | 1.0000 | 1.0000 | 4 |

- Jumlah uncertain: **0** (0.00%)

## T4 — Kategori serangan

- Accuracy: **1.0000**
- Macro-F1: **1.0000**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 100.00% |
| inconsistency_rate | 0.00% |
| avg latency | 12510 ms |
| median latency | 13197 ms |
| p95 latency | 17295 ms |
| avg attempts | 1.50 |

## Analisis error (T1)

- False positive: **2**
- False negative: **0**

### False positive (prediksi high/critical, GT bukan)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 4 | ET INFO Potential XSS Attack Attempt | medium | high | Terdeteksi percobaan XSS reflektif terhadap web server internal berkritikalitas tinggi menggunakan p |
| 2 | ET WEB Directory Enumeration Attempt | low | high | Terdeteksi 5 alert directory enumeration dari 172.28.0.10 ke web server internal 172.28.0.20, termas |

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
