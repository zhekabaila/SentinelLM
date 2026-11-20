# Laporan Evaluasi: cmp-MiniMax-M3

- Split: `test`
- Model: `MiniMax-M3`
- Prompt: `v1`
- Enrichment: `on`
- Jumlah grup: **110**
- Dibuat: 2026-11-20T01:30:10

## T1 — Eskalasi biner (metrik utama)

| Precision | Recall | F1 | Accuracy | 95% CI F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| 0.5556 | 0.7143 | 0.6250 | 0.7818 | [0.4614, 0.7437] | 20 | 16 | 8 | 66 |

## T2 — Severity multi-kelas

- Macro-F1: **0.6019**
- Within-one accuracy: **0.9000**

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 0.9412 | 0.9412 | 0.9412 | 17 |
| low | 1.0000 | 0.6774 | 0.8077 | 31 |
| medium | 0.5588 | 0.5588 | 0.5588 | 34 |
| high | 0.5556 | 0.9524 | 0.7018 | 21 |
| critical | 0.0000 | 0.0000 | 0.0000 | 7 |

## T3 — Verdict

| Varian | Precision | Recall | F1 | N |
|---|---|---|---|---|
| uncertain = negatif | 1.0000 | 0.9247 | 0.9609 | 110 |
| uncertain dikeluarkan | 1.0000 | 0.9773 | 0.9885 | 105 |

- Jumlah uncertain: **5** (4.55%)

## T4 — Kategori serangan

- Accuracy: **0.9727**
- Macro-F1: **0.9838**

## Metrik operasional

| Metrik | Nilai |
|---|---|
| valid_json_rate | 98.18% |
| inconsistency_rate | 0.00% |
| avg latency | 16345 ms |
| median latency | 9012 ms |
| p95 latency | 39275 ms |
| avg attempts | 1.10 |

## Analisis error (T1)

- False positive: **16**
- False negative: **8**

### False positive (prediksi high/critical, GT bukan)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 85 | ET WEB DVWA Login Brute Force Attempt | medium | high | Terlihat percobaan brute force login menggunakan Hydra terhadap aplikasi DVWA di server web internal |
| 109 | ET SCAN Potential TCP Port Scan | low | high | Aktivitas pemindaian TCP SYN menggunakan Nmap dilakukan empat kali dalam 10 detik terhadap web serve |
| 36 | ET INFO Potential XSS Attack Attempt | medium | high | Dua percobaan XSS dalam dua detik dikirimkan oleh host eksternal tidak dikenal ke server web interna |
| 55 | ET INFO Potential XSS Attack Attempt | medium | high | Terjadi lima percobaan injeksi XSS dalam 13 detik dari 172.28.0.10 ke web server internal 172.28.0.2 |
| 38 | ET INFO Potential XSS Attack Attempt | medium | high | Tiga percobaan XSS dalam 6 detik mengirim payload JavaScript ke server web internal berkritikalitas  |
| 52 | ET INFO Potential XSS Attack Attempt | medium | high | Tiga percobaan XSS dalam 3 detik mengirim payload script melalui parameter name ke aplikasi web DVWA |
| 101 | ET WEB DVWA Login Brute Force Attempt | medium | high | Terdeteksi percobaan brute force login otomatis menggunakan Hydra terhadap aplikasi DVWA di server w |
| 31 | ET INFO Potential XSS Attack Attempt | medium | high | Terdapat tiga percobaan XSS dalam 10 detik terhadap web server internal berkritikalitas tinggi, meng |
| 44 | ET INFO Potential XSS Attack Attempt | medium | high | Tiga percobaan XSS dalam 15 detik dikirimkan oleh 172.28.0.10 ke web server internal 172.28.0.20 mel |
| 54 | ET INFO Potential XSS Attack Attempt | medium | high | Empat percobaan XSS dalam 11 detik dikirim ke web server internal berkritikalitas tinggi melalui par |

### False negative (GT high/critical, prediksi lebih rendah)

| Group | Signature | GT | Prediksi | Ringkasan |
|---|---|---|---|---|
| 130 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Server web internal melakukan empat permintaan GET berulang dalam sembilan detik ke endpoint yang me |
| 20 | ET INFO Potential SQL Injection Attack size (UNION SELECT) | high | info | Lima percobaan SQL injection UNION SELECT dari 172.28.0.10 menggunakan sqlmap terhadap endpoint SQLi |
| 128 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Server internal 172.28.0.20 melakukan tiga permintaan HTTPS ke 203.0.113.5 dengan URI /gate.php?id=b |
| 129 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Terdeteksi tiga permintaan berulang dari server internal ke endpoint HTTPS yang menyerupai beacon C2 |
| 134 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Dua request HTTPS dari web server internal menuju /gate.php?id=beacon memicu signature Possible C2 B |
| 135 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Tiga permintaan HTTPS berinterval singkat dari web server internal 172.28.0.20 ke 203.0.113.5 menggu |
| 126 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Tiga permintaan HTTPS dari server web internal menuju /gate.php?id=beacon dalam enam detik memicu he |
| 131 | ET MALWARE Possible C2 Beacon Observed | critical | medium | Empat permintaan HTTPS dari server internal 172.28.0.20 menuju 203.0.113.5 dengan URI /gate.php?id=b |

## Perbandingan model

Lihat `model_comparison.csv`.

## Catatan validitas

- Angka diambil dari database hasil triase nyata, bukan data dummy.
- Split test hanya boleh dijalankan sekali per konfigurasi final.
- Untuk analisis kualitatif lengkap, isi tabel akar masalah pada `errors_*.csv`.
