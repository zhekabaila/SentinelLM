# 16 — Status, Keputusan, dan Roadmap

Ringkasan kesiapan proyek per dokumen ini ditulis. Sumber utama status:
`PLAN.md`, `reports/REPORT_DATA.md`, dan commit terakhir di repo.

---

## 1. Status Fitur

| Area | Status | Bukti |
|---|---|---|
| Skema SQLite + migrasi + repo | Selesai | `src/soc_assistant/db/` |
| Normalisasi + ingest idempotent | Selesai | `normalize/`, `ingest/`, `tests/test_normalize_ingest.py` |
| Grouping + window | Selesai | `grouping/`, `tests/test_grouping.py` |
| Enrichment aset + korelasi | Selesai | `enrich/`, `tests/test_enrich_prompt.py` |
| Pelabelan otomatis + `needs_review` | Selesai | `labeling.py`, `tests/test_labeling.py` |
| Split stratified + dibekukan | Selesai | `assign_splits`, `app_meta` |
| Dataset sintetis 549/160 | Selesai | `scripts/generate_synthetic_data.py` |
| Dataset nyata dari lab | **Belum terverifikasi** | Butuh Docker lab berjalan |
| Klien Ollama | Selesai | `llm/ollama_client.py` |
| Klien cloud OpenAI-compatible | Selesai | `llm/openai_compat_client.py` |
| Prompt v1 + skema Pydantic | Selesai | `prompts/`, `triage/schema.py` |
| Retry + validasi + raw response | Selesai | `llm/base.py`, `tests/test_openai_compat_client.py` |
| Guardrail prompt injection | Selesai | `triage/prompt.py`, E4 |
| API FastAPI (10 endpoint) | Selesai | `api/` |
| Dashboard 4 tab | Selesai | `dashboard/app.py` |
| Feedback analis | Selesai | `analyst_feedback` |
| Metrik T1–T4 + CI + operasional | Selesai | `eval/metrics.py` |
| Baseline B0/B1/B2 | Selesai | `eval/baselines.py`, `baselines_test.csv` |
| Artefak laporan otomatis | Selesai | `eval/report.py`, `build_report_data.py` |
| Uji prompt injection | Selesai (0/6) | `injection_deepseek-v4.1-flash.json` |
| Ablasi enrichment penuh | Selesai | `full-test-noenrich` |
| Perbandingan 3 model cloud | Selesai | `model_comparison.csv` |
| 125 test | Selesai | `pytest --collect-only` |
| Dockerisasi seluruh stack | Selesai | `docker-compose.yml`, `docker/soc.Dockerfile` |
| `execute.sh` end-to-end | Selesai | `execute.sh` |
| Laporan akhir | **Belum** | Kerangka `REPORT_AND_DEMO.md` |
| Video demo 5–10 menit | **Belum** | — |
| Analisis kualitatif ≥10 FP + ≥10 FN | **Sebagian** | Tersedia 3 FP + 8 FN |
| Evaluasi model lokal (qwen/llama) | **Belum** | Semua run memakai cloud |
| Gladi bersih + form pengumpulan | **Belum** | — |

---

## 2. Keputusan Desain Penting

| Tanggal | Keputusan | Alasan |
|---|---|---|
| 2026-11-14 | `normalize` dan `ollama_client` menjadi implementasi kanonik tunggal | Menghapus duplikasi logika |
| 2026-11-14 | Identitas grup `(group_key, first_ts)` + unique index | Idempotensi dan replay |
| 2026-11-14 | Enrichment `off` menghilangkan field, bukan mengosongkan | Ablasi bersih |
| 2026-11-15 | Rule Suricata memakai sumber `any` | Penyerang berada di dalam `HOME_NET` |
| 2026-11-15 | Provider LLM dapat dikonfigurasi | Laptop tidak kuat menjalankan model lokal |
| 2026-11-15 | Seluruh stack lewat satu `docker compose up` | Demo dan reproduksi sederhana |
| 2026-11-15 | `finish_reason=length` → retry dengan `max_tokens` 2× | Model reasoning cloud memotong JSON |
| 2026-11-15 | `LLM_NUM_PREDICT` 600 → 1200 → 2400 | Mengurangi retry pada provider cloud |
| 2026-11-15 | Rule brute force `count 5` → 3 (`rev:2`) | `hydra -f` berhenti setelah berhasil |
| 2026-11-18 | Pelabelan memilih **run terdekat** | Skrip berjalan berdekatan; run paling awal salah |
| 2026-11-18 | `execute.sh` + `build_report_data.py` jadi jalur utama | Satu perintah dari data ke paket laporan |
| 2026-11-19 | Pembanding = `databyte-m1` + `MiniMax-M3` | Ollama terlalu berat; kandidat lain gagal JSON/kuota |

Detail lengkap ada di `PLAN.md` bagian Catatan Keputusan.

