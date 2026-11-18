# ARCHITECTURE.md — Arsitektur Sistem

## 1. Gambaran Alur

```
┌──────────┐  EVE JSON   ┌─────────┐   ┌────────────┐   ┌──────────┐
│ Suricata │ ──────────▶ │ Ingest  │──▶│ Normalize  │──▶│ Grouping │
└──────────┘ (file)      └─────────┘   └────────────┘   └────┬─────┘
                                                              │
                               assets.yaml ──▶ ┌──────────────▼─────────┐
                                               │      Enrichment        │
                                               └──────────────┬─────────┘
                                                              │ context
                                               ┌──────────────▼─────────┐
                                 LLM provider ◀│     Triage Engine      │
                          (ollama / openai_    │ prompt+schema+retry    │
                           compat, via .env)   └──────────────┬─────────┘
                                                              │
                              ┌──────────────┐   ┌────────────▼─────────┐
                              │  Dashboard   │◀─▶│ FastAPI + SQLite     │
                              │  (Streamlit) │   └────────────┬─────────┘
                              └──────────────┘                │
                                               ┌──────────────▼─────────┐
                              labels ─────────▶│  Evaluation harness    │
                                               └────────────────────────┘
```

**Unit triase adalah `alert_group`, bukan alert tunggal.** Satu nmap scan bisa
menghasilkan ratusan alert; mengirim semuanya ke LLM boros dan tidak realistis.

## 2. Komponen

### 2.1 Ingest (`ingest/`)

- Membaca `eve.json` (array JSON atau JSONL) dan memproses **hanya** event
  `event_type == "alert"`; event lain dicatat sebagai `skipped`.
- Idempotent: `event_id = sha1(timestamp + flow_id + signature_id + src + dst)`;
  duplikat diabaikan (`INSERT OR IGNORE`).
- Fungsi publik: `read_eve_events(path)`, `ingest_events(conn, events)`,
  `ingest_file(path, db_path=None)`.
- `ingest` mengimpor `normalize.normalize_alert` (satu-satunya normalizer
  kanonik).

### 2.2 Normalize (`normalize/`)

`normalize_alert(event)` memetakan field EVE ke skema internal `alerts`:
`timestamp→ts (UTC ISO8601)`, `src_ip`, `src_port`, `dest_ip→dst_ip`,
`dest_port→dst_port`, `proto`, `alert.signature_id`, `alert.signature`,
`alert.category`, `alert.severity→source_severity` (integer 1/2/3),
`http.*` (`http_method`, `http_url`, `http_status`, `user_agent`),
`payload_printable→payload_excerpt` (dipotong `PAYLOAD_MAX_CHARS`),
`raw_json` (payload asli utuh).

Bila `alert.*` tidak ada di nested, parser jatuh ke field top-level
(kompatibilitas log lama).

### 2.3 Grouping (`grouping/`)

- Kunci dasar: `group_key = "signature_id|src_ip|dst_ip"`.
- **Identitas grup**: `(group_key, first_ts)`, dijaga unique index
  `idx_alert_groups_unique_window`.
- Jendela: alert berurutan dengan kunci sama dan jarak `<= GROUP_WINDOW_SECONDS`
  (default 60) masuk grup yang sama. Gap lebih besar memulai grup baru.
- Menyimpan `first_ts`, `last_ts`, `alert_count`, `dst_ports` (JSON array),
  `category`, `source_severity`.
- `persist_groups(conn)` menghitung ulang **seluruh** alert. Semua
  `alerts.group_id` di-reset lalu grup kosong lama dihapus. Panggil hanya dengan
  set alert penuh (bukan subset).

### 2.4 Enrichment (`enrich/`)

Membangun `TriageContext` untuk satu grup:

| Field | Sumber |
|---|---|
| `signature`, `category`, `source_severity`, `signature_id` | alert |
| `alert_count`, `duration_seconds`, `dst_ports` | grup |
| `src_role`, `dst_role`, `dst_criticality` | `config/assets.yaml` |
| `dst_service` | peta port→layanan (80/http, 443/https, 22/ssh, …) |
| `related_signatures` | signature lain dari `src_ip` sama dalam 10 menit |
| `http_method`, `http_url`, `http_status`, `user_agent` | field `http` EVE |
| `payload_excerpt` | payload, **tidak tepercaya** |

Dengan `ENRICHMENT=off` (atau `enrichment="off"`), field peran/kritikalitas/
service/`related_signatures` **dihilangkan sepenuhnya** dari context dan prompt.
Ini yang dipakai untuk eksperimen ablasi.

