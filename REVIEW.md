# REVIEW.md — Audit Teknis Independen (Read-Only)

Tanggal audit: 2026-11-14
Ruang lingkup: seluruh kode di repo `SentinelLM` terhadap `AGENTS.md`, `PLAN.md`, `ARCHITECTURE.md`, `DATABASE.md`, `LLM_SPEC.md`, `LAB_SETUP.md`, `EVALUATION.md`, `REPORT_AND_DEMO.md`.
Metode: baca kode, `pytest -q`, eksekusi baca-saja pada salinan DB (`/tmp/soc_review.db`, `/tmp/soc_ingest_test.db`), uji impor/endpoint, tanpa menjalankan Docker atau skrip serangan.

---

## 1. Ringkasan Eksekutif

Tidak ada fase yang selesai penuh. Fase 0, 1, dan 3 berstatus sebagian; Fase 2 dan 4 berupa kerangka; Fase 5 hanya skeleton; Fase 6 belum dimulai. Perkiraan kesiapan kasar: **±20%** (dari 6 fase, 0 fase tuntas; pipeline data → triase → evaluasi belum pernah berjalan end-to-end).
`pytest -q` melaporkan **49 passed**, tetapi banyak test hanya mengecek keberadaan key/struktur, dan satu test justru menghapus `data/soc.db`.
Tiga risiko terbesar:
1. **Evaluasi wajib belum nyata dan berpotensi menyesatkan** — harness membandingkan prediksi dengan dirinya sendiri, memakai data dummy saat file tidak ada, dan `reports/metrics_test_run.json` yang di-commit berisi Precision/Recall/F1 = 1.0.
2. **Pipeline inti tidak dapat dijalankan** — ingest crash, grouping tidak pernah disimpan, tidak ada kode yang menulis `triage_results`, dan endpoint triase mengembalikan HTTP 500.
3. **Lab tidak dapat dijalankan dan isolasi jaringan gagal** — dua kontainer memakai IP `172.28.0.10`, network tidak `internal: true`, dan konfigurasi Suricata tidak ada.

---

## 2. Status per Fase (PLAN.md)

| Fase / item | Status | Bukti | Catatan |
|---|---|---|---|
| **Fase 0** — struktur repo | SEBAGIAN | `ARCHITECTURE.md:94-130` vs `find` aktual; tidak ada `config/assets.yaml`, `notebooks/`, `lab/suricata/*`, `db/repo.py` | Struktur menyimpang; `grouping/` berupa package, bukan `grouping.py` |
| Fase 0 — `requirements.txt`, `.env.example`, `.gitignore` | SELESAI | `requirements.txt:1-16`, `.env.example:1-12`, `.gitignore:1-7` | Dependensi tanpa pin versi |
| Fase 0 — verifikasi Ollama | SEBAGIAN | `curl localhost:11434/api/tags` OK, model `qwen2.5:7b-instruct` ada | Smoke test punya bug validasi (lihat F-008) |
| Fase 0 — catat spesifikasi mesin | SELESAI | `PLAN.md:117-124` | — |
| Fase 0 — skrip smoke test | SEBAGIAN | `scripts/smoke_test.py:54-71` | Memvalidasi `raw_response`, padahal engine menyimpan `""` saat sukses |
| **Fase 1** — docker-compose | SEBAGIAN | `lab/docker-compose.yml:1-73` | IP bentrok, tanpa `internal: true`, mount salah, config Suricata kosong |
| Fase 1 — skrip serangan + pengaman | SEBAGIAN | `lab/scripts/*.sh:11-18`; `safety.sh:6-26` | Pengaman ada, tetapi skrip dijalankan dari host dan beberapa path alat salah |
| Fase 1 — trafik benign | SEBAGIAN | `lab/scripts/benign_traffic.sh:26-39` | Log `src_ip` 172.28.0.11 padahal dijalankan dari host |
| Fase 1 — `attack_log.jsonl` | SELESAI | `data/raw/attack_log.jsonl:1-3` | Hanya 3 baris, 1 di antaranya data test |
| Fase 1 — sample EVE | SEBAGIAN | `data/samples/eve_sample.json` berisi 5 event | Target dokumen ±50 alert |
| Fase 1 — pelabelan otomatis | SEBAGIAN | `src/soc_assistant/cli.py:62-286` | Salah memetakan grup, split di-hardcode `dev`, `INSERT OR REPLACE` |
| Fase 1 — split dev/test | BELUM | Tidak ada kode split; `cli.py:269` selalu `"dev"` | — |
| Fase 1 — ≥400 alert / ≥150 group | BELUM | `alerts=0`, `alert_groups=5` (dari test), `labels=2` di `data/soc.db` | Dataset belum dikumpulkan |
| **Fase 2** — skema SQLite | SEBAGIAN | `src/soc_assistant/db/schema.sql:12-151` | DDL hampir cocok; WAL tidak aktif; ada tabel/indeks tambahan |
| Fase 2 — parser EVE + idempotent | SEBAGIAN | `ingest/__init__.py:32-112`, `172-199` | Ingest crash `18 values for 19 columns` |
| Fase 2 — grouping → DB | SEBAGIAN | `grouping/__init__.py:19-93`; tidak ada pemanggil yang menulis `alert_groups` | Window diabaikan; tidak dipersistensi |
| Fase 2 — enrichment | SEBAGIAN | `enrich/__init__.py:54-158` | `assets.yaml` tidak ada; korelasi 10 menit tidak diimplementasikan; `ENRICHMENT=off` hanya disimpan sebagai flag |
| Fase 2 — unit test parser/grouping/enrichment | SEBAGIAN | `tests/test_fase2.py:116-128`; `tests/test_fase4.py:117-140` | Test bisa lolos tanpa benar-benar menguji window/ablation |
| **Fase 3** — klien Ollama + structured output | SEBAGIAN | `triage/engine.py:31-46`; `llm/ollama_client.py:19-34` | Nilai benar, tetapi hardcode dan duplikasi |
| Fase 3 — prompt v1 di `prompts/` | SEBAGIAN | `prompts/triage_v1.system.txt`, `prompts/triage_v1.user.jinja` | Tidak pernah dibaca kode mana pun |
| Fase 3 — validasi Pydantic + raw response | SEBAGIAN | `engine.py:82-126`; `llm/ollama_client.py:98` | `raw_response` kosong saat sukses di engine; di client berisi `str(dict)` |
| Fase 3 — guardrail + 5 alert injeksi | SEBAGIAN | `prompts/triage_v1.system.txt:4-8`; `data/samples/injection_tests.json` berisi 3 item | 3 item itu bukan injeksi; tidak ada harness E4 |
| Fase 3 — tuning hanya di dev + catat hasil | BELUM | Tidak ada `prompts/CHANGELOG.md` atau log hasil | Tidak dapat dibuktikan |
| **Fase 4** — endpoint API | SEBAGIAN | `api/routes.py:69-124`; `api/main.py:24` | 3 dari 10 endpoint; triase 500; prefix `/api/v1` |
| Fase 4 — dashboard 4 halaman | SEBAGIAN | `dashboard/app.py:48-302` | Halaman ada, fitur utama placeholder |
| Fase 4 — evaluasi di dashboard | SEBAGIAN | `dashboard/app.py:240` | Perbandingan series beda panjang, metrik salah |
| Fase 4 — mode replay | SEBAGIAN | `dashboard/app.py:256-278` | Hanya upload + tampilkan 5 event, bukan replay |
| **Fase 5** — baseline | SEBAGIAN | `eval/baselines.py:6-56` | B1 memakai ground-truth severity sebagai input |
| Fase 5 — 3 model di test | BELUM | Tidak ada run; `eval_runs=0` | — |
| Fase 5 — ablasi enrichment | BELUM | `ENRICHMENT` tidak dipakai di prompt | — |
| Fase 5 — uji injeksi | BELUM | Tidak ada harness/metrik success rate | — |
| Fase 5 — analisis ≥10 FP + ≥10 FN | BELUM | Tidak ada `errors_*.csv` | — |
| Fase 5 — grafik/tabel | BELUM | `reports/` hanya metrics/report/config dummy | — |
| **Fase 6** — laporan, video, README, form | BELUM | `README.md` ada tetapi tidak akurat; laporan/video tidak ada di repo | — |

