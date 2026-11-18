# Laporan Evaluasi: pilot-dev-cloud

- Split: `dev`
- Model: `deepseek/deepseek-v4.1-flash`
- Prompt: `v1`
- Enrichment: `on`
- Jumlah grup: **4**
- Dibuat: 2026-11-15T07:30:27

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 0.0000 | 0.0000 | 0.0000 | 0.5000 | [0.0000, 0.0000] | 0 | 1 | 1 | 2 |

## T2 — Severity multi-kelas

- Macro-F1: **0.2222**
- Within-one accuracy: **0.2500**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 0.0000 | 0.0000 | 0.0000 | 0 |
| low | 1.0000 | 0.5000 | 0.6667 | 2 |
| medium | 0.0000 | 0.0000 | 0.0000 | 1 |
| high | 0.0000 | 0.0000 | 0.0000 | 1 |
| critical | 0.0000 | 0.0000 | 0.0000 | 0 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 0.5000 | 0.6667 | 4 |
| uncertain dikeluarkan | 1.0000 | 0.5000 | 0.6667 | 4 |

- Jumlah uncertain: **0** (0.00%)

## T4 — Kategori serangan

- Accuracy: **0.5000**
- Macro-F1: **0.5000**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 50.00% |
| inconsistency_rate | 0.00% |
| avg latency | 15996 ms |
| median latency | 15501 ms |
| p95 latency | 17818 ms |
| avg attempts | 2.75 |

## Analisis error (T1)

- False positive: **1**
- False negative: **1**

### False positive (prediksi high/critical, GT bukan)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 2 | ET WEB Directory Enumeration Attempt | low | high | IP 172.28.0.10 mengirim lima permintaan cepat ke /config/config.inc.php pada server web internal 172 |

### False negative (GT high/critical, prediksi lebih rendah)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 6 | ET WEB Prompt Injection Payload Observed | high | None |  |

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
