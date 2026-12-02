# 06 — Peta Modul Kode

Dokumen ini adalah indeks kode: modul apa yang ada, fungsi/kelas publik yang
perlu diketahui, dan aturan arah dependensi. Gunakan bersama
[03-ALUR-DATA](03-ALUR-DATA.md) saat menelusuri satu baris data.

---

## 1. Struktur Paket

```text
src/soc_assistant/
├── __init__.py
├── config.py          # Settings (pydantic-settings), singleton `settings`
├── cli.py             # argparse: init-db, ingest, group, label, split, triage, status, pipeline
├── labeling.py        # ground truth dari attack_log + stratified split
├── normalize/         # EVE → skema alerts
├── ingest/            # baca file EVE, panggil normalize, INSERT OR IGNORE
├── grouping/          # alerts → alert_groups (window)
├── enrich/            # group + assets.yaml + korelasi → TriageContext
├── llm/               # kontrak klien + Ollama + OpenAI-compatible + factory
├── triage/            # schema, prompt, engine, service
├── db/                # schema.sql, schema.py, repo.py
├── api/               # main.py (FastAPI app), routes.py
└── eval/              # metrics, baselines, report, run, injection
dashboard/app.py       # Streamlit
scripts/               # generator data, build report, smoke test
```

---

## 2. Arah Dependensi

```mermaid
flowchart TD
    CONFIG["config.py"]
    NORM["normalize"]
    ING["ingest"]
    GRP["grouping"]
    LAB["labeling"]
    ENR["enrich"]
    DB["db.schema + db.repo"]
    SCHEMA["triage.schema"]
    PROMPT["triage.prompt"]
    ENG["triage.engine"]
    SVC["triage.service"]
    LLM["llm"]
    API["api"]
    DASH["dashboard/app.py"]
    EVAL["eval"]

    CONFIG --> NORM
    CONFIG --> ING
    CONFIG --> GRP
    CONFIG --> LAB
    CONFIG --> ENR
    CONFIG --> DB
    CONFIG --> SCHEMA
    CONFIG --> PROMPT
    CONFIG --> SVC
    CONFIG --> LLM
    CONFIG --> API
    CONFIG --> EVAL
    NORM --> ING
    ING --> DB
    GRP --> DB
    LAB --> DB
    ENR --> DB
    SCHEMA --> LLM
    PROMPT --> ENG
    LLM --> ENG
    ENG --> SVC
    DB --> SVC
    ENR --> SVC
    SVC --> API
    DB --> API
    DB --> DASH
    DB --> EVAL
    SVC --> EVAL
```

Aturan yang dijaga:

1. `config.py` tidak mengimpor modul domain → tidak ada siklus.
2. `normalize` adalah satu-satunya normalizer; `ingest` tidak punya salinan.
3. `triage.engine` tidak menyentuh database; hanya prompt + provider.
4. `triage.service` adalah lapisan orkestrasi DB → enrich → engine → DB.
5. `api` dan `dashboard` adalah adapter tipis; logika tetap di repo/service.
6. `llm` hanya tahu `triage.schema` dan `config`, tidak tahu `db` atau `api`.

Tanpa paket pihak ketiga tambahan di luar `requirements.txt`. Semua kode
memakai type hints dan docstring singkat sesuai `AGENTS.md`.

---

## 3. `config.py`

| Simbol | Jenis | Kegunaan |
|---|---|---|
| `PROJECT_ROOT` | `Path` | Root repo (`parents[2]` dari file) |
| `PROVIDER_OLLAMA` / `PROVIDER_OPENAI_COMPAT` | `str` | Konstanta nama provider |
| `Settings` | class | Semua konfigurasi berbasis env/`.env` |
| `settings` | instance | Singleton yang diimpor seluruh modul |

Method penting:

| Method | Hasil |
|---|---|
| `llm_provider(provider=None)` | `"ollama"` atau `"openai_compat"`, menerima alias (`openai`, `cloud`, `databyte`, `openai-compatible`) |
| `default_model(provider=None)` | `LLM_MODEL` atau `OLLAMA_MODEL` |
| `default_base_url(provider=None)` | `LLM_BASE_URL` atau `OLLAMA_URL` |
| `default_timeout(provider=None)` | `LLM_TIMEOUT_SECONDS` atau `OLLAMA_TIMEOUT_SECONDS` |
| `resolved_db_path()` | Path absolut `DB_PATH` |
| `resolved_path(value)` | Path absolut untuk aset/prompt |

Detail variabel ada di [12-KONFIGURASI](12-KONFIGURASI.md).

