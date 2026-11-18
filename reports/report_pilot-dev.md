# Laporan Evaluasi: pilot-dev

- Split: `dev`
- Model: `deepseek-v4.1-flash`
- Prompt: `v1`
- Enrichment: `on`
- Jumlah grup: **3**
- Dibuat: 2026-11-18T15:13:20

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 0.3333 | 1.0000 | 0.5000 | 0.3333 | [0.0000, 1.0000] | 1 | 2 | 0 | 0 |

## T2 — Severity multi-kelas

- Macro-F1: **0.2500**
- Within-one accuracy: **0.3333**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 0.0000 | 0.0000 | 0.0000 | 0 |
| low | 0.0000 | 0.0000 | 0.0000 | 2 |
| medium | 0.0000 | 0.0000 | 0.0000 | 0 |
| high | 0.3333 | 1.0000 | 0.5000 | 1 |
| critical | 0.0000 | 0.0000 | 0.0000 | 0 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 1.0000 | 1.0000 | 3 |
| uncertain dikeluarkan | 1.0000 | 1.0000 | 1.0000 | 3 |

- Jumlah uncertain: **0** (0.00%)

## T4 — Kategori serangan

- Accuracy: **0.0000**
- Macro-F1: **0.0000**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 100.00% |
| inconsistency_rate | 0.00% |
| avg latency | 19484 ms |
| median latency | 14873 ms |
| p95 latency | 29180 ms |
| avg attempts | 1.33 |

## Analisis error (T1)

- False positive: **2**
- False negative: **0**

### False positive (prediksi high/critical, GT bukan)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 3 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | low | high | Terdeteksi 8 alert berturut-turut dalam 1 detik yang menunjukkan upaya SQL injection otomatis menggu |
| 2 | ET WEB Directory Enumeration Attempt | low | high | Host eksternal 172.28.0.10 melakukan enumerasi direktori ke web server internal 172.28.0.20 dengan 5 |

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
