# Laporan Evaluasi: cmp-databyte-m1

- Split: `test`
- Model: `databyte-m1`
- Prompt: `v1`
- Enrichment: `on`
- Jumlah grup: **110**
- Dibuat: 2026-11-20T01:00:03

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 0.6176 | 0.7500 | 0.6774 | 0.8182 | [0.5216, 0.8001] | 21 | 13 | 7 | 69 |

## T2 — Severity multi-kelas

- Macro-F1: **0.5856**
- Within-one accuracy: **0.9273**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 1.0000 | 1.0000 | 1.0000 | 17 |
| low | 0.9375 | 0.4839 | 0.6383 | 31 |
| medium | 0.4762 | 0.5882 | 0.5263 | 34 |
| high | 0.6176 | 1.0000 | 0.7636 | 21 |
| critical | 0.0000 | 0.0000 | 0.0000 | 7 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 0.9570 | 0.9780 | 110 |
| uncertain dikeluarkan | 1.0000 | 0.9889 | 0.9944 | 107 |

- Jumlah uncertain: **3** (2.73%)

## T4 — Kategori serangan

- Accuracy: **0.9909**
- Macro-F1: **0.9957**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 99.09% |
| inconsistency_rate | 0.00% |
| avg latency | 5383 ms |
| median latency | 4707 ms |
| p95 latency | 9704 ms |
| avg attempts | 1.05 |

## Analisis error (T1)

- False positive: **13**
- False negative: **7**

### False positive (prediksi high/critical, GT bukan)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 53 | ET INFO Potential XSS Attack Attempt | medium | high | Empat permintaan dalam tiga detik payload XSS berupa tag script terhadap aplikasi DVWA di server int |
| 39 | ET INFO Potential XSS Attack Attempt | medium | high | Teridentifikasi empat percobaan serangan XSS dalam 14 detik terhadap server web internal berkritikal |
| 48 | ET INFO Potential XSS Attack Attempt | medium | high | Terjadi lima percobaan injeksi XSS dalam 13 detik terhadap aplikasi web internal DVWA di 172.28.0.20 |
| 55 | ET INFO Potential XSS Attack Attempt | medium | high | Terjadi lima percobaan injeksi XSS dalam 13 detik dari 172.28.0.10 ke server web internal 172.28.0.2 |
| 37 | ET INFO Potential XSS Attack Attempt | medium | high | Tiga percobaan XSS dalam tujuh detik dikirimkan ke server web internal berkritikalitas tinggi melalu |
| 38 | ET INFO Potential XSS Attack Attempt | medium | high | Terdeteksi tiga percobaan injeksi Cross-Site Scripting dalam 6 detik ke aplikasi DVWA pada server we |
| 43 | ET INFO Potential XSS Attack Attempt | medium | high | Dua percobaan injeksi XSS dalam 12 detik dikirim ke server web internal DVWA yang memiliki kritikali |
| 46 | ET INFO Potential XSS Attack Attempt | medium | high | Empat percobaan injeksi XSS dalam 16 detik dikirim oleh 172.28.0.10 ke server web internal 172.28.0. |
| 35 | ET INFO Potential XSS Attack Attempt | medium | high | Tiga percobaan XSS dalam 6 detik dikirim ke web server internal DVWA menggunakan payload JavaScript  |
| 45 | ET INFO Potential XSS Attack Attempt | medium | high | Tiga percobaan XSS dalam 10 detik dari host eksternal 172.28.0.10 ke web server internal 172.28.0.20 |

### False negative (GT high/critical, prediksi lebih rendah)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 128 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Web server internal 172.28.0.20 melakukan tiga permintaan HTTPS dalam 7 detik ke 203.0.113.5 dengan  |
| 130 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Server web internal 172.28.0.20 melakukan empat permintaan HTTPS berinterval singkat ke 203.0.113.5  |
| 135 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Tiga permintaan dalam 8 detik dari web server internal 172.28.0.20 ke 203.0.113.5:443 dengan URI /ga |
| 126 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Server web internal melakukan tiga permintaan HTTPS berurutan menuju host luar dengan pola endpoint  |
| 134 | ET MALWARE Possible C2 Beacon Observed | critical | low | Dua permintaan GET berinterval satu detik dari web server internal menuju host eksternal melalui HTT |
| 129 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Tiga permintaan HTTP dalam 8 detik dari server web internal menuju alamat luar pada URI /gate.php?id |
| 131 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Empat permintaan GET indikasi beacon menuju /gate.php?id=beacon dari server web internal 172.28.0.20 |

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
