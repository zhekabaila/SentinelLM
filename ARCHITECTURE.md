# ARCHITECTURE.md — Arsitektur Sistem

## 1. Gambaran Alur

```
┌──────────┐  EVE JSON   ┌─────────┐   ┌───────────┐   ┌────────────┐
│ Suricata │ ──────────▶ │ Ingest  │──▶│ Normalize │──▶│  Grouping  │
└──────────┘ (file/tail) └─────────┘   └───────────┘   └─────┬──────┘
                                                              │
                                  assets.yaml ──▶ ┌───────────▼──────────┐
                                                  │      Enrichment      │
                                                  └───────────┬──────────┘
                                                              │ context
                                                  ┌───────────▼──────────┐
                                    Ollama  ◀───▶ │    Triage Engine     │
                                  (qwen2.5:7b)    │ prompt+schema+retry  │
                                                  └───────────┬──────────┘
                                                              │
                               ┌──────────────┐   ┌───────────▼──────────┐
                               │  Dashboard   │◀─▶│ FastAPI  +  SQLite   │
                               │  (Streamlit) │   └───────────┬──────────┘
                               └──────────────┘               │
                                                  ┌───────────▼──────────┐
                                  labels ───────▶ │  Evaluation harness  │
                                                  └──────────────────────┘
```

**Unit triase adalah `alert_group`, bukan alert tunggal.** Satu nmap scan bisa menghasilkan ratusan alert, dan mengirim semuanya ke LLM boros dan tidak realistis.

## 2. Komponen

### 2.1 Ingest (`ingest/`)
- Membaca `eve.json` (mode **batch** dari file, mode **tail** untuk live, mode **replay** untuk demo dengan jeda antar event).
- Hanya memproses event dengan `event_type == "alert"`. Event `http`/`dns`/`flow` boleh disimpan sebagai konteks pendukung (opsional, fase lanjut).
- Idempotent: `event_id = sha1(timestamp + flow_id + signature_id + src + dst)`; duplikat diabaikan.

### 2.2 Normalize (`normalize/`)
Memetakan field EVE ke skema internal (lihat `DATABASE.md` tabel `alerts`):
`timestamp→ts (UTC ISO8601)`, `src_ip`, `src_port`, `dest_ip→dst_ip`, `dest_port→dst_port`, `proto`, `alert.signature_id`, `alert.signature`, `alert.category`, `alert.severity→source_severity`, `http.*`, `payload_printable→payload_excerpt` (dipotong 500 karakter).

### 2.3 Grouping (`grouping.py`)
- Kunci grup: `(signature_id, src_ip, dst_ip)`.
- Jendela: alert dengan kunci sama dan jarak antar alert ≤ `GROUP_WINDOW_SECONDS` (default 60) masuk grup yang sama.
- Simpan `count`, `first_ts`, `last_ts`, `dst_ports` (set), `representative_alert_id` (alert pertama).

### 2.4 Enrichment (`enrich/`)
Membangun objek `TriageContext` untuk satu grup:

| Field | Sumber |
|---|---|
| `signature`, `category`, `source_severity`, `reference` | alert + metadata rule |
| `count`, `duration_seconds`, `dst_ports` | grup |
| `src_role`, `dst_role`, `dst_criticality` | `config/assets.yaml` (inventory sederhana) |
| `dst_service` | peta port→layanan (80/http, 22/ssh, dst.) |
| `related_signatures` | signature lain dari `src_ip` yang sama dalam 10 menit terakhir (korelasi) |
| `http_method`, `http_url`, `http_status`, `user_agent` | field `http` EVE bila ada |
| `payload_excerpt` | payload, maksimal 500 karakter, **tidak tepercaya** |

Enrichment harus bisa **dimatikan** lewat flag (`ENRICHMENT=off`) untuk eksperimen ablasi.

### 2.5 Triage Engine (`triage/`)
- Membangun prompt dari `TriageContext` (lihat `LLM_SPEC.md`).
- Memanggil Ollama dengan structured output, `temperature=0`, `seed=42`.
- Validasi Pydantic, retry ≤ 2, simpan respons mentah dan latensi.
- Cache: lewati jika sudah ada hasil untuk `(group_id, model, prompt_version, enrichment_flag)`.