---

## 4. `normalize/`

| Fungsi | Kontrak |
|---|---|
| `sha1_deterministik(timestamp, flow_id, signature_id, src, dst) -> str` | Hash SHA-1 untuk `event_id`; dasar idempotensi |
| `normalize_alert(raw_event) -> dict \| None` | `None` bila bukan `event_type=alert` atau field wajib hilang |

Field yang dipetakan: timestamp, 5-tuple, signature, category, source severity,
HTTP fields, payload (dipotong `PAYLOAD_MAX_CHARS`), dan `raw_json` utuh.
Fallback nama field lama (`srcip`, `destip`, `dest_ip`) disediakan agar sampel
lama tetap bisa dibaca.

---

## 5. `ingest/`

| Fungsi | Kontrak |
|---|---|
| `read_eve_events(path) -> list[dict]` | Menerima JSON array, objek tunggal, atau JSONL; error menyebut nomor baris |
| `ingest_events(conn, events) -> dict` | Normalisasi + `INSERT OR IGNORE` |
| `ingest_file(path, db_path=None, auto_init=True) -> dict` | Buka/tutup koneksi, kembalikan statistik |
| `main()` | Entry point `python -m soc_assistant.ingest` |

Statistik: `{"ingested", "duplicates", "skipped", "invalid"}`.

---

## 6. `grouping/`

| Fungsi | Kontrak |
|---|---|
| `group_window_check(ts1, ts2, window_seconds=None) -> bool` | Gap ≤ window |
| `group_alerts(alerts, window_seconds=None) -> list[dict]` | Bentuk grup dari daftar alert |
| `persist_groups(conn, window_seconds=None, alerts=None) -> int` | Hitung ulang grup, upsert, assign `alerts.group_id`, hapus grup yatim; mengembalikan jumlah grup |

Kunci `group_key = f"{signature_id}|{src_ip}|{dst_ip}"`; identitas instance
`(group_key, first_ts)`. `persist_groups` harus dipanggil dengan set alert
penuh (atau serahkan `alerts` eksplisit).

---

## 7. `enrich/`

| Fungsi | Kontrak |
|---|---|
| `load_assets(path=None) -> dict[str, dict]` | Baca `config/assets.yaml` |
| `load_services(path=None)` | Peta port → nama layanan |
| `build_triage_context(alerts, *, enrichment="on", ...) -> TriageContext` | Bangun konteks tanpa DB |
| `build_context_from_group(conn, group_id, enrichment="on") -> TriageContext` | Tambah korelasi 10 menit dari DB |
| `related_signatures(conn, group, window=600) -> list[str]` | Signature lain dari `src_ip` yang sama |

`TriageContext` adalah dataclass/dict yang dirender ke prompt. Pada
`enrichment="off"` field peran, kritikalitas, layanan, dan korelasi **tidak ada
sama sekali**, sehingga ablasi E2 bersih.

---

## 8. `labeling.py`

| Fungsi | Kontrak |
|---|---|
| `load_attack_log(path) -> list[dict]` | Baca JSONL run serangan |
| `_match_runs(group, runs)` | Pilih run terdekat: jarak interval → lama irisan → waktu mulai |
| `label_groups(conn, attack_log_path, overwrite=False) -> dict` | Isi tabel `labels`, tandai `needs_review` |
| `assign_splits(conn, dev_ratio=None, seed=None, force=False) -> dict` | Stratified split, dibekukan lewat `app_meta.split_frozen` |

Alias `ATTACK_TYPE_ALIASES = {"prompt_injection": "web_sqli"}`.

---

## 9. `llm/`

| File | Simbol | Kontrak |
|---|---|---|
| `base.py` | `LLMClient` (Protocol) | `provider`, `model`, `triage()`, `check_health()` |
| `base.py` | `BaseLLMClient` | Implementasi bersama: parse JSON, validasi Pydantic, retry, `CORRECTION_MESSAGE` |
| `base.py` | `CORRECTION_MESSAGE` | Pesan saat retry karena format salah |
| `ollama_client.py` | `OllamaClient` | `POST {OLLAMA_URL}/api/chat`, structured output |
| `openai_compat_client.py` | `OpenAICompatClient` | `POST {LLM_BASE_URL}/chat/completions`, Bearer, `response_format` |
| `factory.py` | `create_client(provider=None)`, `llm_metadata(provider=None)`, `normalize_provider()`, `provider_label()` | Pilih implementasi + metadata tanpa API key |

Kedua klien mengembalikan dict dengan kunci keputusan, `valid_json`,
`inconsistent`, `attempts`, `latency_ms`, `raw_response`.

