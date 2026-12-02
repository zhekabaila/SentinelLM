# 12 — Konfigurasi

Semua konfigurasi dibaca dari environment/`.env` melalui
`pydantic-settings` di `src/soc_assistant/config.py`. Tidak ada URL, model,
path DB, atau batas payload yang di-hardcode di modul lain.

---

## 1. Prioritas Konfigurasi

```mermaid
flowchart LR
    ENVV["Environment variable<br/>(docker compose / shell)"] --> P["Settings"]
    DOTENV[".env"] --> P
    DEFAULT["Default di config.py"] --> P
    P --> APP["Seluruh modul<br/>via settings"]

    COMPOSE["docker-compose.yml<br/>environment: DB_PATH"] --> ENVV

    classDef layer fill:#e8eef9,stroke:#5476a8,color:#172b4d
    classDef win fill:#e5f4e8,stroke:#559568,color:#173d25
    class ENVV,DOTENV,DEFAULT,COMPOSE layer
    class P,APP win
```

Urutan menang (dari kuat ke lemah):

1. Environment variable proses (termasuk `environment:` di
   `docker-compose.yml`).
2. File `.env` di root repo.
3. Default di `config.py`.

Catatan penting: `docker-compose.yml` **memaksa** `DB_PATH: data/soc.db` untuk
service `api`, `dashboard`, dan `cli`, agar bind mount `./data` selalu dipakai
meskipun `.env` host berisi path absolut. Override ini mengalahkan `.env`.

`.env` tidak wajib ada (compose memakai `required: false`), tetapi
`execute.sh` menyalin `.env.example` bila belum ada lalu berhenti agar diisi.

---

## 2. Variabel Provider

| Variabel | Default | Dipakai | Arti |
|---|---|---|---|
| `LLM_PROVIDER` | `ollama` | `config.py`, factory | `ollama` atau `openai_compat` |
| `OLLAMA_URL` | `http://localhost:11434` | OllamaClient | Base URL Ollama |
| `OLLAMA_MODEL` | `qwen2.5:7b-instruct` | OllamaClient | Model lokal |
| `OLLAMA_TIMEOUT_SECONDS` | `300` | OllamaClient | Timeout request (detik) |
| `LLM_BASE_URL` | `https://ai.databyte.co.id/v1` | OpenAICompatClient | Base URL cloud; **harus** memuat `/v1` |
| `LLM_API_KEY` | kosong | OpenAICompatClient | Bearer token; **rahasia** |
| `LLM_MODEL` | `deepseek-v4.1-flash` | OpenAICompatClient | Nama model cloud |
| `LLM_TIMEOUT_SECONDS` | `120` | OpenAICompatClient | Timeout request (detik) |

`.env.example` memakai `OLLAMA_URL=http://host.docker.internal:11434` karena
container menjangkau host lewat nama itu. Bila menjalankan aplikasi langsung di
host, ubah ke `http://localhost:11434`.

`LLM_PROVIDER` menerima alias: `openai`, `openai-compatible`, `databyte`,
`cloud` → semuanya dinormalisasi ke `openai_compat`.

---

## 3. Variabel Inferensi

| Variabel | Default | Arti |
|---|---|---|
| `LLM_TEMPERATURE` | `0` | Temperature; 0 untuk determinisme |
| `LLM_SEED` | `42` | Seed; hanya dipakai provider yang mendukung |
| `LLM_NUM_CTX` | `4096` | Context window |
| `LLM_NUM_PREDICT` | `2400` | Batas token output per panggilan |
| `PROMPT_VERSION` | `v1` | Versi prompt yang dimuat |
| `OUTPUT_LANGUAGE` | `id` | Bahasa untuk `summary`/`reasoning`/`recommended_actions` |

### Catatan `LLM_NUM_PREDICT`

Nilai default aktual adalah **2400** (`config.py`, `.env.example`). Model
reasoning cloud memakai sebagian jatah token untuk reasoning sebelum menulis
JSON; dengan 1200 sekitar 37% grup harus retry. Bila masih terpotong, klien
menaikkan `max_tokens` ke 4096 secara otomatis.

> `ARCHITECTURE.md` bagian 4 masih menampilkan `LLM_NUM_PREDICT=1200`
> (dokumen lama). Yang berlaku adalah 2400. Perbaiki dokumen itu bila
> dijadikan acuan.

---

## 4. Variabel Pipeline