### 2.6 API (`api/`)
FastAPI, semua respons JSON.

| Method | Path | Fungsi |
|---|---|---|
| POST | `/ingest` | Ingest file EVE (path lokal atau upload) |
| GET | `/groups` | Daftar grup (filter: status, severity, rentang waktu) |
| GET | `/groups/{id}` | Detail grup + alert anggota + hasil triase terakhir |
| POST | `/groups/{id}/triage` | Jalankan triase (body: `model`, `prompt_version` opsional) |
| POST | `/triage/batch` | Triase semua grup yang belum dinilai |
| POST | `/feedback` | Umpan balik analis atas hasil triase |
| GET | `/stats` | Ringkasan dashboard |
| GET | `/eval/runs` · `/eval/runs/{id}` | Daftar dan detail hasil evaluasi |
| GET | `/health` | Cek API, DB, dan Ollama |

### 2.7 Dashboard (`dashboard/app.py`)
Halaman:
1. **Antrean Alert:** tabel grup diurutkan severity hasil LLM, badge warna, tombol "Triase".
2. **Detail Grup:** konteks, alert mentah, ringkasan LLM, saran tindakan, form feedback (benar/salah + severity yang benar).
3. **Evaluasi:** pilih run, tampilkan precision/recall/F1, confusion matrix, daftar FP/FN, perbandingan model.
4. **Replay:** tombol untuk memutar sample EVE seolah live (untuk demo video).

### 2.8 Evaluation Harness (`eval/`)
Dijelaskan penuh di `EVALUATION.md`. Dijalankan lewat CLI, hasil masuk tabel `eval_runs` dan `eval_items`.

## 3. Struktur Folder

```
soc-assistant/
├── AGENTS.md  PLAN.md  ARCHITECTURE.md  DATABASE.md
├── LLM_SPEC.md  LAB_SETUP.md  EVALUATION.md  REPORT_AND_DEMO.md
├── README.md
├── .env.example
├── requirements.txt
├── config/
│   └── assets.yaml
├── prompts/
│   ├── triage_v1.system.txt
│   └── triage_v1.user.jinja
├── lab/
│   ├── docker-compose.yml
│   ├── suricata/            # suricata.yaml, rules
│   └── scripts/             # attack_*.sh, benign_*.sh, safety.sh
├── data/
│   ├── raw/                 # eve.json, attack_log.jsonl (jangan commit yang besar)
│   ├── samples/             # sample kecil untuk demo dan test
│   └── soc.db               # (gitignored)
├── src/soc_assistant/
│   ├── config.py
│   ├── cli.py
│   ├── ingest/
│   ├── normalize/
│   ├── grouping.py
│   ├── enrich/
│   ├── llm/                 # ollama_client.py
│   ├── triage/              # engine.py, schema.py, prompt.py
│   ├── db/                  # schema.sql, repo.py
│   ├── api/                 # main.py, routes/
│   └── eval/                # run.py, metrics.py, baselines.py, report.py
├── dashboard/app.py
├── notebooks/               # eksplorasi dan grafik laporan
├── reports/                 # output evaluasi (csv, png)
└── tests/
```

## 4. Konfigurasi (`.env.example`)

```ini
OLLAMA_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:7b-instruct
OLLAMA_TIMEOUT_SECONDS=120
LLM_TEMPERATURE=0
LLM_SEED=42
LLM_NUM_CTX=4096
PROMPT_VERSION=v1
ENRICHMENT=on
GROUP_WINDOW_SECONDS=60
PAYLOAD_MAX_CHARS=500
DB_PATH=data/soc.db
OUTPUT_LANGUAGE=id
```

## 5. Prinsip Desain

1. **Lokal penuh:** tidak ada panggilan jaringan keluar selain ke Ollama lokal.
2. **Auditable:** respons mentah, versi prompt, model, dan latensi selalu tersimpan.
3. **Human-in-the-loop:** LLM hanya memberi saran. Tidak ada aksi otomatis (blokir IP, dsb.).
4. **Reproducible:** seed tetap, versi prompt tercatat, split dev/test tetap.
5. **Modular:** modul triase tidak bergantung pada Suricata. Sumber lain (Wazuh) cukup menambah parser di `ingest/` dan `normalize/`.