---

## 10. `triage/`

| File | Simbol | Kontrak |
|---|---|---|
| `schema.py` | `Verdict`, `Severity`, `Category` | Literal enum |
| `schema.py` | `TriageOutput` | Model Pydantic + validator confidence |
| `prompt.py` | `sanitize_text(value, max_chars=None, single_line=False)` | Hapus kontrol, netralkan tag, potong |
| `prompt.py` | `load_system_prompt(version=None)`, `render_user_prompt(context, version=None)` | Jinja2 + `StrictUndefined` |
| `prompt.py` | `PromptNotFoundError` | Versi prompt tidak ada |
| `engine.py` | `TriageEngine(client=None, provider=None, system_prompt=None)` | `execute(context, model=None)` |
| `engine.py` | `is_inconsistent(verdict, category, severity) -> bool` | Aturan false_positive ↔ benign/info |
| `service.py` | `as_enrichment(value)` | Normalisasi `on`/`off` |
| `service.py` | `triage_group(conn, group_id, *, model, prompt_version, enrichment, force, client, provider)` | Triase satu grup + cache |
| `service.py` | `triage_batch(conn, *, split, limit, ...)` | Triase banyak grup, kumpulkan error per grup |

`triage_group` mencari cache `kind='live'` pada kombinasi
`(group_id, model, prompt_version, enrichment)`. `force=True` melewati cache.

---

## 11. `db/`

| File | Simbol | Kontrak |
|---|---|---|
| `schema.sql` | DDL | Sumber kebenaran tabel + index |
| `schema.py` | `get_connection(db_path=None)` | Koneksi dengan FK, WAL, busy timeout, `Row` factory |
| `schema.py` | `init_db(db_path=None)` | Jalankan DDL + migrasi idempotent |
| `schema.py` | `get_meta(conn, key)` / `set_meta(conn, key, value)` | `app_meta` |
| `repo.py` | `get_group`, `get_group_alerts`, `get_label` | Baca grup |
| `repo.py` | `list_groups(conn, status, severity, since, until, limit, offset)` | Filter antrean |
| `repo.py` | `create_eval_run`, `finish_eval_run`, `list_eval_runs` | Siklus run |
| `repo.py` | `insert_triage_result`, `latest_triage`, `find_cached_triage` | Hasil triase |
| `repo.py` | `insert_feedback`, `feedback_for_triage` | Feedback analis |
| `repo.py` | `stats(conn)` | Ringkasan hitungan untuk dashboard/API |
| `repo.py` | `triage_rows_for_run`, `list_run_errors` | Bahan evaluasi |

Detail tabel ada di [04-DATABASE](04-DATABASE.md).

---

## 12. `api/`

| File | Simbol | Kontrak |
|---|---|---|
| `main.py` | `app` | FastAPI, lifespan `init_db()`, CORS origin lokal |
| `main.py` | `LOCAL_ORIGINS` | Daftar origin yang diizinkan |
| `routes.py` | `router` | Semua endpoint di root path |
| `routes.py` | `get_db()` | Dependency generator koneksi per request |
| `routes.py` | `IngestRequest`, `TriageRequest`, `BatchRequest`, `FeedbackRequest` | Model request |

Endpoint lengkap ada di [07-API](07-API.md).

---

## 13. `eval/`

| File | Simbol | Kontrak |
|---|---|---|
| `metrics.py` | `compute_binary_metrics(y_true, y_pred)` | TP/FP/FN/TN, P/R/F1, accuracy |
| `metrics.py` | `compute_multi_class_metrics`, `compute_category_metrics`, `compute_operational_metrics` | T2/T4/operasional |
| `metrics.py` | `compute_eval_metrics(rows)` | Gabungan T1–T4 + operasional |
| `metrics.py` | `bootstrap_f1_ci(y_true, y_pred, n=1000, seed=42)` | CI bootstrap |
| `metrics.py` | `flatten_metrics(metrics)` | Ratakan untuk CSV |
| `eval/__init__.py` | `evaluate_run(conn, run_id)`, `evaluate_split(conn, split)` | Adapter DB |
| `baselines.py` | `run_baselines(conn, split)` | B0/B1/B2 |
| `baselines.py` | `SURICATA_SEVERITY_MAP`, `CATEGORY_SEVERITY_MAP` | Aturan baseline |
| `report.py` | `write_run_artifacts(...)` | Tulis MD/JSON/CSV/PNG |
| `run.py` | `main()` | CLI evaluasi berbasis DB |
| `injection.py` | `run_injection_tests(...)`, `load_injection_cases()` | Harness E4 |

