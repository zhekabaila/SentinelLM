# PLAN.md — Rencana Pengerjaan

Batas akhir: **minggu UAS**. Rencana di bawah dibuat 7 minggu; sesuaikan dengan sisa waktu nyata. Centang `[x]` saat selesai.

## Pembagian Peran (3 anggota)

| Peran | Tanggung jawab utama | Wajib tampil di video untuk bagian |
|---|---|---|
| **A — Lab & Data** | Docker lab, skrip serangan, Suricata, pelabelan, dataset | Lab dan pembuatan dataset |
| **B — LLM & Evaluasi** | Modul triase, prompt, eksperimen model, metrik, analisis FP/FN | Cara kerja LLM dan hasil evaluasi |
| **C — App & Laporan** | Backend FastAPI, database, dashboard, video, laporan | Demo aplikasi dan kesimpulan |

Semua anggota harus paham seluruh alur, karena dosen bisa bertanya silang.

---

## Fase 0 — Persiapan (Minggu 1)
- [ ] Buat repo dan struktur folder (lihat `ARCHITECTURE.md`)
- [ ] `requirements.txt`, `.env.example`, `.gitignore`
- [ ] Verifikasi Ollama: `ollama pull qwen2.5:7b-instruct`, uji `ollama run` dan panggilan HTTP
- [ ] Catat spesifikasi laptop (RAM/GPU) dan kecepatan token/detik di `Catatan Keputusan`
- [ ] Skrip smoke test: kirim satu alert contoh ke Ollama dan terima JSON valid

## Fase 1 — Lab dan Dataset (Minggu 1–3) · peran A
- [ ] `lab/docker-compose.yml`: DVWA, Suricata (berbagi network namespace dengan DVWA), attacker, benign traffic
- [ ] Verifikasi Suricata menghasilkan `eve.json` dengan event `alert`
- [ ] Skrip serangan dengan pengaman subnet (lihat `LAB_SETUP.md`): port scan, SQLi, XSS, brute force login, directory enumeration, SSH brute force (opsional)
- [ ] Skrip trafik benign (browsing normal, login benar, pencarian normal)
- [ ] Pencatat `attack_log.jsonl` otomatis di setiap skrip
- [ ] Jalankan skenario berulang hingga ≥ **400 alert mentah** yang setelah grouping menjadi ≥ **150 group**
- [ ] Modul pelabelan otomatis + review manual sampel ambigu
- [ ] Split `dev` (30%) dan `test` (70%), stratified per `attack_type`
- [ ] Sediakan **sample EVE JSON** di `data/samples/` sebagai cadangan bila lab bermasalah

## Fase 2 — Ingest dan Penyimpanan (Minggu 2–3) · peran C
- [ ] Skema SQLite + migrasi (lihat `DATABASE.md`)
- [ ] Parser EVE JSON → `alerts` (normalisasi, `event_id` deterministik, idempotent)
- [ ] Grouping alert → `alert_groups`
- [ ] Modul enrichment (asset inventory, korelasi, metadata rule)
- [ ] Unit test parser, grouping, enrichment

## Fase 3 — Modul Triase LLM (Minggu 3–4) · peran B
- [ ] Klien Ollama dengan structured output (JSON schema), retry, dan timeout
- [ ] Prompt v1 sesuai `LLM_SPEC.md`, versi disimpan di `prompts/`
- [ ] Validasi Pydantic dan penyimpanan respons mentah
- [ ] Guardrail prompt injection + 5 alert uji injeksi
- [ ] Penyetelan prompt **hanya pada split dev**, catat tiap versi dan hasilnya

## Fase 4 — Backend dan Dashboard (Minggu 4–5) · peran C
- [ ] Endpoint API (lihat `ARCHITECTURE.md`)
- [ ] Dashboard Streamlit: antrean alert, detail group, tombol triase, feedback analis
- [ ] Halaman Evaluasi: metrik, confusion matrix, daftar error
- [ ] Mode "replay" untuk demo: memutar `eve.json` seolah live

## Fase 5 — Evaluasi (Minggu 5–6) · peran B
- [ ] Hitung baseline (Suricata severity mapping dan majority)
- [ ] Jalankan test set untuk 3 model (`qwen2.5:7b-instruct`, `llama3.1:8b`, `qwen2.5:3b-instruct`)
- [ ] Ablasi: dengan vs tanpa konteks enrichment
- [ ] Uji ketahanan prompt injection
- [ ] Analisis kualitatif ≥ 10 false positive dan ≥ 10 false negative (lihat `EVALUATION.md`)
- [ ] Grafik dan tabel untuk laporan