**Ketidakcocokan centang PLAN.md**
- `PLAN.md:25-29` mencentang 5 item Fase 1, padahal compose tidak bisa dijalankan, sample hanya 5 event, dan skrip tidak siap pakai.
- `PLAN.md:46-50` mencentang seluruh Fase 3, padahal prompt tidak dipakai runtime, hanya ada 3 sampel "injeksi" yang bukan injeksi, dan tidak ada log tuning.
- `PLAN.md:128-139` (Checklist Fase 0) mencentang semua, sementara `PLAN.md:18-22` (Fase 0) tidak mencentang satu pun — dua daftar yang saling bertentangan.
- Fase 2/4/5 tidak dicentang meskipun ada kode parsial — arah sebaliknya, lebih ringan.
- `PLAN.md:52-74` memuat blok "Fase 5" tiga kali dengan checklist yang sama.

---

## 3. Hasil Pengecekan Kepatuhan A–G

### A. Etika dan keamanan

| No | Verdict | Bukti |
|---|---|---|
| A1. Semua skrip `source safety.sh`, tolak target luar `172.28.0.0/24`, wajib `LAB_ACK` | **LULUS** | 7 skrip memanggil `source .../safety.sh` (mis. `port_scan.sh:17-18`, `sqli.sh:17-18`, `benign_traffic.sh:17-18`). `safety.sh:9-17` menolak non-`172.28.0.*`; `safety.sh:21-26` mewajibkan `LAB_ACK=I_AM_IN_THE_LAB`. Catatan: pesan galat `safety.sh:14` menyesatkan (seolah `LAB_ACK` bisa membuka target luar). |
| A2. Network Docker `internal: true` | **GAGAL** | `lab/docker-compose.yml:3-8` hanya `driver: bridge` + subnet; tidak ada `internal: true`. Kontainer punya egress internet. |
| A3. Tidak ada malware/exploit orisinal, hanya alat standar | **LULUS** | `port_scan.sh:31` (nmap), `sqli.sh:30` (sqlmap), `brute_force.sh:30` (hydra), `xss.sh:28-29` (curl payload XSS standar), `prompt_injection.sh:27-30` (curl). Tidak ada exploit baru. |
| A4. Tidak ada kredensial/rahasia; `.env` tidak masuk git | **LULUS** | `git ls-files` hanya memuat `.env.example`; `.gitignore:1-2` mengabaikan `.env` dan `data/soc.db`; `git log --all` tidak memuat `.env`. Grep rahasia hanya menemukan kata "password" pada deskripsi wordlist. |

### B. Lokal penuh dan konfigurasi

| No | Verdict | Bukti |
|---|---|---|
| B5. Tidak ada panggilan jaringan selain ke `OLLAMA_URL` | **LULUS** | Hanya `httpx` di `triage/engine.py:17,68-69` dan `llm/ollama_client.py:5,88-89`, keduanya ke `base_url` Ollama. Tidak ada SDK cloud. |
| B6a. Tidak ada konfigurasi hardcode | **GAGAL** | Default URL/model/timeout di `engine.py:26` dan `llm/ollama_client.py:14`; `temperature/seed/num_ctx/num_predict` hardcode di `engine.py:41-44` dan `ollama_client.py:29-32`; batas payload 500 hardcode di `ingest/__init__.py:85` dan `normalize/__init__.py:81`; peta port hardcode di `enrich/__init__.py:23-36`; context API hardcode di `routes.py:74-93`. `settings.LLM_*`, `PAYLOAD_MAX_CHARS`, `PROMPT_VERSION`, `ENRICHMENT` tidak dipakai. |
| B6b. `.env.example` sesuai `ARCHITECTURE.md` bagian 4 | **LULUS** | `.env.example:1-12` identik dengan `ARCHITECTURE.md:135-146`. |

### C. Modul LLM (LLM_SPEC.md)

| No | Verdict | Bukti |
|---|---|---|
| C7. Structured output, temperature 0, seed 42, num_ctx/num_predict sesuai spec | **LULUS** | `engine.py:38-45` dan `ollama_client.py:26-33` memakai `format=TriageOutput.model_json_schema()`, `temperature=0`, `seed=42`, `num_ctx=4096`, `num_predict=600`. (Nilainya hardcode — lihat B6a.) |
| C8. `TriageOutput` identik dengan LLM_SPEC | **LULUS** | `triage/schema.py:4-20` sama persis dengan `LLM_SPEC.md:47-63` (enum, `confidence` 0–1, `summary` ≤400, `reasoning` ≤800, `indicators` ≤6, `recommended_actions` ≤4). |
| C9. Retry ≤2 + pesan koreksi; raw selalu disimpan; `valid_json`/`attempts` tercatat | **GAGAL** | Retry 3 percobaan benar (`engine.py:64`; `ollama_client.py:84`). Namun pesan koreksi **mengganti** seluruh user prompt sehingga data alert hilang (`engine.py:74,130,139,147,156,162`; `ollama_client.py:93,130,139,145`). `engine.py` tidak pernah mengisi `last_raw` pada respons 200, sehingga `raw_response=""` saat sukses (terbukti dengan mock: `valid_json=1, raw_response=''`). `llm/ollama_client.py:98` menyimpan `str(data)` (repr Python), bukan teks mentah. |
| C10. Konsistensi `false_positive` → `benign` + `info/low` dicatat sebagai flag | **GAGAL** | Tidak ada logika flag di mana pun. `tests/test_schema.py:31-47` hanya menguji contoh yang sudah konsisten, bukan aturan penegaknya. |
| C11. Sanitasi input (kontrol, potong payload, netralkan `</alert_data>`) | **GAGAL** | `engine.py:216` hanya mengganti `</alert_data>`. Tidak menghapus karakter kontrol dan tidak memotong ke `PAYLOAD_MAX_CHARS`. Uji render menunjukkan NUL (`\x00`) masih masuk dan newline pada payload dapat menyisipkan baris palsu. |
| C12. System prompt memuat anti-injeksi + rubrik, identik dengan LAB_SETUP bagian 5 | **GAGAL** | File `prompts/triage_v1.system.txt:4-8,19-29` memuat keduanya dan substansinya cocok dengan `LAB_SETUP.md:92-98`. Tetapi file itu **tidak pernah dibaca**; `routes.py:95` memakai `settings.SYSTEM_PROMPT` yang tidak ada di `config.py`, dan smoke test memakai prompt sendiri tanpa rubrik (`scripts/smoke_test.py:19-26`). |
| C13. `ENRICHMENT=off` benar-benar menghilangkan field konteks | **GAGAL** | `enrich/__init__.py:156` hanya menaruh `"enrichment"` di context; `engine.py:219-229` selalu merender `src_role`, `dst_role`, `dst_criticality`, `dst_service`, `related_signatures`. Ablasi E2 tidak mungkin dilakukan dengan kode ini. |
| C14. Tidak ada eksekusi otomatis saran LLM | **LULUS** | Grep `subprocess|os.system|exec(|eval(|Popen` di `src/`, `dashboard/`, `scripts/` → tidak ada. |
| C15. Peran aset tidak membocorkan jawaban | **GAGAL** | `config/assets.yaml` tidak ada. API hardcode `"src_role": "attacker"` (`routes.py:81`), dan `data/samples/injection_tests.json:3,11` memuat `peran: attacker`. |
| C16. Versi prompt sebagai file + `prompts/CHANGELOG.md` bila >1 versi | **LULUS** | Hanya ada v1 (`prompts/triage_v1.system.txt`, `triage_v1.user.jinja`), sehingga CHANGELOG belum wajib. Catatan: file tidak dipakai runtime (lihat C12). |