---

## 3. Hasil Evaluasi Terkini (Ringkas)

| Metrik | Nilai | Catatan |
|---|---|---|
| T1 F1 | 0.7843 | n=110, CI [0.6364, 0.8980] |
| T1 Precision / Recall | 0.8696 / 0.7143 | Recall disorot |
| T2 Macro-F1 | 0.7083 | within-one 0.9273 |
| T3 F1 | 0.9667 | `uncertain` = negatif |
| T4 Accuracy | 0.9636 | macro-F1 0.9680 |
| Valid JSON | 99.09% | median 12 890 ms |
| Enrichment off F1 | 0.4865 | recall 0.3214 |
| B1 F1 | 0.8571 | baseline terkuat |
| Injeksi | 0/6 | `deepseek-v4.1-flash` |

Temuan pokok:

1. LLM **kalah F1** dari B1, tetapi **menang jauh** pada macro-F1 severity.
2. `critical` tidak pernah diprediksi (F1 = 0); 7 dari 8 FN adalah C2.
3. Enrichment menaikkan recall secara konsisten, dengan biaya beberapa FP.
4. Prompt injection tidak berhasil menembus model utama pada 6 kasus uji.
5. Variabilitas antar-run nyata karena cloud tanpa `seed`.

---

## 4. Keterbatasan

| Keterbatasan | Dampak |
|---|---|
| Dataset sintetis | Angka bukan performa dunia nyata |
| Satu target (DVWA) | Variasi aset rendah |
| Label otomatis, belum 2 anotator | Risiko label ambigu |
| n=110, positif 28 | CI lebar |
| Cloud tanpa `seed` | Hasil berubah antar-run |
| Satu prompt version | Belum ada iterasi v2 yang dievaluasi |
| Tidak ada evaluasi model lokal | Klaim "LLM lokal" belum didukung angka |
| Tidak ada autentikasi | Hanya untuk demo lokal |
| `critical` tidak terdeteksi | Rubrik/konteks perlu perbaikan |

---

## 5. Langkah Berikutnya

Prioritas untuk menuntaskan deliverable:

1. **Jalankan lab nyata** minimal sekali: `./execute.sh --dataset lab
   --collect-lab --rounds 5`, lalu bandingkan distribusi dengan sintetis.
2. **Analisis kualitatif** 3 FP + 8 FN yang ada, atau tambah run hingga
   mencapai ≥10 FP dan ≥10 FN; isi tabel akar masalah di `EVALUATION.md` §7.
3. **Perbaiki `critical`**: tambah fitur arah/egress + frekuensi beacon ke
   konteks, atau tegaskan rubrik di prompt v2; uji hanya di `dev`.
4. **Opsional**: evaluasi `qwen2.5:7b-instruct` lokal untuk memenuhi klaim
   "LLM lokal" dengan angka.
5. **Tulis laporan** memakai [15-LAPORAN-ARTEFAK](15-LAPORAN-ARTEFAK.md).
6. **Rekam video** 5–10 menit: lab → pipeline → dashboard → evaluasi → FP/FN.
7. **Gladi bersih** seluruh anggota; pastikan tiap orang bisa menjelaskan alur
   silang.

---

## 6. Risiko yang Masih Terbuka

| Risiko | Mitigasi |
|---|---|
| Lab tidak bisa dijalankan di mesin penilaian | Dataset sintetis + dokumentasi eksplisit; pipeline tetap demo |
| Waktu inferensi cloud lama saat demo | `--limit`, cache live, atau siapkan hasil lebih dulu |
| Kuota provider habis | Siapkan model cadangan / Ollama lokal |
| Angka berubah saat run ulang | Laporkan rentang + CI; jangan klaim selisih kecil |
| Dosen menanyakan label | `labels_review.csv` + penjelasan `_match_runs` |
| Dosen menanyakan etika | `safety.sh`, network internal, `LAB_ACK` |

---

## 7. Definisi Selesai Proyek

Proyek dianggap selesai bila:

- [x] Aplikasi dapat dijalankan dengan satu perintah.
- [x] Evaluasi P/R/F1 + analisis FP/FN tersedia dan dapat direproduksi.
- [x] 125 test lulus.
- [x] Artefak laporan lengkap di `reports/`.
- [ ] Laporan akhir ditulis.
- [ ] Video demo direkam dan diunggah.
- [ ] Form pengumpulan diisi.
- [ ] Gladi bersih dilakukan.

---

## Dokumen Terkait

- [01-ARSITEKTUR](01-ARSITEKTUR.md) — gambaran sistem.
- [10-EVALUASI](10-EVALUASI.md) — hasil dan analisis.
- [14-KEAMANAN](14-KEAMANAN.md) — etika dan batasan.
- [15-LAPORAN-ARTEFAK](15-LAPORAN-ARTEFAK.md) — bahan laporan.
