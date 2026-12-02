# 13 — Operasional

Panduan menjalankan, memverifikasi, merawat, dan menghentikan sistem.

Semua perintah dijalankan dari **root repo** dan memakai Docker Compose. Host
tidak perlu Python atau venv.

---

## 1. Prasyarat

| Kebutuhan | Catatan |
|---|---|
| Docker Desktop / Engine + Compose v2 | `docker compose version` |
| `.env` | `test -f .env \|\| cp .env.example .env` |
| Provider LLM | Ollama di host **atau** API key cloud |
| Port bebas | `8080`, `8000`, `8501` |
| Disk | Image + dataset kecil (< 2 GB) |

---

## 2. Setup Awal

```bash
# 1. masuk root repo
cd SentinelLM

# 2. siapkan .env (sekali)
test -f .env || cp .env.example .env
# edit .env: LLM_PROVIDER, LLM_MODEL, LLM_API_KEY bila memakai cloud

# 3. build image aplikasi
docker compose build

# 4. nyalakan seluruh stack
docker compose up -d --build

# 5. cek status
docker compose ps
```

Layanan yang berjalan:

| Service | URL | Healthcheck |
|---|---|---|
| `dvwa` (lab) | via `dvwa-entry` | — |
| `dvwa-entry` | `http://127.0.0.1:8080` | — |
| `suricata` | — | — |
| `api` | `http://127.0.0.1:8000` | `/health` tiap 15 s |
| `dashboard` | `http://127.0.0.1:8501` | `/_stcore/health` tiap 15 s |

`cli` tidak ikut `up` (profil `tools`); dipanggil satu kali pakai.

---

## 3. Verifikasi Cepat

```bash
docker compose ps
curl -s http://127.0.0.1:8000/health | python3 -m json.tool
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/login.php
curl -s http://127.0.0.1:8000/stats | python3 -m json.tool
```

Yang diharapkan:

- `status: "ok"` pada `/health` (database + provider sehat).
- DVWA mengembalikan `200`.
- `/stats` menampilkan jumlah alert/grup/label.

---

## 4. `execute.sh` — Satu Perintah End-to-End

```bash
./execute.sh
```

Alur internal (urutan langkah):

```mermaid
flowchart TD
    P["1. Preflight<br/>Docker, .env, image"] --> B["2. Build image"]
    B --> BK["3. Cadangkan data lama<br/>data/backup/TIMESTAMP"]
    BK --> R["4. Reset DB + siapkan data"]
    R --> L{"Dataset?"}
    L -->|lab + collect| COL["Rekam serangan lab<br/>N ronde"]
    L -->|synthetic| SYN["Generate dataset sintetis"]
    L -->|lab| USE["Pakai eve.json + attack_log"]
    COL --> PIPE["5. Pipeline<br/>ingest → group → label → split"]
    SYN --> PIPE
    USE --> PIPE
    PIPE --> BASE["6. Baseline B0/B1/B2"]
    BASE --> M["7. Evaluasi utama<br/>enrichment on"]
    M --> N["8. Ablasi<br/>enrichment off"]
    N --> C{"--compare-models?"}
    C -->|ya| CMP["9. Evaluasi pembanding"]
    C -->|tidak| INJ
    CMP --> INJ["10. Uji prompt injection"]
    INJ --> T["11. pytest"]
    T --> REP["12. build_report_data<br/>REPORT_DATA.md"]
```

### Opsi

| Opsi | Arti |
|---|---|
| `--dataset synthetic\|lab` | Sumber data (default `synthetic`) |
| `--collect-lab` | Rekam serangan lab sebelum pipeline (butuh stack aktif) |
| `--rounds N` | Jumlah ronde serangan (default 10) |
| `--limit N` | Batasi grup test per run (0 = semua) |
| `--provider NAME` | `ollama` / `openai_compat` (default `.env`) |
| `--model NAME` | Model (default `.env`) |
| `--main-run NAME` | Nama run utama (default `full-test`) |
| `--noenrich-run NAME` | Nama run ablasi (default `full-test-noenrich`) |
| `--compare-models LIST` | `"provider:model,provider:model"` |
| `--db PATH` | DB lain untuk pilot |
| `--skip-build` | Jangan build image |
| `--skip-backup` | Jangan cadangkan data |
| `--skip-reset` | Lanjutkan DB lama |
| `--skip-baseline` | Lewati baseline |
| `--skip-enrich-off` | Lewati ablasi |
| `--skip-injection` | Lewati uji injeksi |
| `--skip-tests` | Lewati pytest |
| `--skip-eval` | Hanya data + baseline |
| `--skip-main-eval` | Lanjutkan tanpa ulang run utama |
| `-h`, `--help` | Bantuan |

### Contoh

```bash
# evaluasi penuh dataset sintetis
./execute.sh

# perbandingan model
./execute.sh --compare-models "openai_compat:databyte-m1,openai_compat:MiniMax-M3"

# data lab yang sudah direkam
./execute.sh --dataset lab

# rekam lab otomatis 5 ronde
./execute.sh --dataset lab --collect-lab --rounds 5

# cepat saat mencoba konfigurasi
./execute.sh --limit 20 --skip-injection
```

### Perilaku terhadap data lama

- Tanpa `--skip-backup`, data lama dicadangkan ke
  `data/backup/<stamp>/` (DB, WAL, raw, samples, reports).
- Tanpa `--skip-reset`, DB dihapus dan artefak laporan lama dibersihkan agar
  tidak tercampur run baru.
- `--db` memakai database terpisah; gunakan untuk pilot agar DB utama aman.
- Log lengkap: `reports/execute_<stamp>.log`.