| Variabel | Default | Arti |
|---|---|---|
| `ENRICHMENT` | `on` | `on`/`off`; `off` menghapus field tambahan dari prompt |
| `GROUP_WINDOW_SECONDS` | `60` | Gap maksimum antar alert dalam satu grup |
| `PAYLOAD_MAX_CHARS` | `500` | Panjang maksimum payload yang dikirim ke LLM |
| `DB_PATH` | `data/soc.db` | Path SQLite relatif root repo |
| `ASSETS_PATH` | `config/assets.yaml` | Inventaris aset + peta layanan |
| `SPLIT_SEED` | `42` | Seed split stratified |
| `SPLIT_DEV_RATIO` | `0.3` | Porsi `dev` (30%) |

`ENRICHMENT` juga bisa di-override per panggilan (`--enrichment`, request API,
radio dashboard) tanpa mengubah `.env`.

`GROUP_WINDOW_SECONDS` juga bisa di-override per perintah
(`cli group --window` / `cli pipeline --window`).

---

## 5. `config/assets.yaml`

```yaml
assets:
  "172.28.0.20":
    role: "web server internal"
    criticality: "high"
  "172.28.0.10":
    role: "host eksternal tidak dikenal"
    criticality: "low"
  "172.28.0.11":
    role: "host internal"
    criticality: "low"

services:
  "21": "ftp"
  "22": "ssh"
  "80": "http"
  "443": "https"
  "3306": "mysql"
  "8080": "http-alt"
  # ...
```

Aturan:

- Peran harus **netral**; jangan menulis "attacker" pada `172.28.0.10` karena
  itu membocorkan jawaban ke LLM.
- `criticality` dipakai prompt untuk pertimbangan severity.
- `services` memetakan `dst_port` ke nama layanan.
- File dibaca oleh `enrich.load_assets()`/`load_services()`.
- `ENRICHMENT=off` membuat semua field ini tidak dikirim.

---

## 6. Penanganan Rahasia

| Aturan | Implementasi |
|---|---|
| API key hanya di `.env` | `.env` ada di `.gitignore` |
| API key tidak masuk DB | `config_json` hanya berisi provider/base_url/model |
| API key tidak masuk log/respons | Klien tidak menulis header; `raw_response` hanya body |
| API key tidak masuk dashboard | Tab Replay hanya menampilkan `llm_api_key_set: true/false` |
| Contoh aman | `.env.example` berisi `LLM_API_KEY=` kosong |

Jangan pernah commit `.env`, `data/soc.db`, atau pcap besar.

---

## 7. Variabel yang Tidak Ada (sengaja)

- Tidak ada variabel untuk mengaktifkan aksi otomatis (blokir/isolasi).
- Tidak ada URL provider tambahan di kode; semua lewat `config.py`.
- Tidak ada seed split yang bisa diubah setelah split dibekukan tanpa `force`.

---

## 8. Contoh Konfigurasi

### A. Ollama lokal (default)

```dotenv
LLM_PROVIDER=ollama
OLLAMA_URL=http://host.docker.internal:11434
OLLAMA_MODEL=qwen2.5:7b-instruct
OLLAMA_TIMEOUT_SECONDS=300
ENRICHMENT=on
```

### B. Cloud OpenAI-compatible

```dotenv
LLM_PROVIDER=openai_compat
LLM_BASE_URL=https://ai.databyte.co.id/v1
LLM_API_KEY=isi-di-sini
LLM_MODEL=deepseek-v4.1-flash
LLM_TIMEOUT_SECONDS=120
LLM_NUM_PREDICT=2400
ENRICHMENT=on
```

Verifikasi model yang bisa dipanggil:

```bash
set -a && source .env && set +a
curl -s -H "Authorization: Bearer $LLM_API_KEY" "$LLM_BASE_URL/models" \
  | python3 -m json.tool | head -40
```

Jangan menebak ID model; sebagian ID di daftar berada di luar kuota plan dan
ditolak HTTP 402.

---

## Dokumen Terkait

- [05-LLM](05-LLM.md) — efek variabel inferensi pada prompt.
- [13-OPERASIONAL](13-OPERASIONAL.md) — setup `.env` saat menjalankan.
- [14-KEAMANAN](14-KEAMANAN.md) — pengelolaan rahasia.
- [09-LAB](09-LAB.md) — `assets.yaml` dan peran netral.