Fungsi: `build_triage_context(alerts, ...)`, `build_context_from_group(conn, id)`.

### 2.5 Triage (`triage/`)

- `prompt.py`: memuat system prompt (`prompts/triage_v1.system.txt`) dan
  merender `prompts/triage_v1.user.jinja`; `sanitize_text` membuang karakter
  kontrol dan menetralkan tag breakout `</alert_data>`.
- `schema.py`: `TriageOutput` (Pydantic) — `verdict`, `severity`,
  `attack_category`, `confidence`, `summary`, `reasoning`, `indicators`,
  `recommended_actions`. Confidence menerima 0–1 atau 0–100 (persen
  dinormalisasi ke 0–1).
- `engine.py`: merangkai prompt + schema + klien. Kontrak klien ada di
  `llm/base.py` (`LLMClient`), dengan dua implementasi:
  `llm/ollama_client.py` (lokal) dan `llm/openai_compat_client.py` (cloud
  OpenAI-compatible). Provider dipilih lewat `LLM_PROVIDER`.
- `service.py`: orkestrasi tingkat aplikasi — `triage_group` (dengan cache),
  `triage_batch`, `as_enrichment`. Menyimpan hasil + respons mentah ke
  `triage_results` di bawah `eval_runs` bertipe `live`. `eval_runs.config_json`
  menyimpan `provider`, `base_url` (tanpa API key), `model`, dan `prompt_version`.
- Cache: lewati inferensi bila sudah ada hasil untuk
  `(group_id, model, prompt_version, enrichment)` kecuali `force=True`.

### 2.6 API (`api/`)

Berjalan sebagai kontainer `soclab-api` (lihat `docker-compose.yml` root),
port `127.0.0.1:8000`. FastAPI, route di **root** (tanpa prefix `/api/v1`),
CORS hanya origin lokal. `lifespan` menjalankan `init_db()` sebelum melayani
permintaan.

| Method | Path | Fungsi |
|---|---|---|
| GET | `/` | Info API + model + prompt version |
| GET | `/health` | Status DB + provider LLM |
| GET | `/groups` | Daftar grup (filter `status`, `severity`, `since`, `until`, `limit`, `offset`) |
| GET | `/groups/{id}` | Detail grup + alert + label + triase terakhir + feedback |
| POST | `/groups/{id}/triage` | Triase satu grup (`model`, `prompt_version`, `enrichment`, `force`) |
| POST | `/triage/batch` | Triase banyak grup (`split`, `limit`, `force`) |
| POST | `/feedback` | Umpan balik analis (`triage_result_id`, `is_correct`, …) |
| GET | `/eval/runs` | Daftar run evaluasi |
| GET | `/eval/runs/{id}` | Detail metrik + error run |
| POST | `/ingest` | Ingest file EVE (`path`, `group`) |
| GET | `/stats` | Ringkasan dashboard |

### 2.7 Dashboard (`dashboard/app.py`)

Berjalan sebagai kontainer `soclab-dashboard`, port `127.0.0.1:8501`, membaca
`data/soc.db` yang sama dengan API/CLI (tidak bergantung pada API).

Empat tab:

1. **Ringkasan** — metrik jumlah alert/grup/label/triase, distribusi severity
   GT vs triase, split, status layanan (provider LLM).
2. **Grup & Triase** — tabel grup (filter status/severity), detail grup +
   alert mentah, tombol triase, tampilan hasil + flag inkonsistensi, form
   feedback analis.
3. **Evaluasi** — pilih run, metrik T1/T2/T3 + CI, confusion matrix severity,
   tabel per kelas, daftar FP/FN, metrik operasional.
4. **Replay / Ingest** — muat file EVE ke database, hitung grup, triase batch;
   ringkasan status pipeline dan konfigurasi aktif.

### 2.8 Evaluation Harness (`eval/`)

Dijelaskan penuh di `EVALUATION.md`. Ringkas:

- `metrics.py` — T1 (biner), T2 (multikelas severity), T3 (uncertain handling),
  T4 (kategori), metrik operasional, bootstrap CI F1.
- `baselines.py` — B0 majority, B1 Suricata severity, B2 category rule.
- `report.py` — laporan MD + JSON config + confusion PNG + error CSV.
- `run.py` — jalankan inferensi/evaluasi per split, `--limit` stratified per
  `gt_attack_type`, atau `--run-id` untuk evaluasi ulang tanpa inferensi.
- `injection.py` — harness uji prompt injection + injection success rate.

Hasil masuk tabel `eval_runs` (metrik JSON) dan artefak ditulis ke `reports/`.