Rumus dan angka ada di [10-EVALUASI](10-EVALUASI.md).

---

## 14. `cli.py`

| Subcommand | Argumen penting | Efek |
|---|---|---|
| `init-db` | `--db` | Jalankan DDL + migrasi |
| `ingest` | `file`, `--db` | Ingest file EVE |
| `group` | `--window`, `--db` | Hitung ulang grup |
| `label` | `--attack-log`, `--no-split`, `--force-split`, `--db` | Label + split |
| `split` | `--dev-ratio`, `--seed`, `--force`, `--db` | Bagi split saja |
| `triage` | `--split dev/test/all`, `--provider`, `--model`, `--prompt-version`, `--enrichment`, `--limit`, `--force` | Triase batch |
| `status` | `--db` | Cetak `repo.stats()` |
| `pipeline` | `--eve`, `--attack-log`, `--window`, `--dev-ratio`, `--seed`, `--force-split` | Ingest → group → label → split |

Semua subcommand memanggil `init_db` terlebih dahulu.

---

## 15. `dashboard/app.py`

| Fungsi | Isi |
|---|---|
| `get_db()` | Koneksi SQLite |
| `json_list(value)` | Parse JSON array dari kolom TEXT |
| `groups_dataframe(conn, **filters)` | DataFrame antrean |
| `severity_badge(value)` | Label warna severity |
| `current_provider()` | Provider dari `st.session_state` atau `.env` |
| `page_overview(conn)` | Tab Ringkasan |
| `page_groups(conn)` | Tab Grup & Triase |
| `page_evaluation(conn)` | Tab Evaluasi |
| `page_replay(conn)` | Tab Replay / Ingest |
| `main()` | Sidebar provider + empat tab |

Detail ada di [08-DASHBOARD](08-DASHBOARD.md).

---

## 16. `scripts/`

| File | Fungsi | Catatan |
|---|---|---|
| `generate_synthetic_data.py` | Buat `eve_synthetic.json`, `attack_log.jsonl`, sample, kasus injeksi | **Menimpa** file; cadangkan data lab dulu |
| `build_report_data.py` | Hasilkan `reports/REPORT_DATA.md`, `run_summary.csv`, `labels_review.csv`, `dataset_distribution.csv`, file mismatch | Butuh database terisi |
| `smoke_test.py` | Cek cepat API/DB/provider | Dipakai manual |

---

## 17. Cara Menambah Fitur

### Menambah sumber alert baru (bukan Suricata)

1. Tambah pembaca di `ingest/` untuk format baru.
2. Tambah fungsi pemetaan ke skema `alerts` di `normalize/` (jangan duplikasi).
3. Tambah unit test di `tests/test_normalize_ingest.py`.
4. Bila ada field baru, tambahkan kolom di `schema.sql` + migrasi idempotent.
5. Update `03-ALUR-DATA.md` dan `04-DATABASE.md`.

### Menambah provider LLM

1. Implementasikan subclass `BaseLLMClient` (atau protokol `LLMClient`).
2. Daftarkan di `llm/factory.py` + `settings.llm_provider()`.
3. Tambah test dengan `httpx` palsu seperti `tests/test_openai_compat_client.py`.
4. Pastikan `llm_metadata()` tidak membocorkan API key.
5. Update `05-LLM.md`, `LLM_SPEC.md`, dan `12-KONFIGURASI.md`.

### Mengubah prompt

1. Buat `prompts/triage_v2.system.txt` dan `triage_v2.user.jinja` (jangan
   menimpa v1).
2. Set `PROMPT_VERSION=v2` hanya untuk pilot di split `dev`.
3. Bandingkan hasil, bekukan, lalu jalankan test sekali.
4. Catat keputusan di `PLAN.md` bagian Catatan Keputusan.

### Menambah metrik evaluasi

1. Tambah fungsi murni di `eval/metrics.py` (tanpa akses DB).
2. Tambah ke `compute_eval_metrics` dan `flatten_metrics`.
3. Tambah ke `METRIC_FIELDS` di `eval/report.py`.
4. Tambah unit test di `tests/test_metrics.py`.

---

## Dokumen Terkait

- [03-ALUR-DATA](03-ALUR-DATA.md) — fungsi per tahap pipeline.
- [07-API](07-API.md) — endpoint dan model request.
- [11-TESTING](11-TESTING.md) — test per modul.
- [12-KONFIGURASI](12-KONFIGURASI.md) — semua variabel.