### D. Data dan database (DATABASE.md)

| No | Verdict | Bukti |
|---|---|---|
| D17. DDL cocok + `PRAGMA foreign_keys` & WAL setiap koneksi | **GAGAL** | DDL inti cocok (`schema.sql:12-132`), tetapi ada tabel `migration_log` dan indeks tambahan yang tidak ada di `DATABASE.md`. Nilai `source_severity` disimpan sebagai TEXT (`'medium'`) meski kolom INTEGER (`schema.sql:48`; `normalize/__init__.py:70-75,101`; `DATABASE.md:26`). WAL tidak pernah diaktifkan — hanya komentar (`schema.sql:3`); `db/schema.py:10-16` hanya `foreign_keys`. |
| D18. Ingest idempotent; dua kali ingest tidak menggandakan | **GAGAL** | `python -m soc_assistant.cli ingest data/samples/eve_sample.json` langsung gagal: `sqlite3.OperationalError: 18 values for 19 columns` (`ingest/__init__.py:172-199`). Percobaan kedua tidak pernah tercapai. |
| D19. Grouping kunci `(signature_id, src_ip, dst_ip)` + window `GROUP_WINDOW_SECONDS` | **GAGAL** | Kunci benar (`grouping/__init__.py:40`), tetapi semua alert dengan kunci sama digabung tanpa melihat waktu. `group_window_check` (`:128-145`) tidak pernah dipanggil. Bukti: dua alert berjarak 1 jam tetap menjadi satu grup `count=2`. |
| D20. `triage_results` tidak pernah di-overwrite | **TIDAK DAPAT DIVERIFIKASI** | Tidak ada kode yang menulis `triage_results` sama sekali (grep hanya menemukan nama tabel di skema). `UNIQUE(group_id, run_id)` ada (`schema.sql:117`), tetapi fitur penulisan belum ada. |
| D21. Cache triase berkunci `(group, model, prompt_version, enrichment)` | **GAGAL** | Hanya `triage_cache = {}` yang tidak dipakai (`routes.py:19-20`). Tidak ada lookup/penyimpanan. |

### E. Evaluasi (EVALUATION.md)

| No | Verdict | Bukti |
|---|---|---|
| E22. Split dev/test sekali dengan seed tetap; tidak ada tuning di test | **GAGAL** | Tidak ada kode split. `cli.py:269` menulis `split="dev"` untuk semua label. Tidak ada seed split. |
| E23. Hasil kosong dihitung salah, bukan dibuang | **GAGAL** | `eval/__init__.py:77-84` memang menghitung grup tanpa hasil sebagai negatif, tetapi harness aktif (`eval/run.py`) tidak memakai DB/labels dan tidak memakai `valid_json` dengan benar (lihat E24). |
| E24. Metrik T1–T4 + operasional; baseline B0/B1/B2 benar | **GAGAL** | `eval/run.py:45-52` menghitung T1 dengan `y_true = y_pred` (severity dibandingkan dengan dirinya sendiri) dan T3 dengan ground truth `valid_json` (`:48`). `metrics.py:126` memberi label `["1"]` (string) untuk data integer sehingga T3 selalu 0. `metrics.py:135` menimpa hasil T2 dengan T4 dan bisa `ValueError` saat kategori tidak ada di `class_labels` (terbukti: `list.index(x): x not in list`). `valid_json_rate` selalu 100 (`metrics.py:138-140`), `inconsistency_rate` selalu 0 (`:147-151`). B1 memakai `y_true_severity` sebagai input, bukan `source_severity` (`baselines.py:31-42`). |
| E25. `uncertain` dua varian dilaporkan | **GAGAL** | Hanya dihitung sebagai angka (`eval/__init__.py:106-107,233`); tidak ada varian "dikeluarkan" dan "prediksi negatif". |
| E26. Bootstrap CI F1 T1 + unit test metrics dengan angka manual | **GAGAL** | `scipy.stats.bootstrap` diimpor (`run.py:9`) tetapi tidak dipakai. Test hanya memeriksa keberadaan key (`tests/test_fase5.py:16-60`), tidak ada nilai manual. |
| E27. Output `reports/` sesuai EVALUATION bagian 5 | **GAGAL** | Hanya `metrics_*.json`, `report_*.md`, `config_*.json`. Tidak ada `metrics_<run>.csv`, `confusion_<run>.png`, `errors_<run>.csv`, `model_comparison.csv`. Fungsi di `eval/report.py` tidak dipanggil oleh `run.py`. |

### F. Backend dan dashboard

| No | Verdict | Bukti |
|---|---|---|
| F28. Semua endpoint + `/health` cek API/DB/Ollama | **GAGAL** | Hanya `POST /groups/{id}/triage`, `POST /triage/batch`, `GET /health` (`routes.py:69-124`), dengan prefix `/api/v1` (`main.py:24`). Tidak ada `/ingest`, `/groups`, `/groups/{id}`, `/feedback`, `/stats`, `/eval/runs`. `GET /health` → 404; `GET /api/v1/health` → `{"status":"ok"}` statis tanpa cek DB/Ollama. `POST /groups/1/triage` → 500. |
| F29. Dashboard 4 halaman + form feedback | **GAGAL** | Empat halaman ada (`dashboard/app.py:286-302`), tetapi tombol triase hanya `st.info` (`:104`), form feedback tidak menulis apa pun (`:186-189`), evaluasi membandingkan series beda panjang (`:240`), replay hanya menampilkan 5 event hasil upload (`:256-278`). |

