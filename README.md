# SOC Assistant — Triase Alert Suricata Berbasis LLM Lokal

Sistem triase alert IDS Suricata memakai LLM lokal (Ollama). Alert EVE JSON
dinormalisasi, dikelompokkan, diperkaya konteks aset, lalu dinilai oleh LLM:
verdict, severity, kategori serangan, ringkasan, dan saran tindakan. Hasilnya
dievaluasi terhadap label ground truth (precision/recall/F1 + analisis FP/FN).

**Semua inferensi lokal. Tidak ada API cloud.**

## 1. Prasyarat

- Python 3.11+ (diuji pada 3.14)
- [Ollama](https://ollama.com) berjalan di `http://localhost:11434`
- (Opsional) Docker Desktop untuk menjalankan lab Suricata + DVWA

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # sesuaikan bila perlu
ollama pull qwen2.5:7b-instruct
```

## 2. Menjalankan Cepat (tanpa Docker)

Repo sudah menyertakan dataset sintetis siap pakai di
`data/raw/eve_synthetic.json` + `data/raw/attack_log.jsonl`
(549 alert → 160 grup). Dataset ini **sintetis** untuk demo/pipeline ketika
lab Docker tidak tersedia; lihat `LAB_SETUP.md` §7 dan `EVALUATION.md` §7.

```bash
# 1) Bangun database dari nol: ingest -> group -> label -> split
PYTHONPATH=src python3 -m soc_assistant.cli pipeline \
  --eve data/raw/eve_synthetic.json \
  --attack-log data/raw/attack_log.jsonl

# 2) Cek isi database
PYTHONPATH=src python3 -m soc_assistant.cli status

# 3) Baseline rule-based pada split test (tanpa LLM)
PYTHONPATH=src python3 -m soc_assistant.eval.baselines --split test

# 4) Evaluasi LLM pada subset kecil (stratified per attack_type)
PYTHONPATH=src python3 -m soc_assistant.eval.run \
  --split dev --limit 7 --name pilot-dev-diverse
```

> **Catatan `PYTHONPATH`**: proyek memakai `src/` layout, jadi semua perintah
> Python dijalankan dari root repo dengan `PYTHONPATH=src`.
> Dashboard (`streamlit run dashboard/app.py`) menambahkan `src` sendiri, jadi
> tidak butuh `PYTHONPATH`.

### Regenerasi dataset sintetis

```bash
python3 scripts/generate_synthetic_data.py
```

Menghasilkan:
- `data/raw/eve_synthetic.json` — seluruh alert (format EVE dengan `alert` nested)
- `data/raw/attack_log.jsonl` — log run untuk pelabelan otomatis
- `data/samples/eve_sample.json` — 40 alert beragam untuk demo manual
- `data/samples/injection_tests.json` — 6 kasus uji prompt injection

## 3. Menjalankan dengan Lab Docker (data nyata)

```bash
# Nyalakan Suricata + DVWA + attacker + benign (network internal 172.28.0.0/24)
docker compose -f lab/docker-compose.yml up -d --build
```

Jalankan skenario serangan **di dalam kontainer attacker** (butuh konfirmasi
`LAB_ACK=I_AM_IN_THE_LAB`):

```bash
docker compose -f lab/docker-compose.yml exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/port_scan.sh
```

Ganti nama skrip sesuai skenario: `sqli.sh`, `xss.sh`, `dir_enum.sh`,
`brute_force.sh`, `prompt_injection.sh`. Trafik benign dijalankan di kontainer
`benign` dengan `benign_traffic.sh`.

Alert Suricata tertulis ke `data/raw/eve.json` pada host, log serangan ke
`data/raw/attack_log.jsonl`. Setelah itu ulangi pipeline pada data nyata:

```bash
PYTHONPATH=src python3 -m soc_assistant.cli pipeline \
  --eve data/raw/eve.json --attack-log data/raw/attack_log.jsonl
```

Detail topologi, aturan, dan etika ada di `LAB_SETUP.md`.

## 4. Backend API (FastAPI)

```bash
PYTHONPATH=src python3 -m uvicorn soc_assistant.api.main:app --reload
```

- Dokumentasi interaktif: <http://127.0.0.1:8000/docs>
- Route berada di root (tanpa prefix `/api/v1`), CORS hanya origin lokal.

Endpoint utama:

| Method | Path | Fungsi |
|---|---|---|
| GET | `/` | Info API, model, prompt version |
| GET | `/health` | Status service + ketersediaan model Ollama |
| GET | `/groups` | Daftar grup (filter `status`, `severity`, `split`, `limit`) |
| GET | `/groups/{id}` | Detail grup + label + hasil triase |
| POST | `/groups/{id}/triage` | Triase satu grup |
| POST | `/triage/batch` | Triase banyak grup (`limit`) |
| POST | `/feedback` | Simpan umpan balik analis |
| GET | `/eval/runs` | Daftar run evaluasi |
| GET | `/eval/runs/{id}` | Detail metrik run |
| POST | `/ingest` | Ingest file EVE, opsional hitung grup |
| GET | `/stats` | Ringkasan isi database |

## 5. Dashboard (Streamlit)

```bash
python3 -m streamlit run dashboard/app.py
```

Empat tab:
1. **Ringkasan** — jumlah alert/grup/label/triase, distribusi severity, split, status Ollama.
2. **Grup & Triase** — tabel grup + filter, detail grup, tombol triase, form feedback.
3. **Evaluasi** — metrik T1/T2/T3, confusion matrix, tabel FP/FN per run.
4. **Replay / Ingest** — muat file EVE, hitung grup, triase batch untuk demo.

## 6. CLI

Semua perintah dari root repo dengan `PYTHONPATH=src`.

| Perintah | Fungsi |
|---|---|
| `python -m soc_assistant.cli init-db` | Buat/migrasi skema database |
| `python -m soc_assistant.cli ingest <file>` | Ingest EVE JSON/JSONL (idempotent) |
| `python -m soc_assistant.cli group [--window 60]` | Hitung grup alert |
| `python -m soc_assistant.cli label --attack-log <file> [--no-split]` | Label otomatis |
| `python -m soc_assistant.cli split [--dev-ratio 0.3] [--force]` | Split dev/test stratified |
| `python -m soc_assistant.cli triage [--split dev] [--limit N]` | Triase LLM |
| `python -m soc_assistant.cli status` | Ringkasan isi database |
| `python -m soc_assistant.cli pipeline --eve <f> --attack-log <f>` | ingest→group→label→split |

Evaluasi:

```bash
# Baseline rule-based (tanpa Ollama)
PYTHONPATH=src python -m soc_assistant.eval.baselines --split test

# Evaluasi LLM penuh pada split test
PYTHONPATH=src python -m soc_assistant.eval.run --split test \
  --model qwen2.5:7b-instruct --enrichment on --name full-test

# Evaluasi ulang run yang sudah ada (tanpa inferensi baru)
PYTHONPATH=src python -m soc_assistant.eval.run --run-id 1
```

Artefak ditulis ke `reports/`: `report_<name>.md`, `config_<name>.json`,
`metrics_runs.csv`, `model_comparison.csv`, `confusion_<name>.png`,
`errors_<name>.csv`, `baselines_test.csv`.

## 7. Testing

```bash
PYTHONPATH=src:. pytest -q
```

Semua test memakai database sementara (`tmp_path`); `data/soc.db` produksi
tidak pernah disentuh.

## 8. Struktur Proyek

```
.
├── .env.example            # Konfigurasi (model, URL, DB, window, dsb.)
├── config/assets.yaml      # Inventaris aset untuk enrichment
├── data/
│   ├── soc.db              # Database SQLite (jangan di-commit)
│   ├── raw/                # eve.json / eve_synthetic.json / attack_log.jsonl
│   └── samples/            # Sampel demo + injection_tests.json
├── prompts/
│   ├── triage_v1.system.txt
│   └── triage_v1.user.jinja
├── src/soc_assistant/
│   ├── config.py           # Pydantic-settings dari .env
│   ├── normalize/          # Normalisasi EVE -> record alert
│   ├── ingest/             # Baca EVE JSON/JSONL, idempotent insert
│   ├── grouping/           # Grouping per (signature, src, dst) + window
│   ├── enrich/             # Konteks aset + korelasi alert
│   ├── labeling.py         # Pelabelan otomatis + split stratified
│   ├── llm/ollama_client.py# Klien Ollama (structured output, retry)
│   ├── triage/             # Schema, prompt, engine, service
│   ├── eval/               # metrics, baselines, report, run, injection
│   ├── db/                 # schema.sql, schema.py (migrasi), repo.py
│   ├── api/                # FastAPI main + routes
│   └── cli.py              # CLI
├── dashboard/app.py        # Streamlit dashboard
├── lab/                    # docker-compose, suricata, scripts, wordlists
├── scripts/
│   ├── smoke_test.py       # Uji satu alert ke Ollama
│   └── generate_synthetic_data.py
├── tests/                  # 98 test (unit + integrasi)
├── reports/                # Artefak evaluasi
├── PLAN.md · ARCHITECTURE.md · DATABASE.md · LLM_SPEC.md
├── LAB_SETUP.md · EVALUATION.md · REPORT_AND_DEMO.md · REVIEW.md
```

## 9. Catatan Penting

- Semua inferensi LLM **lokal** via Ollama; tidak ada API cloud.
- Konfigurasi lewat `.env` / `config.py`, tidak di-hardcode.
- Deterministik: `temperature=0`, `seed=42`.
- Keluaran LLM divalidasi Pydantic; jika invalid retry maksimal 2× (total 3 percobaan),
  lalu dicatat `valid_json=0` beserta respons mentah.
- Payload alert adalah **data tidak tepercaya** (bisa berisi prompt injection);
  prompt menandainya sebagai data, bukan instruksi.
- Semua serangan hanya di dalam lab Docker lokal (`172.28.0.0/24`).
- `data/soc.db`, `.env`, dan `.venv/` tidak di-commit.