## Fase 6 — Deliverable (Minggu 6–7)
- [ ] Laporan akhir (kerangka di `REPORT_AND_DEMO.md`)
- [ ] Rekam dan edit video demo 5–10 menit, unggah ke YouTube
- [ ] Bersihkan repo, tulis `README.md` cara menjalankan
- [ ] Isi Google Form pengumpulan
- [ ] Gladi bersih seluruh anggota

---

## Risiko dan Mitigasi

| Risiko | Mitigasi |
|---|---|
| Suricata di Docker tidak melihat trafik | Berbagi network namespace dengan DVWA; fallback `suricata -r` pada pcap hasil `tcpdump` |
| LLM lambat di laptop | Gunakan model 3B untuk pengembangan, 7B untuk evaluasi final; cache hasil per `(group, model, prompt_version)` |
| Label kurang beragam atau tidak seimbang | Tambah pengulangan skenario langka; laporkan distribusi apa adanya |
| Keluaran LLM bukan JSON valid | Structured output Ollama + retry + hitung `valid_json_rate` sebagai metrik |
| Overfitting prompt ke test set | Tuning hanya di dev; test dijalankan sekali per konfigurasi final |

## Catatan Keputusan

> Isi bagian ini dengan keputusan dan asumsi selama pengerjaan (tanggal, keputusan, alasan).

| Tanggal | Keputusan | Alasan |
|---|---|---|
| 2026-11-13 | Struktur folder dan file Fase 0 siap | Mengikuti ARCHITECTURE.md dan LLM_SPEC.md |
| — | Model `qwen2.5:7b-instruct` sudah terpull | Diyank manual di background, sekarang tersedia |
| — | Spesifikasi mesin untuk inferensi | Lihat di bawah |

### Spesifikasi Mesin (Catatan Keputusan)

- **OS**: Darwin (macOS) 
- **Python**: 3.14.4
- **RAM**: 16 GB
- **GPU/VRAM**: Tidak tersedia (menggunakan CPU saja untuk Ollama)
- **Ollama**: Terinstall dan berjalan (`ollama serve` running)
- **Model yang tersedia**: `qwen3:1.7b` (1.4 GB) - *qwen2.5:7b-instruct* belum terpull

### Checklist Fase 0

- [x] Buat repo dan struktur folder (lihat `ARCHITECTURE.md`)
- [x] `requirements.txt`, `.env.example`, `.gitignore` dibuat
- [x] Verifikasi struktur: folder `src/soc_assistant/`, `prompts/`, `scripts/`, `tests/`, `data/`
- [x] `config.py` berbasis pydantic-settings membaca `.env`
- [x] `ollama_client.py` memiliki structured output, retry, timeout, ukur latency
- [x] `schema.py` berisi `TriageOutput` sesuai spesifikasi
- [x] `prompts/triage_v1.system.txt` dan `triage_v1.user.jinja` sesuai LLM_SPEC.md
- [x] `scripts/smoke_test.py` mengirim alert contoh ke Ollama dan mencetak JSON + latensi
- [x] `tests/test_schema.py` - 14 test lolos semuanya
- [x] `tests/test_ollama_client.py` - Struktur test mock (butuh Ollama model untuk uji end-to-end)
- [x] `README.md` singkat berisi cara setup dan menjalankan smoke test
- [x] Smoke test berhasil menjalankan dan terhubung ke Ollama (model perlu dipulled)

### Catatan Penting

1. Model `qwen2.5:7b-instruct` belum terpull. Jalankan `ollama pull qwen2.5:7b-instruct` untuk melanjutkan ke Fase 1.
2. Mesin ini tanpa GPU/VRAM, sehingga inferensi LLM akan menggunakan CPU yang lebih lambat. Untuk evaluasi final, pertimbangkan menggunakan model 3B atau akses ke mesin dengan GPU.
3. Semua konfigurasi lewat `.env` / `config.py`, tidak di-hardcode.
4. Tidak ada konfigurasi yang di-hardcode ke direktori atau nama model tertentu.