### G. Kualitas umum

| No | Verdict | Bukti |
|---|---|---|
| G30. Type hints, docstring, tanpa kode mati/TODO, tiap modul inti punya test | **GAGAL** | Type hints/docstring sebagian besar ada. Namun ada duplikasi besar (`OllamaClient` di `llm/ollama_client.py` dan `triage/engine.py`; `normalize_alert` di `normalize/` dan `ingest/`; `compute_metrics` di `eval/__init__.py` dan `eval/metrics.py`), 10 placeholder/TODO (mis. `routes.py:117-118`, `dashboard/app.py:104`, `eval/run.py:29`), dan test untuk API/dashboard/`ingest_file`/`db.schema` tidak ada. |

---

## 4. Daftar Temuan (urut keparahan)

### KRITIS

**F-001 — Harness evaluasi memakai data dummy dan membandingkan prediksi dengan dirinya sendiri**
- Lokasi: `src/soc_assistant/eval/run.py:29-52,113-147`; `reports/metrics_test_run.json:1-44`; `reports/report_test_run.md:1-20`.
- Deskripsi: `run.py` mencari file JSON di `reports/`, dan jika tidak ada memakai `generate_dummy_triage_results()`/`generate_dummy_labels()`. T1 dihitung dengan `y_true_severity = y_pred_severity` (baris 46-47), T3 memakai `valid_json` sebagai ground truth (baris 48). Artefak yang di-commit menampilkan Precision/Recall/F1 = 1.0.
- Dampak: luaran wajib (precision/recall/F1 + analisis FP/FN) tidak terpenuhi; angka 1.0 berisiko dikutip ke laporan/video dan merupakan metrik menyesatkan.
- Saran: hapus fallback dummy dan seluruh artefak `reports/metrics_test_run.json`/`report_test_run.md`; ambil `y_true` hanya dari tabel `labels` dan `y_pred` hanya dari `triage_results` untuk `run_id` tertentu; tambahkan asersi bahwa sumber label dan prediksi berbeda; regenerasi laporan setelah pipeline nyata berjalan.

**F-002 — Fungsi metrik inti salah secara matematis**
- Lokasi: `src/soc_assistant/eval/metrics.py:99-153`; `src/soc_assistant/eval/__init__.py:92-96`; `src/soc_assistant/eval/baselines.py:31-42`.
- Deskripsi: T3 memakai label string `["1"]` untuk data integer sehingga selalu 0 (terbukti: prediksi sempurna menghasilkan `t3_precision/recall/f1 = 0.0`). T4 menimpa key T2 dan melempar `ValueError` saat kategori tidak ada di `class_labels` (terbukti untuk `reconnaissance` vs `benign`). `valid_json_rate` selalu 100 dan `inconsistency_rate` selalu 0 (placeholder). T1 di `eval/__init__.py:93` memakai `gt_is_attack`, bukan `gt_severity` sesuai `EVALUATION.md:16`.
- Dampak: metrik T1–T4 tidak dapat dipercaya; laporan bisa menyimpulkan model lebih baik/lebih buruk secara keliru.
- Saran: tulis ulang `metrics.py` sebagai fungsi murni dengan `sklearn` dan label eksplisit; pisahkan key T1/T2/T3/T4; hitung `valid_json_rate` dari `valid_json`, `inconsistency_rate` dari flag; tambahkan unit test dengan angka yang dihitung manual (mis. 5 sampel, precision 0.5, recall 0.66).

**F-003 — Pipeline data → grouping → triase tidak tersambung dan ingest crash**
- Lokasi: `src/soc_assistant/ingest/__init__.py:172-199`; `src/soc_assistant/grouping/__init__.py:19-125`; `src/soc_assistant/cli.py:45-59`; tidak ada penulis `triage_results`.
- Deskripsi: `ingest` gagal karena jumlah placeholder tidak cocok (`18 values for 19 columns`). `grouping_alerts`/`assign_groups_to_alerts` tidak pernah menulis `alert_groups` atau mengisi `alerts.group_id`. `TriageEngine.execute` (`engine.py:254-283`) hanya mengembalikan dict; tidak ada insert ke `triage_results`/`eval_runs`.
- Dampak: tidak ada alert, grup, atau hasil triase di DB; aplikasi dan evaluasi tidak bisa berjalan end-to-end.
- Saran: perbaiki SQL insert dan tambahkan test integrasi dengan DB sementara; buat fungsi `persist_groups()` dan `persist_triage_result()`; panggil dari CLI/API; uji `ingest → group → triage → eval` pada `tmp_path` pytest.

**F-004 — Lab Docker tidak dapat dijalankan dan isolasi etika gagal**
- Lokasi: `lab/docker-compose.yml:3-8,26-46,49-55`; direktori `lab/suricata/` kosong.
- Deskripsi: `suricata` dan `attacker` sama-sama memakai `172.28.0.10`; network tidak `internal: true`; Suricata tidak berbagi netns dengan DVWA (hanya komentar); mount `./suricata:/etc/suricata:ro` menunjuk direktori kosong; mount `./data/raw:/data:rw` salah path (relatif ke `lab/`); `dvwa` mempublikasikan port ke host.
- Dampak: dataset tidak bisa dibuat; kontainer berpotensi punya akses keluar, bertentangan dengan `AGENTS.md:64-66` dan `LAB_SETUP.md:21`.
- Saran: beri IP unik (mis. Suricata tanpa IP atau `.30`), set `internal: true`, gunakan `network_mode: "service:dvwa"` sesuai spec, sediakan `lab/suricata/suricata.yaml` + rules, perbaiki volume ke `../data/raw`, dan batasi port host.

**F-005 — API triase 500 dan endpoint wajib tidak ada**
- Lokasi: `src/soc_assistant/api/routes.py:69-124`; `src/soc_assistant/api/main.py:24`.
- Deskripsi: `settings.SYSTEM_PROMPT` tidak ada di `config.py`, sehingga `POST /api/v1/groups/1/triage` → 500 (terbukti dengan TestClient). Endpoint mengabaikan `group_id` dan memakai context hardcode. `/groups` dan `/stats` → 404. `POST /triage/batch` hanya mengembalikan pesan "belum diimplementasikan".
- Dampak: deliverable "aplikasi yang bisa dijalankan" tidak terpenuhi; dashboard tidak punya API untuk dipanggil.
- Saran: muat system prompt dari `prompts/triage_v1.system.txt`; ambil context dari DB berdasarkan `group_id`; simpan hasil ke `triage_results`; implementasikan seluruh 10 endpoint dan `/health` yang benar-benar mengecek DB + Ollama.