---

## 5. Perintah Manual per Tahap

```bash
# 0. init DB
docker compose run --rm cli -m soc_assistant.cli init-db

# 1. ingest
docker compose run --rm cli -m soc_assistant.cli ingest data/raw/eve.json

# 2. grouping
docker compose run --rm cli -m soc_assistant.cli group

# 3. label + split
docker compose run --rm cli -m soc_assistant.cli label \
  --attack-log data/raw/attack_log.jsonl

# 4. triase batch
docker compose run --rm cli -m soc_assistant.cli triage --split test --enrichment on

# 5. status
docker compose run --rm cli -m soc_assistant.cli status

# 6. evaluasi
docker compose run --rm cli -m soc_assistant.eval.run \
  --split test --provider openai_compat --model deepseek-v4.1-flash \
  --prompt-version v1 --enrichment on --name "full-test"

# 7. baseline
docker compose run --rm cli -m soc_assistant.eval.baselines --split test

# 8. injeksi
docker compose run --rm cli -m soc_assistant.eval.injection --model deepseek-v4.1-flash

# 9. paket data laporan
docker compose run --rm cli scripts/build_report_data.py

# 10. test
docker compose run --rm cli -m pytest -q
```

Satu perintah untuk ingest → group → label → split:

```bash
docker compose run --rm cli -m soc_assistant.cli pipeline \
  --eve data/raw/eve.json \
  --attack-log data/raw/attack_log.jsonl
```

---

## 6. Siklus Harian

```mermaid
stateDiagram-v2
    [*] --> Start: docker compose up -d
    Start --> Verify: curl /health
    Verify --> Ingest: data baru
    Ingest --> Triage: dashboard / CLI
    Triage --> Feedback: analis menilai
    Feedback --> Triage: grup berikutnya
    Triage --> Evaluate: konfigurasi final
    Evaluate --> Stop: docker compose down
    Stop --> [*]
```

Hal yang perlu diingat:

- Ingest idempotent; menjalankan ulang aman.
- Triase batch melewati grup yang sudah punya hasil live untuk kombinasi
  model/prompt/enrichment yang sama; pakai `--force` bila ingin mengulang.
- Split dibekukan; jangan `--force-split` setelah evaluasi test dimulai.

---

## 7. Backup, Reset, dan Restore

### Backup

```bash
mkdir -p data/backup/manual
cp -p data/soc.db data/soc.db-wal data/soc.db-shm data/backup/manual/ 2>/dev/null || true
cp -p data/raw/eve.json data/raw/attack_log.jsonl data/backup/manual/ 2>/dev/null || true
cp -rp reports data/backup/manual/reports
```

### Reset database

```bash
rm -f data/soc.db data/soc.db-wal data/soc.db-shm
docker compose run --rm cli -m soc_assistant.cli pipeline \
  --eve data/raw/eve_synthetic.json \
  --attack-log data/raw/attack_log.jsonl --force-split
```

### Restore

```bash
docker compose down
cp -p data/backup/manual/soc.db data/soc.db
docker compose up -d
```

Pastikan tidak ada proses lain yang sedang menulis saat restore.

---

## 8. Restart dan Perubahan Kode

| Perubahan | Tindakan |
|---|---|
| Kode `src/`, `dashboard/`, `config/`, `prompts/` | `docker compose restart api dashboard` |
| `requirements.txt`, `pyproject.toml`, `Dockerfile` | `docker compose build && docker compose up -d` |
| `.env` | `docker compose up -d` (recreate container) |
| Skrip lab | tidak perlu rebuild (di-mount) |

Source di-mount **read-only**, jadi edit di host langsung terlihat.

---

## 9. Shutdown

```bash
docker compose down          # hentikan dan hapus container, data tetap
docker compose down -v       # hati-hati: hapus volume Docker
```

`down` tidak menghapus `./data` atau `./reports` karena keduanya bind mount.

---

## 10. Troubleshooting Operasional

| Gejala | Solusi |
|---|---|
| `docker compose` tidak dikenal | Docker Desktop terlalu lama; perbarui Compose v2 |
| `Docker daemon tidak aktif` | Nyalakan Docker Desktop |
| Port sudah dipakai | Hentikan layanan lain di 8000/8501/8080 |
| `ModuleNotFoundError: soc_assistant` | Jalankan lewat `docker compose run --rm cli`, bukan Python host |
| `/health` `degraded` | Cek bagian `database` dan `llm` pada respons |
| Cloud `401`/`402` | Key salah/kedaluwarsa atau kuota habis |
| Ollama tidak terjangkau | `OLLAMA_URL` harus `host.docker.internal` di container |
| DB terkunci | Tunggu evaluasi selesai; busy timeout 30 s |
| Dashboard kosong | Ingest data lewat tab Replay atau CLI |
| `eve.json` kosong | Jalankan lab sesuai [09-LAB](09-LAB.md) |
| `execute.sh` berhenti di preflight | Isi `.env` lalu ulangi |

Log:

```bash
docker compose logs --tail=100 api
docker compose logs --tail=100 dashboard
docker compose logs --tail=100 suricata
tail -n 100 reports/execute_*.log
```

---

## Dokumen Terkait

- [02-NETWORK](02-NETWORK.md) — port dan isolasi.
- [09-LAB](09-LAB.md) — menjalankan skenario.
- [12-KONFIGURASI](12-KONFIGURASI.md) — isi `.env`.
- [15-LAPORAN-ARTEFAK](15-LAPORAN-ARTEFAK.md) — output `execute.sh`.
