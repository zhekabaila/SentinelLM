# PLAN.md — Rencana dan Status Pengerjaan

Batas akhir: **minggu UAS**. Centang `[x]` bila benar-benar selesai dan dapat
diverifikasi di repo. Item yang bergantung pada lingkungan eksternal (Docker
lab, GPU, dataset serangan nyata) ditandai eksplisit.

## Pembagian Peran (3 anggota)

| Peran | Tanggung jawab utama | Bagian di video |
|---|---|---|
| **A — Lab & Data** | Docker lab, skrip serangan, Suricata, pelabelan, dataset | Lab dan pembuatan dataset |
| **B — LLM & Evaluasi** | Modul triase, prompt, eksperimen model, metrik, analisis FP/FN | Cara kerja LLM dan hasil evaluasi |
| **C — App & Laporan** | Backend FastAPI, database, dashboard, video, laporan | Demo aplikasi dan kesimpulan |

Semua anggota harus paham seluruh alur karena dosen bisa bertanya silang.

---

## Status Ringkas

| Area | Status | Bukti |
|---|---|---|
| Skema DB + migrasi + repo layer | Selesai | `src/soc_assistant/db/` |
| Normalisasi + ingest idempotent | Selesai | `normalize/`, `ingest/`, `tests/test_normalize_ingest.py` |
| Grouping + window | Selesai | `grouping/`, `tests/test_grouping.py` |
| Enrichment + prompt anti-injection | Selesai | `enrich/`, `triage/prompt.py`, `tests/test_enrich_prompt.py` |
| Klien Ollama + schema + retry | Selesai | `llm/ollama_client.py`, `triage/schema.py`, `tests/test_ollama_client.py` |
| Pelabelan + split stratified | Selesai | `labeling.py`, `tests/test_labeling.py` |
| Evaluasi T1–T4 + baseline + artefak | Selesai | `eval/`, `tests/test_metrics.py`, `tests/test_eval_pipeline.py` |
| Uji prompt injection | Selesai (harness) | `eval/injection.py`, `tests/test_injection.py` |
| API FastAPI (11 endpoint) | Selesai | `api/`, `tests/test_api.py` |
| Dashboard Streamlit (4 tab) | Selesai | `dashboard/app.py` |
| Docker lab + skrip serangan | Selesai (kode), belum dijalankan di mesin ini | `lab/` |
| Dataset nyata ≥400 alert / ≥150 grup | **Belum** — diganti dataset sintetis 549/160 | `data/raw/eve_synthetic.json` |
| Evaluasi LLM skala penuh | Selesai — 2 run penuh test 110 grup; T1 F1 0.8000–0.8163 (on) / 0.5263–0.7556 (off) | `reports/report_full-test.md` |
| Ablasi enrichment on vs off | Selesai — on selalu menaikkan recall & F1; besar selisih bervariasi antar-run | `reports/run_summary.csv` |
| Perbandingan 3 model | **Selesai** — `deepseek-v4.1-flash` F1 0.8000 (FP 2, 14,7 s) · `databyte-m1` F1 0.7143 (FP 8, **5,1 s**, JSON 100%) · `MiniMax-M3` F1 0.6349 (FP 15, 12,4 s, JSON 99,1%); recall ketiganya identik 0.7143 | `EVALUATION.md` §8 Tabel A/A2, `reports/model_comparison.csv`, `reports/REPORT_DATA.md` §4b |
| Laporan akhir + video demo | **Belum** | `REPORT_AND_DEMO.md` |

---

## Fase 0 — Persiapan

- [x] Repo dan struktur folder (`src/` layout)
- [x] `pyproject.toml` (paket editable), `requirements.txt`, `.env.example`, `.gitignore`
- [x] Verifikasi Ollama (`qwen2.5:7b-instruct` tersedia)
- [x] Catat spesifikasi mesin di bagian Catatan Keputusan
- [x] Skrip smoke test satu alert ke Ollama (`scripts/smoke_test.py`)