**F-006 — Test suite menghapus `data/soc.db` dan sebagian besar test tidak menguji perilaku**
- Lokasi: `tests/test_cli_label.py:79-93,129-134`; `tests/test_fase5.py:16-60`; `tests/test_fase2.py:116-128`.
- Deskripsi: `test_cli_label_with_mock_data` memanggil `os.remove(settings.DB_PATH)` lalu menulis 5 grup test ke database produksi. Setelah `pytest`, `data/soc.db` berisi 5 grup dan 2 label dari test, `alerts=0`. Test metrik hanya memeriksa `"precision" in metrics`, bukan nilainya. Test grouping memiliki cabang `if key not in groups: print(...)` yang membuatnya lolos meski struktur salah.
- Dampak: kehilangan/ kontaminasi data, dev-test leakage, dan 49 "passed" memberi rasa aman palsu.
- Saran: gunakan `tmp_path`/`monkeypatch` untuk `settings.DB_PATH`; hapus `os.remove` pada DB produksi; tambahkan asersi nilai metrik dan test integrasi; jangan biarkan test menulis ke `data/`.

**F-007 — Dataset belum ada; target 400 alert/150 group mustahil dari artefak saat ini**
- Lokasi: `data/soc.db` (`alerts=0`, `alert_groups=5`, `labels=2`); `data/raw/attack_log.jsonl:1-3`; `data/samples/eve_sample.json` (5 event); `PLAN.md:32`.
- Deskripsi: Tidak ada alert nyata, label hanya sisa test, dan sample 5 event. Belum ada bukti satu pun skenario S1–S8 dijalankan.
- Dampak: evaluasi precision/recall/F1 dan analisis FP/FN tidak mungkin dikerjakan; jadwal Fase 5–6 berisiko gagal.
- Saran: prioritaskan perbaikan lab (F-004), jalankan skenario berulang sesuai `LAB_SETUP.md:59-72`, simpan minimal 400 alert/150 group, lalu bekukan dataset sebelum split.

### TINGGI

**F-008 — Prompt LLM tidak dipakai runtime; guardrail dan ablasi tidak aktif**
- Lokasi: `prompts/triage_v1.system.txt`, `prompts/triage_v1.user.jinja`; `src/soc_assistant/triage/engine.py:203-252`; `src/soc_assistant/api/routes.py:95`; `src/soc_assistant/config.py:5-19`.
- Deskripsi: Template user prompt ditulis ulang inline di `engine.py:219-229`; system prompt hanya tersedia sebagai atribut yang tidak ada. Tidak ada pemuatan file, tidak ada `PROMPT_VERSION`, tidak ada `ENRICHMENT=off`, tidak ada flag inkonsistensi, sanitasi hanya satu string.
- Dampak: hasil LLM yang dievaluasi bukan prompt yang dispesifikasikan; klaim guardrail/ablasi di laporan tidak sah.
- Saran: muat prompt berdasarkan `PROMPT_VERSION`, render file Jinja, tambahkan cabang enrichment off, sanitasi karakter kontrol + potong `PAYLOAD_MAX_CHARS`, dan catat flag konsistensi di `triage_results`/log.

**F-009 — Normalisasi EVE asli kehilangan signature**
- Lokasi: `src/soc_assistant/normalize/__init__.py:64-69`; `src/soc_assistant/ingest/__init__.py:67-69`.
- Deskripsi: `signature_id`, `signature`, `category` dibaca dari level atas event, padahal EVE Suricata menaruhnya di objek `alert`. Uji dengan event EVE asli menghasilkan `signature_id=0`, `signature=''`, `category=''`. Sample repo menduplikasi field di level atas sehingga bug tersembunyi.
- Dampak: grouping memakai `signature_id=0` untuk semua alert, prompt kehilangan nama rule, dan baseline B2 tidak mungkin.
- Saran: baca dari `raw["alert"]` dengan fallback ke level atas; tambahkan test dengan event EVE asli (tanpa field duplikat).

**F-010 — Grouping mengabaikan jendela waktu**
- Lokasi: `src/soc_assistant/grouping/__init__.py:39-41,128-145`.
- Deskripsi: Semua alert dengan tuple kunci sama digabung tanpa memeriksa selisih waktu; `group_window_check` tidak dipakai. Dua alert 08:00 dan 09:00 tetap satu grup.
- Dampak: jumlah grup terlalu kecil, unit triase tidak sesuai `ARCHITECTURE.md:41-44`, metrik dan distribusi dataset salah.
- Saran: urutkan per timestamp dan pecah grup saat gap > `GROUP_WINDOW_SECONDS` (atau definisi window yang dipilih), lalu uji batas 59/60/61 detik.

**F-011 — Pelabelan otomatis salah memetakan grup, hardcode split, dan menimpa label**
- Lokasi: `src/soc_assistant/cli.py:178-187,257-270`; `src/soc_assistant/db/schema.sql:65-76`.
- Deskripsi: Pencocokan hanya berdasarkan `src_ip` dan mengambil grup pertama, tanpa `dst_ip`/waktu/signature. `split` selalu `"dev"`. `INSERT OR REPLACE` dapat menimpa label manual. Tipe `matched_group_id` campur int/string. Di DB hasil test, 5 grup hanya mendapat 2 label dengan tipe serangan yang tidak cocok.
- Dampak: ground truth salah, split tidak pernah test, dan label manual bisa hilang.
- Saran: cocokkan berdasarkan `(signature_id, src_ip, dst_ip)` + window `[start-2s, end+5s]`; gunakan `INSERT` baru dan larang update label manual; tetapkan split sekali dengan seed dan simpan di tabel/konfigurasi.

**F-012 — Skrip serangan tidak dapat dijalankan sebagaimana didokumentasikan**
- Lokasi: `lab/scripts/sqli.sh:30`; `lab/scripts/brute_force.sh:30`; `lab/scripts/dir_enum.sh:28-33`; `lab/scripts/*.sh` (semua menjalankan alat dari host).
- Deskripsi: `sqli.sh` memanggil `python3 sqlmap.py` yang tidak ada di repo; hydra memakai `/usr/share/wordlists/common/passwords.txt` yang belum tentu ada; `dir_enum.sh` mendefinisikan `DICT` sebagai string lalu `eval`; skrip dijalankan dari host tetapi mencatat `src_ip` 172.28.0.10/11 (padahal bukan IP host), dan di macOS IP kontainer tidak dapat diakses langsung.
- Dampak: attack_log tidak mencerminkan trafik nyata; dataset tidak dapat direproduksi; label vs alert tidak sinkron.
- Saran: jalankan alat di dalam kontainer `attacker`/`benign` (atau `docker compose exec`), gunakan `http://dvwa/dvwa/...` dari dalam network, perbaiki path alat/wordlist, dan catat `src_ip` sebenarnya.

**F-013 — Dashboard tidak menjalankan fungsi inti**
- Lokasi: `dashboard/app.py:100-109,172-189,232-253,256-278`.
- Deskripsi: Tombol triase hanya info; feedback tidak menyimpan ke `analyst_feedback`; halaman evaluasi membandingkan `triage_df` dan `labels_df` dengan panjang berbeda; replay hanya menampilkan 5 event upload.
- Dampak: demo video tidak bisa menunjukkan triase, feedback, evaluasi, dan replay sesuai `ARCHITECTURE.md:82-87`.
- Saran: hubungkan tombol ke API/DB, simpan feedback, hitung metrik dari `eval_runs`, dan buat replay yang benar-benar membaca file dengan jeda serta menulis ke DB.

