# Laporan Evaluasi: full-test

- Split: `test`
- Model: `deepseek-v4.1-flash`
- Prompt: `v1`
- Enrichment: `on`
- Jumlah grup: **110**
- Dibuat: 2026-11-18T23:18:00

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 0.9091 | 0.7143 | 0.8000 | 0.9091 | [0.6531, 0.9091] | 20 | 2 | 8 | 80 |

## T2 — Severity multi-kelas

- Macro-F1: **0.7246**
- Within-one accuracy: **0.9364**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 1.0000 | 1.0000 | 1.0000 | 17 |
| low | 1.0000 | 0.8065 | 0.8929 | 31 |
| medium | 0.6957 | 0.9412 | 0.8000 | 34 |
| high | 0.9091 | 0.9524 | 0.9302 | 21 |
| critical | 0.0000 | 0.0000 | 0.0000 | 7 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 0.9247 | 0.9609 | 110 |
| uncertain dikeluarkan | 1.0000 | 1.0000 | 1.0000 | 103 |

- Jumlah uncertain: **7** (6.36%)

## T4 — Kategori serangan

- Accuracy: **0.9909**
- Macro-F1: **0.9907**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 100.00% |
| inconsistency_rate | 0.00% |
| avg latency | 18172 ms |
| median latency | 14726 ms |
| p95 latency | 34033 ms |
| avg attempts | 1.28 |

## Analisis error (T1)

- False positive: **2**
- False negative: **8**

### False positive (prediksi high/critical, GT bukan)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 52 | ET INFO Potential XSS Attack Attempt | medium | high | Terdeteksi tiga upaya XSS dalam 3 detik dari 172.28.0.10 ke web server internal 172.28.0.20:80. Payl |
| 44 | ET INFO Potential XSS Attack Attempt | medium | high | Terdeteksi tiga percobaan XSS dalam 15 detik dari 172.28.0.10 ke web server internal 172.28.0.20:80  |

### False negative (GT high/critical, prediksi lebih rendah)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 4 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | medium | Empat alert SQLi (UNION SELECT) dalam 8 detik dari 172.28.0.10 ke web server internal 172.28.0.20:80 |
| 131 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Terdeteksi 4 alert possible C2 beacon dari web server internal 172.28.0.20 ke 203.0.113.5:443 dengan |
| 134 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Web server internal 172.28.0.20 melakukan dua koneksi HTTPS keluar dalam 1 detik ke 203.0.113.5 deng |
| 126 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Terdeteksi 3 alert 'Possible C2 Beacon' dalam 6 detik dari web server internal 172.28.0.20 ke 203.0. |
| 130 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Server web internal 172.28.0.20 melakukan 4 permintaan HTTPS dalam 9 detik ke 203.0.113.5 menuju /ga |
| 128 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Tiga alert Possible C2 Beacon dalam 7 detik dari web server internal 172.28.0.20 menuju 203.0.113.5: |
| 129 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Web server internal 172.28.0.20 mengirim 3 permintaan HTTPS ke 203.0.113.5:443 dengan URI /gate.php? |
| 135 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Terdeteksi 3 alert "Possible C2 Beacon" dalam 8 detik dari web server internal 172.28.0.20 ke 203.0. |

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
