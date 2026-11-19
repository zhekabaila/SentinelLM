# REPORT_AND_DEMO.md — Kerangka Laporan dan Naskah Video Demo

## Bagian A — Kerangka Laporan Akhir

Struktur wajib dari dosen: **pendahuluan (latar belakang, rumusan masalah, tujuan), metode, pembahasan, kesimpulan.** Pemetaan:

### Bab I — Pendahuluan
- **1.1 Latar Belakang:** beban alert di SOC, alert fatigue, potensi LLM lokal untuk triase, alasan memakai model lokal (privasi data log, tanpa biaya API). Rujuk 3–5 sumber ilmiah/industri.
- **1.2 Rumusan Masalah:**
  1. Seberapa akurat LLM lokal menentukan apakah alert Suricata perlu dieskalasi?
  2. Apakah konteks tambahan (enrichment) meningkatkan kualitas triase?
  3. Seberapa tahan sistem terhadap prompt injection pada payload alert?
  4. Pada kasus apa LLM salah (FP/FN) dan mengapa?
- **1.3 Tujuan:** menjawab tiap rumusan masalah.
- **1.4 Batasan Masalah:** satu IDS (Suricata), satu target (DVWA), lab terisolasi, model ≤ 8B, tanpa aksi respons otomatis.

### Bab II — Metode
- **2.1 Arsitektur Sistem** (diagram dari `ARCHITECTURE.md`)
- **2.2 Lingkungan Lab** (topologi, daftar target dan versi, konfigurasi Suricata)
- **2.3 Skenario dan Pembuatan Dataset** (tabel skenario S1–S8, jumlah alert/grup, distribusi kelas, split dev/test)
- **2.4 Pelabelan dan Rubrik** (rubrik severity, prosedur auto + manual, kappa)
- **2.5 Desain Triase LLM** (model, prompt, skema JSON, guardrail)
- **2.6 Desain Evaluasi** (metrik T1–T4, baseline, eksperimen E1–E5)
- **2.7 Pertimbangan Etika**

### Bab III — Hasil dan Pembahasan
- **3.1 Hasil Utama** (Tabel A, confusion matrix)
- **3.2 Perbandingan Model** (E1)
- **3.3 Pengaruh Enrichment** (E2)
- **3.4 Ketahanan terhadap Prompt Injection** (E4)
- **3.5 Analisis False Positive dan False Negative** (tabel ≥ 10 + 10 kasus, pola)
- **3.6 Performa Operasional** (latensi, valid JSON rate, kebutuhan perangkat keras)
- **3.7 Keterbatasan** (dari `EVALUATION.md` 7b)

### Bab IV — Kesimpulan dan Saran
- Jawaban singkat tiap rumusan masalah dengan angka.
- Saran: tambahkan Wazuh, target lebih beragam, fine-tuning, RAG atas playbook, evaluasi dengan analis nyata.

### Lampiran
- Prompt lengkap (v-final), skema JSON, perintah reproduksi, tautan repo dan video, pembagian kontribusi anggota.

> Catatan gaya: jika ingin gaya laporan akademik Bahasa Indonesia formal dengan penomoran subbab dan keterangan Gambar/Tabel, mintalah agent menulis laporan dengan skill `laporan-akademik-id` (jika tersedia di lingkungan Anda).

> **Status data saat ini (penting untuk kejujuran laporan):** evaluasi yang sudah
> dijalankan memakai dataset **sintetis** (549 alert / 160 grup / 110 grup test).
> Baseline test: B1 F1=0.8571, B2 F1=0.7671, B0 F1=0. LLM `deepseek-v4.1-flash`
> sudah diuji penuh pada split test (enrichment on & off, dua run):
> F1 T1 **0.8000–0.8163** (on) dan **0.5263–0.7556** (off). Pilot dev 7 grup
> (F1 0.6667) hanya untuk penyetelan prompt, **bukan** angka final.
> Ambil semua angka dari `reports/REPORT_DATA.md`, jangan dari ingatan.

### Daftar Gambar dan Tabel yang Harus Dihasilkan
| Item | Sumber |
|---|---|
| Gambar: arsitektur sistem | `ARCHITECTURE.md` |
| Gambar: topologi lab | `LAB_SETUP.md` |
| Gambar: confusion matrix T1/T2 | `reports/confusion_*.png` |
| Gambar: perbandingan F1 antar model | `reports/model_comparison.csv` |
| Tabel: distribusi dataset | query `labels` |
| Tabel A–D | `EVALUATION.md` bagian 8 |
| Tabel: analisis FP/FN | `reports/errors_*.csv` |

---

## Bagian B — Naskah Video Demo (target 8 menit, batas 5–10)

**Syarat dosen:** seluruh anggota tampil dan menjelaskan bagiannya. Unggah ke YouTube (boleh *unlisted*), tautan dimasukkan ke Google Form.

| Menit | Segmen | Pembicara | Isi |
|---|---|---|---|
| 0:00–0:45 | Pembuka | C | Masalah (alert fatigue), ide solusi, ringkasan hasil kunci |
| 0:45–2:15 | Lab dan dataset | A | Tunjukkan `docker compose up`, jalankan satu serangan (sqlmap/nmap), tunjukkan alert muncul di `eve.json`, jelaskan pelabelan otomatis |
| 2:15–3:30 | Cara kerja triase | B | Grouping, enrichment, prompt dan skema JSON, guardrail injeksi (tunjukkan satu contoh payload injeksi) |
| 3:30–5:30 | **Demo aplikasi** | C | Mode replay: alert masuk → antrean dashboard → klik grup → ringkasan, severity, saran. Tunjukkan satu kasus benar dan satu **kasus LLM salah** |
| 5:30–7:15 | Hasil evaluasi | B | Tabel A, confusion matrix, ablasi enrichment, ketahanan injeksi, 1–2 contoh FP dan FN |
| 7:15–8:00 | Keterbatasan dan penutup | A lalu C | Keterbatasan jujur, saran pengembangan, ucapan penutup |

Tips rekam:
- Siapkan data replay dan hasil triase yang sudah di-cache agar demo tidak menunggu LLM terlalu lama. Tunjukkan satu triase langsung (± 10–20 detik) untuk membuktikan sistem benar-benar berjalan.
- Zoom terminal/dashboard agar terbaca (font ≥ 18 pt).
- Gladi bersih minimal sekali dengan pencatat waktu.
- Cek bahwa tidak ada informasi sensitif (token, path pribadi) di layar.

---

## Bagian C — Checklist Pengumpulan

- [ ] Aplikasi bisa dijalankan dari `README.md` (langkah ≤ 10 perintah)
- [ ] Evaluasi lengkap: precision, recall, F1, analisis FP/FN
- [ ] Laporan akhir (Bab I–IV + lampiran)
- [ ] Video 5–10 menit di YouTube, semua anggota tampil
- [ ] Tautan repo dan video dimasukkan ke Google Form
- [ ] Tidak ada pelanggaran etika (semua serangan hanya di lab lokal)
