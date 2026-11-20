# Laporan Evaluasi: full-test

- Split: `test`
- Model: `deepseek-v4.1-flash`
- Prompt: `v1`
- Enrichment: `on`
- Jumlah grup: **110**
- Dibuat: 2026-11-20T00:24:15

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 0.8696 | 0.7143 | 0.7843 | 0.9000 | [0.6364, 0.8980] | 20 | 3 | 8 | 79 |

## T2 — Severity multi-kelas

- Macro-F1: **0.7083**
- Within-one accuracy: **0.9273**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 1.0000 | 1.0000 | 1.0000 | 17 |
| low | 1.0000 | 0.7742 | 0.8727 | 31 |
| medium | 0.6667 | 0.8824 | 0.7595 | 34 |
| high | 0.8696 | 0.9524 | 0.9091 | 21 |
| critical | 0.0000 | 0.0000 | 0.0000 | 7 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 0.9355 | 0.9667 | 110 |
| uncertain dikeluarkan | 1.0000 | 0.9886 | 0.9943 | 105 |

- Jumlah uncertain: **5** (4.55%)

## T4 — Kategori serangan

- Accuracy: **0.9636**
- Macro-F1: **0.9680**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 99.09% |
| inconsistency_rate | 0.00% |
| avg latency | 15716 ms |
| median latency | 12890 ms |
| p95 latency | 26568 ms |
| avg attempts | 1.24 |

## Analisis error (T1)

- False positive: **3**
- False negative: **8**

### False positive (prediksi high/critical, GT bukan)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 90 | ET WEB DVWA Login Brute Force Attempt | medium | high | Terdapat 5 alert login brute force ke DVWA (POST /dvwa/login.php) dari 172.28.0.10 ke web server int |
| 89 | ET WEB DVWA Login Brute Force Attempt | medium | high | Empat percobaan login ke endpoint DVWA /dvwa/login.php dari host eksternal 172.28.0.10 dalam 12 deti |
| 35 | ET INFO Potential XSS Attack Attempt | medium | high | Terdapat 3 alert dalam 6 detik yang menunjukkan percobaan XSS terarah ke web server internal (172.28 |

### False negative (GT high/critical, prediksi lebih rendah)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 16 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Tiga alert dalam 9 detik dari 172.28.0.10 ke web server internal 172.28.0.20:80 berupa GET /dvwa/vul |
| 129 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Server web internal 172.28.0.20 melakukan tiga permintaan HTTP GET /gate.php?id=beacon ke 203.0.113. |
| 135 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Web server internal (172.28.0.20) melakukan 3 kali koneksi HTTPS keluar ke 203.0.113.5 dengan pola G |
| 126 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Terdeteksi 3 alert berturut-turut dalam 6 detik dari web server internal 172.28.0.20 menuju 203.0.11 |
| 130 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Terdeteksi 4 alert 'Possible C2 Beacon' dalam 9 detik dari web server internal 172.28.0.20 ke 203.0. |
| 134 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Web server internal 172.28.0.20 mengirim dua request HTTP GET ke 203.0.113.5:443 dengan path /gate.p |
| 128 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Terdeteksi 3 alert Possible C2 Beacon dari web server internal 172.28.0.20 ke 203.0.113.5:443 dengan |
| 131 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Terdeteksi 4 alert 'Possible C2 Beacon' dalam 5 detik dari web server internal 172.28.0.20 ke 203.0. |

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