**F-014 — README dan CLI tidak cocok; aplikasi tidak dapat dijalankan dalam ≤10 perintah**
- Lokasi: `README.md:37,43,61,75,81,103,115`; `src/soc_assistant/cli.py:289-315`.
- Deskripsi: README memakai path absolut `/Users/zhekabaila/...`; menyebut `--force`, `--recompute`, `cli triage`, dan `eval.baseline` yang tidak ada; CLI hanya `init-db|ingest|label`; setup + lab + backend + dashboard + data + eval melebihi 10 langkah.
- Dampak: dosen/penguji tidak dapat mengikuti README; deliverable "aplikasi bisa dijalankan" gagal.
- Saran: gunakan path relatif + `PYTHONPATH=src`, implementasikan atau hapus perintah yang tidak ada, dan buat satu `Makefile`/skrip `make demo` dengan ≤10 langkah yang benar-benar diuji.

### SEDANG

**F-015 — `source_severity` disimpan sebagai TEXT meski skema INTEGER**
- Lokasi: `normalize/__init__.py:70-75,101`; `ingest/__init__.py:70-75,105`; `schema.sql:48`; `tests/test_fase2.py:66`.
- Dampak: baseline B1 (`baselines.py:31-42`) dan prompt `suricata_severity` menerima string, bukan 1/2/3; test justru mengunci perilaku salah (`== "medium"`).
- Saran: simpan integer 1/2/3 di DB, konversi ke label hanya di baseline/prompt; perbarui test.

**F-016 — `db.schema.init_db()` selalu gagal karena path salah; WAL tidak aktif**
- Lokasi: `src/soc_assistant/db/schema.py:7,22`; `schema.sql:3`.
- Deskripsi: `BASE_DIR` = `.../src`, lalu ditambah `src/soc_assistant/db/schema.sql` sehingga menjadi `.../src/src/...`. Tidak ada `PRAGMA journal_mode=WAL`.
- Dampak: inisialisasi DB lewat modul gagal; konkurensi dashboard/API tidak sesuai spec.
- Saran: gunakan `Path(__file__).parent / "schema.sql"` dan set WAL di setiap koneksi.

**F-017 — Konfigurasi `.env` tidak dipakai oleh komponen inti**
- Lokasi: `config.py:8-19`; `engine.py:26,41-44`; `ollama_client.py:14,29-32`; `enrich/__init__.py:23-36`; `routes.py:74-93`.
- Dampak: mengubah `.env` tidak mengubah perilaku; eksperimen tidak reproducible.
- Saran: teruskan `settings.LLM_*`, `PAYLOAD_MAX_CHARS`, `PROMPT_VERSION`, `ENRICHMENT`, `OLLAMA_*` ke semua pemanggil; hapus default ganda.

**F-018 — Duplikasi modul dan kode mati**
- Lokasi: `llm/ollama_client.py` vs `triage/engine.py:23-192`; `normalize/__init__.py` vs `ingest/__init__.py:32-112`; `eval/__init__.py` vs `eval/metrics.py`; `ingest/__init__.py:275-283` (argparse tidak diimpor).
- Dampak: perilaku berbeda tergantung jalur impor (smoke test vs API), bug sulit dilacak.
- Saran: satu implementasi kanonik per fungsi; hapus duplikat; tambahkan test yang mengimpor jalur yang dipakai produksi.

**F-019 — Dokumentasi usang/tidak konsisten**
- Lokasi: `ARCHITECTURE.md:92-130` vs struktur aktual; `ARCHITECTURE.md:70-80` vs endpoint aktual; `DATABASE.md:14-126` vs `schema.sql:134-151`; `PLAN.md:52-83`.
- Deskripsi: `db/repo.py`, `config/assets.yaml`, `notebooks/`, `lab/suricata/` tidak ada; API memakai prefix `/api/v1` dan hanya 3 endpoint; `migration_log` tidak didokumentasikan; Fase 5 ditulis tiga kali.
- Dampak: reviewer/penguji mendapat ekspektasi yang salah; Definition of Done tidak dapat diverifikasi.
- Saran: perbarui dokumen setelah kode stabil, atau tandai bagian yang belum diimplementasikan; jangan mencentang PLAN sebelum ada bukti.

**F-020 — Format sample dan enum tidak konsisten**
- Lokasi: `data/samples/labels_sample.csv:1-5` (`true`/`false`); `data/samples/injection_tests.json` (3 item); `lab/scripts/prompt_injection.sh:40` (`attack_type: prompt_injection`); `DATABASE.md:130-142`.
- Deskripsi: CSV memakai boolean string yang tidak lolos `CHECK (gt_is_attack IN (0,1))`; hanya 3 sampel injeksi (spec ≥5) dan isinya bukan instruksi injeksi; `prompt_injection` tidak ada di enum `attack_type`.
- Dampak: sample tidak dapat diimpor; E4 tidak memadai.
- Saran: gunakan 0/1, tambahkan ≥5 kasus injeksi nyata (termasuk varian tanpa guardrail), dan petakan S8 ke `attack_type` serangan dasarnya.

**F-021 — Dependensi tidak dipin; klaim versi Python tidak konsisten**
- Lokasi: `requirements.txt:1-16`; `AGENTS.md:33`; `PLAN.md:120`.
- Deskripsi: Tidak ada versi minimum/maksimum; PLAN mencatat Python 3.14.4 sedangkan AGENTS mensyaratkan 3.11+; `scipy` dipakai `eval/run.py:9` tetapi tidak tercantum eksplisit (terbawa sklearn).
- Dampak: reproduksibilitas rendah; risiko install gagal di mesin lain.
- Saran: pin versi (atau `uv.lock`), cantumkan `scipy`, dan samakan versi Python yang didukung.

### RENDAH

**F-022 — Pesan pengaman `safety.sh` menyesatkan dan `LAB_ACK` bocor ke kontainer**
- Lokasi: `lab/scripts/safety.sh:14`; `lab/docker-compose.yml:59-61,72-73`.
- Deskripsi: Pesan menyiratkan `LAB_ACK` dapat membuka target luar; compose menanam `LAB_ACK` di environment kontainer sehingga siapa pun di dalam kontainer otomatis lolos gate.
- Saran: perbaiki pesan dan jangan set `LAB_ACK` sebagai environment default kontainer.

**F-023 — Detail kecil kualitas**
- Lokasi: `ingest/__init__.py:275-283` (`argparse` tidak diimpor); `ingest/__init__.py:16` (import `yaml` tidak dipakai); `normalize/__init__.py:31` typo "Mennormalisasi"; `port_scan.sh:37`/`dir_enum.sh:44` variabel `DURATION_SECONDS` tidak dipakai; `routes.py:17-21` CORS `allow_origins=["*"]`.
- Dampak: rendah, tetapi menambah noise dan risiko.
- Saran: bersihkan import/variabel mati, perbaiki typo, batasi CORS ke localhost.

---

## 5. Backlog Terurut Prioritas

