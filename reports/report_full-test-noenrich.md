# Laporan Evaluasi: full-test-noenrich

- Split: `test`
- Model: `deepseek-v4.1-flash`
- Prompt: `v1`
- Enrichment: `off`
- Jumlah grup: **110**
- Dibuat: 2026-11-20T00:50:04

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 1.0000 | 0.3214 | 0.4865 | 0.8273 | [0.2286, 0.6667] | 9 | 0 | 19 | 82 |

## T2 — Severity multi-kelas

- Macro-F1: **0.6621**
- Within-one accuracy: **0.9364**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 1.0000 | 1.0000 | 1.0000 | 17 |
| low | 0.8857 | 1.0000 | 0.9394 | 31 |
| medium | 0.6531 | 0.9412 | 0.7711 | 34 |
| high | 1.0000 | 0.4286 | 0.6000 | 21 |
| critical | 0.0000 | 0.0000 | 0.0000 | 7 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 0.9462 | 0.9724 | 110 |
| uncertain dikeluarkan | 1.0000 | 1.0000 | 1.0000 | 105 |

- Jumlah uncertain: **5** (4.55%)

## T4 — Kategori serangan

- Accuracy: **1.0000**
- Macro-F1: **1.0000**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 100.00% |
| inconsistency_rate | 0.00% |
| avg latency | 14017 ms |
| median latency | 12726 ms |
| p95 latency | 25541 ms |
| avg attempts | 1.15 |

## Analisis error (T1)

- False positive: **0**
- False negative: **19**

### False negative (GT high/critical, prediksi lebih rendah)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 16 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi 3 alert SQL injection dalam 9 detik dari 172.28.0.10 ke 172.28.0.20:80, menargetkan endpo |
| 3 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi tiga alert SQL injection dalam 9 detik dari 172.28.0.10 ke 172.28.0.20:80 yang menargetka |
| 8 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi dua alert SQL injection dalam 2 detik dari 172.28.0.10 ke 172.28.0.20:80 pada endpoint /d |
| 12 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Empat alert dalam 14 detik dari 172.28.0.10 ke 172.28.0.20:80 menargetkan /dvwa/vulnerabilities/sqli |
| 27 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi 5 alert dalam 8 detik berupa upaya SQL injection otomatis menggunakan sqlmap (user-agent  |
| 10 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi tiga alert dalam satu detik yang menunjukkan penggunaan sqlmap (user-agent sqlmap/1.8.2)  |
| 17 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi 3 alert dalam 9 detik pada endpoint /dvwa/vulnerabilities/sqli/ dari 172.28.0.10 menuju 1 |
| 24 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi 3 alert SQL injection dalam 7 detik dari 172.28.0.10 ke 172.28.0.20:80 menuju endpoint DV |
| 6 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi 5 alert dalam 14 detik untuk percobaan SQL injection berbasis UNION SELECT pada endpoint  |
| 19 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Empat alert dalam 16 detik dari 172.28.0.10 ke 172.28.0.20:80 berupa GET ke endpoint rentan SQLi den |

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