## Fase 1 — Lab dan Dataset · peran A

- [x] `lab/docker-compose.yml`: DVWA, Suricata (`network_mode: service:dvwa`),
      attacker, benign; network internal `172.28.0.0/24`
- [x] Suricata config + rules lokal (`lab/suricata/`)
- [x] Skrip serangan dengan pengaman subnet + `LAB_ACK`:
      port scan, SQLi, XSS, directory enumeration, brute force,
      prompt injection, trafik benign
- [x] Pencatat `attack_log.jsonl` otomatis di tiap skrip (`_common.sh`)
- [x] Sampel EVE JSON di `data/samples/`
- [x] Modul pelabelan otomatis + penandaan `needs_review` untuk sampel ambigu
- [x] Split `dev` (30%) dan `test` (70%), stratified per `attack_type`
- [x] Dataset sintetis pengganti: **549 alert / 160 grup** (didokumentasikan
      di `LAB_SETUP.md` §7)
- [ ] **Dataset nyata** dari lab: ≥400 alert → ≥150 grup
      *(butuh Docker lab berjalan; belum diverifikasi di mesin ini)*

## Fase 2 — Ingest dan Penyimpanan · peran C

- [x] Skema SQLite + migrasi (`db/schema.sql`, `db/schema.py`)
- [x] Parser EVE JSON → `alerts` (normalisasi, `event_id` SHA1, idempotent)
- [x] Grouping alert → `alert_groups` (identitas `(group_key, first_ts)`)
- [x] Enrichment (asset inventory, korelasi alert, metadata rule)
- [x] Unit test parser, grouping, enrichment, repositori

## Fase 3 — Modul Triase LLM · peran B

- [x] Klien Ollama structured output (JSON schema), retry, timeout
- [x] Prompt v1 sesuai `LLM_SPEC.md`, versi disimpan di `prompts/`
- [x] Validasi Pydantic + penyimpanan respons mentah
- [x] Normalisasi confidence persen (80 → 0.8)
- [x] Guardrail prompt injection + kasus uji injeksi
- [x] Penyetelan prompt hanya pada split dev

## Fase 4 — Backend dan Dashboard · peran C

- [x] Endpoint API (lihat `ARCHITECTURE.md`): groups, triage, feedback,
      eval runs, ingest, stats, health
- [x] Dashboard Streamlit: antrean grup, detail grup, tombol triase,
      feedback analis
- [x] Halaman Evaluasi: metrik, confusion matrix, daftar FP/FN
- [x] Mode replay/ingest untuk demo

## Fase 5 — Evaluasi · peran B

- [x] Hitung baseline rule-based (majority, Suricata severity, category mapping)
- [x] Metrik T1–T4 + bootstrap CI + metrik operasional
- [x] Artefak laporan otomatis (MD, JSON config, CSV, PNG)
- [x] Uji ketahanan prompt injection (harness + 6 kasus)
- [x] Pilot evaluasi LLM: 7 grup dev stratified (semua attack_type)
- [ ] Evaluasi **3 model** pada split test penuh
      (`qwen2.5:7b-instruct`, `llama3.1:8b`, `qwen2.5:3b-instruct`)
- [x] Ablasi penuh `enrichment on` vs `off` pada test set (110 grup)
- [ ] Analisis kualitatif ≥10 FP dan ≥10 FN dari test set penuh
      (tersedia 2 FP + 8 FN T1 pada run terbaru; 16 severity mismatch,
      7 verdict mismatch, dan 1 category mismatch untuk analisis tambahan)
- [x] Grafik/tabel dasar untuk laporan (confusion matrix, error CSV)

## Fase 6 — Deliverable · peran C

- [ ] Laporan akhir (kerangka: `REPORT_AND_DEMO.md`)
- [ ] Rekam + unggah video demo 5–10 menit
- [x] `README.md` cara menjalankan
- [ ] Isi Google Form pengumpulan
- [ ] Gladi bersih seluruh anggota

---

## Risiko dan Mitigasi