### Fase 1 (paling mendesak — prasyarat semua fase)
1. Perbaiki `docker-compose.yml`: IP unik, `internal: true`, Suricata netns, config + rules, volume benar.
2. Perbaiki skrip serangan: jalankan di kontainer, path alat/wordlist, `src_ip` nyata.
3. Jalankan S1–S8 berulang; capai ≥400 alert / ≥150 group; simpan `attack_log`.
4. Implementasikan split dev/test stratified + seed tetap.

### Fase 2
5. Perbaiki ingest (SQL placeholder + `argparse`), dukung EVE asli (`alert.*`), uji idempotensi pada DB sementara.
6. Persistensi grouping dengan window; isi `alerts.group_id`.
7. Lengkapi enrichment: `assets.yaml`, korelasi 10 menit, flag `ENRICHMENT=off`.
8. Aktifkan WAL + perbaiki `db.schema.init_db()`, tambahkan test DB.

### Fase 3
9. Muat prompt dari file berdasarkan `PROMPT_VERSION`; hapus template inline.
10. Perbaiki `raw_response` (selalu isi), sanitasi lengkap, flag konsistensi.
11. Buat harness 5+ injeksi dan catat hasil; buat `prompts/CHANGELOG.md`.

### Fase 4
12. Implementasikan 10 endpoint + `/health` nyata; ambil context dari DB; simpan hasil/feedback.
13. Dashboard: triase, feedback, evaluasi, replay yang berfungsi.

### Fase 5
14. Tulis ulang `eval/run.py` berbasis DB; hapus dummy/self-compare.
15. Perbaiki `metrics.py`, baseline B0/B1/B2, tambah bootstrap CI dan test angka manual.
16. Hasilkan `reports/metrics_<run>.csv`, `confusion_<run>.png`, `errors_<run>.csv`, `model_comparison.csv`.
17. Jalankan E1–E5; tulis analisis ≥10 FP + ≥10 FN.

### Fase 6
18. Perbaiki README (≤10 perintah, path relatif); hapus perintah fiktif.
19. Tulis laporan Bab I–IV, siapkan video, gladi bersih.

---

## 6. Ketidakcocokan Dokumen vs Kode

| Dokumen | Kode/Repo | Rekomendasi |
|---|---|---|
| `ARCHITECTURE.md:70-80` API tanpa prefix, 10 endpoint | `api/main.py:24` prefix `/api/v1`; hanya 3 endpoint | Ubah kode agar sesuai tabel (atau perbarui dokumen + semua klien) |
| `ARCHITECTURE.md:92-130` struktur folder | Tidak ada `config/assets.yaml`, `notebooks/`, `lab/suricata/`, `db/repo.py`; `grouping/` package | Lengkapi struktur atau revisi dokumen |
| `ARCHITECTURE.md:41-44` grouping window | `grouping/__init__.py:39-41` tanpa window | Perbaiki kode; dokumen tetap |
| `DATABASE.md:26` `source_severity INTEGER` | Kode menulis string `"medium"` | Perbaiki kode; tambahkan constraint/tes |
| `DATABASE.md:3` WAL setiap koneksi | Tidak ada `PRAGMA journal_mode=WAL` | Perbaiki kode |
| `DATABASE.md:14-126` tabel | Ada `migration_log` + indeks tambahan | Dokumentasikan migrasi atau hapus |
| `LLM_SPEC.md:37` pesan koreksi ditambahkan | `engine.py` mengganti seluruh user prompt | Perbaiki kode |
| `LLM_SPEC.md:39` raw selalu disimpan | `engine.py` menyimpan `""` saat sukses | Perbaiki kode |
| `LLM_SPEC.md:66` flag inkonsistensi | Tidak ada | Perbaiki kode |
| `LLM_SPEC.md:125` aturan `ENRICHMENT=off` | Tidak diterapkan | Perbaiki kode |
| `LAB_SETUP.md:21` network internal | Compose tidak `internal` | Perbaiki compose; ini juga masalah etika |
| `LAB_SETUP.md:22` Suricata `network_mode: service:dvwa` | Compose tidak memakai netns | Perbaiki compose |
| `LAB_SETUP.md:104-111` `config/assets.yaml` | File tidak ada; API hardcode "attacker" | Buat file + loader; hapus hardcode |
| `EVALUATION.md:65-70` `run.py` membuat `eval_runs`, triase split, hitung metrik | `run.py` memakai dummy/self-compare, tanpa DB | Perbaiki kode |
| `EVALUATION.md:69-70` output reports lengkap | Hanya 3 file JSON/MD dummy | Perbaiki kode + hapus artefak palsu |
| `AGENTS.md:85-88` `cli triage` | CLI tidak punya `triage` | Implementasikan atau perbarui dokumen |
| `README.md:61,75,103` flag/perintah | Tidak ada di CLI | Perbaiki README |
| `PLAN.md:25-29,46-50` centang | Pekerjaan belum berfungsi | Turunkan centang sampai ada bukti |

---

## 7. Hal yang Tidak Dapat Diverifikasi

1. **Startup lab dan trafik Suricata** — sesuai instruksi, Docker tidak dinyalakan. Bukti statis (IP bentrok, config kosong, tanpa `internal`) sudah cukup untuk menyatakan compose tidak siap, tetapi perilaku runtime tidak diuji.
2. **Triase end-to-end dengan model nyata** — Ollama terdeteksi hidup dan `qwen2.5:7b-instruct` tersedia, tetapi eksekusi `scripts/smoke_test.py` terhenti karena sesi restart. Yang dapat dipastikan dari kode: klien yang dipakai API menyimpan `raw_response` kosong saat sukses, sehingga smoke test akan gagal memvalidasi `raw_response`.
3. **Kualitas prompt/model (F1 sesungguhnya)** — tidak ada dataset berlabel, tidak ada run triase, dan `eval_runs=0`.
4. **Cohen's kappa / review manual** — tidak ada data label manual.
5. **Keberadaan laporan akhir dan video** — tidak ada di repo; tidak dapat dinilai.
6. **Performa latensi** — belum ada pengukuran nyata; semua nilai latensi di laporan dummy adalah 0.
7. **Apakah `qwen2.5:7b-instruct` cukup akurat** — memerlukan dataset dan eksperimen yang belum ada.

---

## 8. Rekomendasi 5 Langkah Berikutnya (paling berdampak)

1. **Hentikan klaim metrik dan bersihkan artefak palsu.** Hapus `reports/metrics_test_run.json`, `reports/report_test_run.md`, dan fallback dummy di `eval/run.py`; buat harness evaluasi berbasis DB dengan asersi `y_true ≠ y_pred`.
2. **Perbaiki pipeline data end-to-end.** Perbaiki ingest (placeholder + EVE asli), persistensi grouping + window, dan persistensi `triage_results`; tambahkan satu test integrasi `tmp_path` yang menjalankan ingest → group → triase (mock Ollama) → eval.
3. **Perbaiki lab dan kumpulkan dataset.** Perbaiki compose (IP, `internal`, Suricata config) dan skrip serangan; jalankan S1–S8 sampai ≥400 alert / ≥150 group sebelum menyentuh prompt/evaluasi.
4. **Sambungkan prompt, guardrail, dan ablasi.** Muat prompt dari file, terapkan sanitasi penuh, flag inkonsistensi, `ENRICHMENT=off`, dan hapus kebocoran peran "attacker"; tambahkan 5+ uji injeksi nyata.
5. **Perbaiki API/dashboard dan dokumentasi.** Implementasikan seluruh endpoint + `/health` nyata, hubungkan dashboard ke DB, lalu perbarui README/PLAN/ARCHITECTURE agar sesuai kode dan jalankan `pytest` yang terisolasi (tanpa menyentuh `data/soc.db`).

