# Laporan Evaluasi: full-test-noenrich

- Split: `test`
- Model: `deepseek-v4.1-flash`
- Prompt: `v1`
- Enrichment: `off`
- Jumlah grup: **110**
- Dibuat: 2026-11-18T23:18:01

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 1.0000 | 0.3571 | 0.5263 | 0.8364 | [0.2999, 0.7001] | 10 | 0 | 18 | 82 |

## T2 — Severity multi-kelas

- Macro-F1: **0.6681**
- Within-one accuracy: **0.9364**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 1.0000 | 1.0000 | 1.0000 | 17 |
| low | 0.8857 | 1.0000 | 0.9394 | 31 |
| medium | 0.6458 | 0.9118 | 0.7561 | 34 |
| high | 1.0000 | 0.4762 | 0.6452 | 21 |
| critical | 0.0000 | 0.0000 | 0.0000 | 7 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 0.9677 | 0.9836 | 110 |
| uncertain dikeluarkan | 1.0000 | 1.0000 | 1.0000 | 107 |

- Jumlah uncertain: **3** (2.73%)

## T4 — Kategori serangan

- Accuracy: **0.9727**
- Macro-F1: **0.9724**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 100.00% |
| inconsistency_rate | 0.00% |
| avg latency | 16043 ms |
| median latency | 14372 ms |
| p95 latency | 28864 ms |
| avg attempts | 1.12 |

## Analisis error (T1)

- False positive: **0**
- False negative: **18**

### False negative (GT high/critical, prediksi lebih rendah)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 14 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi 3 alert SQL injection dalam 5 detik dari 172.28.0.10 ke 172.28.0.20:80 pada endpoint DVWA |
| 11 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Empat alert SQL injection (UNION SELECT) dalam 12 detik dari 172.28.0.10 ke 172.28.0.20:80, dengan U |
| 16 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi 3 alert SQL injection dalam 9 detik dari 172.28.0.10 ke 172.28.0.20:80 pada endpoint DVWA |
| 25 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi 4 alert dalam 5 detik dari 172.28.0.10 ke 172.28.0.20:80 berupa GET ke /dvwa/vulnerabilit |
| 10 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi 3 alert dalam 1 detik dari 172.28.0.10 ke 172.28.0.20:80 berupa permintaan GET ke /dvwa/v |
| 30 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi 3 alert dalam 9 detik berupa percobaan SQL injection otomatis memakai sqlmap terhadap end |
| 27 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi 5 alert dalam 8 detik berupa upaya SQL injection berbasis UNION SELECT terhadap endpoint  |
| 6 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi 5 alert SQL injection dalam 14 detik dari 172.28.0.10 ke 172.28.0.20:80 pada endpoint DVW |
| 8 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Dua alert dalam 2 detik mendeteksi percobaan SQL injection otomatis menggunakan sqlmap (user-agent s |
| 17 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Terdeteksi tiga alert dalam 9 detik dari 172.28.0.10 ke 172.28.0.20:80 yang menunjukkan penggunaan s |

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
