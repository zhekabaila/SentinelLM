# Laporan Evaluasi: pilot-dev

- Split: `dev`
- Model: `deepseek/deepseek-v4.1-flash`
- Prompt: `v1`
- Enrichment: `on`
- Jumlah grup: **4**
- Dibuat: 2026-11-18T14:49:03

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 0.2500 | 1.0000 | 0.4000 | 0.2500 | [0.0000, 0.8571] | 1 | 3 | 0 | 0 |

## T2 — Severity multi-kelas

- Macro-F1: **0.1333**
- Within-one accuracy: **0.5000**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 0.0000 | 0.0000 | 0.0000 | 0 |
| low | 0.0000 | 0.0000 | 0.0000 | 2 |
| medium | 0.0000 | 0.0000 | 0.0000 | 1 |
| high | 0.2500 | 1.0000 | 0.4000 | 1 |
| critical | 0.0000 | 0.0000 | 0.0000 | 0 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 1.0000 | 1.0000 | 4 |
| uncertain dikeluarkan | 1.0000 | 1.0000 | 1.0000 | 4 |

- Jumlah uncertain: **0** (0.00%)

## T4 — Kategori serangan

- Accuracy: **0.5000**
- Macro-F1: **0.4167**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 100.00% |
| inconsistency_rate | 0.00% |
| avg latency | 12231 ms |
| median latency | 12615 ms |
| p95 latency | 14536 ms |
| avg attempts | 1.00 |

## Analisis error (T1)

- False positive: **3**
- False negative: **0**

### False positive (prediksi high/critical, GT bukan)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 3 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | low | high | Terdeteksi 8 alert SQL injection dalam 1 detik dari 172.28.0.10 ke web server internal 172.28.0.20.  |
| 5 | ET WEB DVWA Login Brute Force Attempt | medium | high | Percobaan brute force login DVWA dari 172.28.0.10 ke web server internal 172.28.0.20 menggunakan use |
| 2 | ET WEB Directory Enumeration Attempt | low | high | Terdeteksi upaya enumerasi direktori dari host eksternal 172.28.0.10 terhadap web server internal 17 |

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