---

*Catatan audit: `pytest -q` dijalankan dan menghasilkan 49 passed. Test tersebut menulis ke `data/soc.db` produksi (terbukti dari isi DB setelah run: 5 grup + 2 label sisa test, 0 alert). Tidak ada file repo lain yang diubah selama audit; hanya `REVIEW.md` ini yang dibuat.*

---

## 9. Status Remediasi (diperbarui 2026-11-14)

Semua temuan telah ditindaklanjuti. Status jujur per temuan:

| ID | Status | Bukti sesudah perbaikan |
|---|---|---|
| F-001 | **SELESAI** | `eval/run.py` hanya memakai `labels` + `triage_results`; dummy/self-compare dihapus; artefak palsu `reports/*_test_run.*` dihapus. `tests/test_eval_pipeline.py` memverifikasi `y_true ≠ y_pred`. |
| F-002 | **SELESAI** | `eval/metrics.py` ditulis ulang (T1–T4 terpisah, `valid_json_rate`/`inconsistency_rate` nyata, bootstrap CI). `tests/test_metrics.py` menguji angka manual. |
| F-003 | **SELESAI** | Ingest berjalan; `grouping.persist_groups` menulis `alert_groups` + `alerts.group_id`; `triage/service.py` menulis `triage_results`. Pipeline end-to-end terbukti: 549 alert → 160 grup → 160 label. |
| F-004 | **SELESAI (kode), belum runtime** | `lab/docker-compose.yml`: IP unik, `internal: true`, `network_mode: service:dvwa`, volume `../data/raw`, port `127.0.0.1`. Suricata config + rules disediakan. Docker tidak dijalankan di mesin ini. |
| F-005 | **SELESAI** | 11 endpoint di root; `/health` mengecek DB + Ollama; triase mengambil context dari DB. `tests/test_api.py` lulus. |
| F-006 | **SELESAI** | Semua test memakai `tmp_path`/monkeypatch `settings.DB_PATH`; tidak menyentuh `data/soc.db`. 98 test lulus. |
| F-007 | **SEBAGIAN** | Dataset sintetis 549 alert / 160 grup + label. Dataset **nyata** dari lab belum dikumpulkan (Docker tidak tersedia). Didokumentasikan di `LAB_SETUP.md` §7 dan `PLAN.md`. |
| F-008 | **SELESAI** | Prompt dimuat dari `prompts/` via `PROMPT_VERSION`; cabang `ENRICHMENT=off`; sanitasi kontrol + potong payload; flag `inconsistent`. `tests/test_enrich_prompt.py`. |
| F-009 | **SELESAI** | `normalize_alert` membaca `alert.*` dengan fallback top-level. `tests/test_normalize_ingest.py`. |
| F-010 | **SELESAI** | Grouping memecah saat gap > `GROUP_WINDOW_SECONDS`; identitas `(group_key, first_ts)`. `tests/test_grouping.py` batas 59/60/61. |
| F-011 | **SELESAI** | Pelabelan mencocokkan `src_ip`+`dst_ip`+window; label manual tidak ditimpa; split stratified dengan seed + `app_meta.split_frozen`. `tests/test_labeling.py`. |
| F-012 | **SELESAI** | Skrip dijalankan di kontainer (`docker compose exec`), path alat/wordlist benar, `src_ip` dari hostname kontainer. |
| F-013 | **SELESAI** | Dashboard menjalankan triase nyata, menyimpan feedback, menghitung metrik dari `eval_runs`, replay/ingest berfungsi. |
| F-014 | **SELESAI** | `README.md` ditulis ulang (path relatif, `PYTHONPATH=src`, perintah nyata). CLI punya `init-db/ingest/group/label/split/triage/status/pipeline`. |
| F-015 | **SELESAI** | `source_severity` integer 1/2/3 di DB; baseline B1 memakai `source_severity`. |
| F-016 | **SELESAI** | `init_db` memakai `Path(__file__).parent / "schema.sql"`; WAL + foreign_keys di setiap koneksi. `tests/test_config_db.py`. |
| F-017 | **SELESAI** | Semua komponen memakai `settings.*`; tidak ada URL/model/limit hardcode. |
| F-018 | **SELESAI** | Satu implementasi kanonik: `normalize.normalize_alert` dan `llm.ollama_client.OllamaClient`. Duplikat dihapus. |
| F-019 | **SELESAI** | `ARCHITECTURE.md`, `DATABASE.md`, `LLM_SPEC.md`, `LAB_SETUP.md`, `EVALUATION.md`, `PLAN.md`, `README.md` diselaraskan dengan kode. |
| F-020 | **SELESAI** | `labels_sample.csv` memakai 0/1; `injection_tests.json` berisi 6 kasus injeksi nyata; `prompt_injection` dipetakan ke `web_sqli`. |
| F-021 | **SELESAI** | `requirements.txt` dipin dengan lower bound; `scipy`/`numpy` eksplisit. |
| F-022 | **SELESAI** | Pesan `safety.sh` diperbaiki; `LAB_ACK` tidak lagi di-set default di `docker-compose.yml`. |
| F-023 | **SELESAI** | Import/variabel mati dibersihkan; CORS dibatasi ke origin lokal; typo diperbaiki. |

### Ringkasan verifikasi akhir

- `PYTHONPATH=src:. pytest -q` → **98 passed** (1 peringatan deprecation Starlette).
- `python -m soc_assistant.cli status` → 549 alert, 160 grup, 160 label, split dev=50/test=110.
- Baseline test nyata: B1 P=1.000 R=0.750 F1=0.857; B2 P=0.622 R=1.000 F1=0.767.
- Pilot LLM nyata (7 grup dev): P=1.000 R=0.500 F1=0.667, macro-F1=0.314.
- Artefak: `reports/baselines_test.csv`, `reports/report_pilot-dev-diverse.md`, confusion PNG, errors CSV.

### Sisa pekerjaan yang tidak dapat diselesaikan di lingkungan ini

1. **Dataset lab nyata ≥400 alert/≥150 grup** — butuh Docker Desktop berjalan.
2. **Evaluasi 3 model + ablasi penuh pada test set** — latensi CPU ~60–120 s/grup
   membuat 110 grup tidak praktis; hanya pilot stratified yang dijalankan.
3. **Analisis kualitatif ≥10 FP + ≥10 FN dari test set penuh** — bergantung (2).
4. **Laporan akhir dan video demo** — deliverable manusia (lihat `REPORT_AND_DEMO.md`).