## 3. Struktur Folder

```
.
├── AGENTS.md  PLAN.md  ARCHITECTURE.md  DATABASE.md
├── LLM_SPEC.md  LAB_SETUP.md  EVALUATION.md  REPORT_AND_DEMO.md
├── REVIEW.md  README.md
├── pyproject.toml           # Paket editable (src layout) + konfigurasi pytest
├── .env.example
├── requirements.txt
├── docker-compose.yml       # seluruh stack: include lab/ + api + dashboard + cli
├── docker/
│   └── soc.Dockerfile       # image aplikasi (FastAPI, Streamlit, CLI)
├── config/
│   └── assets.yaml
├── prompts/
│   ├── triage_v1.system.txt
│   └── triage_v1.user.jinja
├── lab/
│   ├── docker-compose.yml   # definisi lab (di-include oleh compose root)
│   ├── suricata/            # suricata.yaml, classification/reference, rules/
│   ├── attacker/ benign/    # Dockerfile
│   ├── scripts/             # port_scan, sqli, xss, dir_enum, brute_force, …
│   └── wordlists/           # users, passwords, paths
├── data/
│   ├── raw/                 # eve_synthetic.json, attack_log.jsonl (jangan commit besar)
│   ├── samples/             # eve_sample.json, injection_tests.json
│   └── soc.db               # (gitignored)
├── scripts/
│   ├── smoke_test.py
│   └── generate_synthetic_data.py
├── src/soc_assistant/
│   ├── config.py
│   ├── cli.py
│   ├── labeling.py
│   ├── ingest/  normalize/  grouping/  enrich/
│   ├── llm/                 # base.py (kontrak), ollama_client.py,
│   │                        # openai_compat_client.py, factory.py
│   ├── triage/              # schema.py, prompt.py, engine.py, service.py
│   ├── db/                  # schema.sql, schema.py (migrasi), repo.py
│   ├── api/                 # main.py, routes.py
│   └── eval/                # run.py, metrics.py, baselines.py, report.py, injection.py
├── dashboard/app.py
├── reports/                 # artefak evaluasi (csv, png, md)
└── tests/
```

## 4. Konfigurasi (`.env.example`)

```ini
# Provider: ollama (lokal) atau openai_compat (cloud)
LLM_PROVIDER=ollama
LLM_BASE_URL=https://ai.databyte.co.id/v1
LLM_API_KEY=            # hanya di .env, jangan di-commit
LLM_MODEL=deepseek/deepseek-v4.1-flash
LLM_TIMEOUT_SECONDS=120

# Ollama (dipakai saat LLM_PROVIDER=ollama)
# Docker: host.docker.internal agar container bisa menjangkau Ollama di host.
OLLAMA_URL=http://host.docker.internal:11434
OLLAMA_MODEL=qwen2.5:7b-instruct
OLLAMA_TIMEOUT_SECONDS=300

LLM_TEMPERATURE=0
LLM_SEED=42
LLM_NUM_CTX=4096
LLM_NUM_PREDICT=1200
PROMPT_VERSION=v1
ENRICHMENT=on
GROUP_WINDOW_SECONDS=60
PAYLOAD_MAX_CHARS=500
DB_PATH=data/soc.db
OUTPUT_LANGUAGE=id
ASSETS_PATH=config/assets.yaml
SPLIT_SEED=42
SPLIT_DEV_RATIO=0.3
```

Semua path relatif diselesaikan terhadap root repo via
`settings.resolved_db_path()` / `settings.resolved_path()`.

## 5. Prinsip Desain

1. **Provider terkonfigurasi:** inferensi hanya lewat provider di `LLM_PROVIDER`
   (`ollama` lokal atau `openai_compat` cloud). API key hanya di `.env`; data
   yang dikirim ke provider cloud hanya data lab sintetis.
2. **Auditable:** respons mentah, versi prompt, model, enrichment, dan latensi
   selalu tersimpan.
3. **Human-in-the-loop:** LLM hanya memberi saran teks; tidak ada aksi otomatis
   (blokir IP, dsb.).
4. **Reproducible:** seed tetap, versi prompt tercatat, split dev/test dibekukan
   (`app_meta.split_frozen`).
5. **Modular:** modul triase tidak bergantung pada Suricata; sumber lain cukup
   menambah parser di `ingest/` + `normalize/`.
6. **Satu kontrak klien:** `normalize.normalize_alert` untuk normalisasi, dan
   `llm.base.LLMClient` sebagai kontrak tunggal kedua provider untuk menghindari
   duplikasi logika triase.