| Risiko | Mitigasi |
|---|---|
| Suricata Docker tidak melihat trafik | `network_mode: service:dvwa`; fallback `suricata -r` pada pcap |
| LLM lambat di CPU | Model 3B untuk pengembangan; `limit` stratified untuk pilot; cache per `(group, model, prompt_version)` |
| Label kurang beragam/seimbang | Ulangi skenario langka; laporkan distribusi apa adanya; dataset sintetis menyeimbangkan kelas |
| Keluaran bukan JSON valid | Structured output + retry ≤2 + `valid_json_rate` |
| Overfitting prompt ke test | Tuning hanya di dev; test dijalankan sekali per konfigurasi final |
| Lab/Docker tidak tersedia | Dataset sintetis berlabel ganda yang didokumentasikan eksplisit; pipeline dapat diverifikasi end-to-end |

## Catatan Keputusan

| Tanggal | Keputusan | Alasan |
|---|---|---|
| 2026-11-13 | Struktur folder Fase 0 | Mengikuti `ARCHITECTURE.md` dan `LLM_SPEC.md` |
| 2026-11-13 | Lab infrastructure dibuat | `docker-compose.yml`, skrip serangan, modul pelabelan |
| 2026-11-14 | `normalize` + `ollama_client` jadi implementasi kanonik tunggal | Menghapus duplikasi logika di ingest/triage |
| 2026-11-14 | Identitas grup `(group_key, first_ts)` + unique index | Idempotensi grouping dan replay |
| 2026-11-14 | `source_severity` disimpan integer 1/2/3 | Konsisten dengan EVE Suricata |
| 2026-11-14 | Enrichment `off` menghilangkan field peran/kritikalitas | Ablasi bersih, prompt tanpa kebocoran |
| 2026-11-14 | API di root, CORS lokal saja | Sederhana dan aman untuk demo lokal |
| 2026-11-14 | Dataset sintetis 549/160 sebagai fallback | Docker lab tidak dapat dijalankan di mesin ini; didokumentasikan di `LAB_SETUP.md` §7 |
| 2026-11-14 | Pilot evaluasi `limit` diambil stratified per `gt_attack_type` | 7 grup pertama semuanya `web_sqli`; sampel harus mencakup semua kelas |
| 2026-11-14 | `confidence` menerima 0–1 dan 0–100 | Model lokal kadang mengembalikan persen |
| 2026-11-15 | Paket di-install editable via `pyproject.toml` — **digantikan oleh Docker** | Sempat dipakai agar `python3 -m soc_assistant.*` jalan tanpa `PYTHONPATH=src`; sekarang paket ada di image (`/app/src`) |
| 2026-11-15 | Semua perintah di dokumen memakai Docker Compose — **menggantikan konvensi `.venv/bin/python3`** | Tidak perlu Python/venv di host; CLI dijalankan lewat `docker compose run --rm cli ...` |
| 2026-11-15 | Rule Suricata memakai sumber `any` | Penyerang `172.28.0.10` ada di dalam `HOME_NET`; `$EXTERNAL_NET` tidak pernah cocok |
| 2026-11-15 | DVWA diakses di root + `setup_dvwa.sh` | Image melayani aplikasi di `/`, bukan `/dvwa/`; database perlu dibuat sekali |
| 2026-11-15 | Timeout Ollama default 300 detik | Inference CPU bisa >120 detik saat model dimuat/retry |
| 2026-11-15 | Provider LLM dapat dikonfigurasi (`ollama`/`openai_compat`) | Laptop tidak kuat menjalankan model lokal; API key hanya di `.env`, metadata provider disimpan tanpa kunci |
| 2026-11-15 | Seluruh stack dijalankan lewat `docker compose up -d --build` di root | API/dashboard tidak perlu dijalankan manual; `include` lab + `name: lab` menjaga perintah lab lama tetap berlaku; lab tetap `internal`, app di network `default` |
| 2026-11-15 | `cp -n .env.example .env` → `test -f .env \|\| cp ...` | `cp -n` keluar dengan status 1 saat `.env` sudah ada, sehingga terlihat seperti error |
| 2026-11-15 | Nama artefak injeksi memakai `_artifact_stem()` | Model cloud ber-ID `vendor/model` membuat path bersarang dan `FileNotFoundError` |
| 2026-11-15 | `finish_reason=length` memicu retry dengan `max_tokens` 2× (maks 4096) | Model reasoning cloud bisa menghabiskan jatah token sebelum JSON selesai; dulu tersimpan `valid_json=0` |
| 2026-11-15 | `LLM_NUM_PREDICT` default 600 → 1200 | Mengurangi frekuensi respons terpotong pada provider cloud |
| 2026-11-15 | Rule brute force `count 5` → `count 3` (`rev:2`) | `hydra -f` berhenti setelah login berhasil (±4 request), sehingga alert tidak pernah muncul |
| 2026-11-15 | Langkah 0–10 README diverifikasi ulang end-to-end | Semua perintah Docker-first dijalankan berurutan sampai `pytest` (118 lulus) |
| 2026-11-18 | Expected `_artifact_stem("deepseek-v4.1-flash")` = `injection_deepseek-v4.1-flash` | Commit `cdc29a2` menghapus prefix vendor pada ID model, tetapi expected test masih `injection_deepseek_deepseek-...`; fungsi sudah benar, test yang disesuaikan |
| 2026-11-18 | Pelabelan memilih **run terdekat** (jarak → irisan → waktu mulai), bukan run paling awal | Label lama salah saat skrip berjalan berdekatan: alert XSS/login menempel ke run SQLi, directory enum menempel ke port scan. Dua test regresi ditambahkan di `tests/test_labeling.py` |
| 2026-11-18 | Evaluasi final skala penuh dijalankan pada **110 grup test** (sintetis) dengan `deepseek-v4.1-flash`, enrichment on/off, dua kali | Run 1: F1 0.8163 (on) / 0.7556 (off). Run 2: 0.8000 / 0.5263. Arah ablasi konsisten (on lebih baik), besar selisih tidak stabil karena provider cloud tanpa `seed` — dilaporkan sebagai rentang |
| 2026-11-18 | `execute.sh` + `scripts/build_report_data.py` menjadi jalur utama produksi data laporan | Satu perintah dari data mentah sampai `reports/REPORT_DATA.md`; artefak lama dicadangkan ke `data/backup/<timestamp>/` sebelum reset |
| 2026-11-18 | Perbandingan model masuk `execute.sh --compare-models` dan `--db` | `model_comparison.csv` kini menyimpan `provider`, `model`, `enrichment` agar dua model/provider bisa dibedakan; hasil diringkas di `REPORT_DATA.md` §4b (hanya run split test + enrichment on). Diuji end-to-end dengan DB terpisah (`--db`) agar artefak final tidak tercemar |
| 2026-11-19 | Pembanding = `databyte-m1` + `MiniMax-M3`, bukan model lokal | Ollama dinilai terlalu berat. Uji 1 alert per model: `databyte-m1` 6,7 s (JSON valid 1×), `MiniMax-M3` 7,6 s (valid 1×); `muse-spark-1.2/1.3-contributor` gagal JSON 3× (`valid_json=0`) sehingga tidak layak; `hy4-flash-free` butuh retry (tier free); `MiniMax-M3.1-Flash` lebih lambat dari M3; `mimo-v2.6-flash` 23,5 s. Billing DataByte berbasis kuota, bukan saldo rupiah |

### Spesifikasi Mesin

- **OS**: macOS (Darwin)
- **Python**: 3.14.4
- **RAM**: 16 GB
- **GPU/VRAM**: tidak ada (inferensi CPU)
- **Ollama**: berjalan lokal; `qwen2.5:7b-instruct` tersedia
- **Latensi inferensi terukur**: ~45–180 s/grup saat model hangat; panggilan
  pertama lebih lambat karena model dimuat, retry bisa menambah beberapa menit.
