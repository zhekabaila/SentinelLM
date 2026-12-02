# 07 — API FastAPI

API dipakai dashboard, skrip demo, dan integrasi eksternal. Semua route berada
di **root** (tanpa prefix `/api/v1`) sesuai `ARCHITECTURE.md`.

- **Base URL:** `http://127.0.0.1:8000`
- **Swagger:** `http://127.0.0.1:8000/docs`
- **OpenAPI JSON:** `http://127.0.0.1:8000/openapi.json`
- **Implementasi:** `src/soc_assistant/api/main.py`, `routes.py`
- **CORS:** hanya origin lokal (`localhost`/`127.0.0.1`, port 8000/8501)

---

## 1. Peta Endpoint

| # | Method | Path | Fungsi |
|---|---|---|---|
| 1 | `POST` | `/ingest` | Ingest file EVE, opsional langsung grouping |
| 2 | `GET` | `/groups` | Daftar grup dengan filter |
| 3 | `GET` | `/groups/{group_id}` | Detail grup + alert + label + triase + feedback |
| 4 | `POST` | `/groups/{group_id}/triage` | Triase satu grup |
| 5 | `POST` | `/triage/batch` | Triase batch per split |
| 6 | `POST` | `/feedback` | Simpan umpan balik analis |
| 7 | `GET` | `/stats` | Ringkasan isi database |
| 8 | `GET` | `/eval/runs` | Daftar run evaluasi |
| 9 | `GET` | `/eval/runs/{run_id}` | Detail run + metrik + error |
| 10 | `GET` | `/health` | Status database + provider LLM |

```mermaid
flowchart LR
    CLIENT["Dashboard / curl"] --> API["FastAPI :8000"]
    API -->|POST /ingest| ING["ingest + persist_groups"]
    API -->|GET /groups| REPO["db.repo"]
    API -->|POST /groups/:id/triage| SVC["triage.service"]
    API -->|POST /triage/batch| SVC
    API -->|POST /feedback| REPO
    API -->|GET /stats, /eval/runs| REPO
    API -->|GET /health| HL["DB ping + create_client().check_health()"]
    SVC --> LLM["Provider LLM"]
    REPO --> DB[("SQLite")]

    classDef proc fill:#e8eef9,stroke:#5476a8,color:#172b4d
    classDef ai fill:#f1e8fa,stroke:#9364b5,color:#43265d
    classDef store fill:#e5f4e8,stroke:#559568,color:#173d25
    class API,ING,SVC,REPO,HL proc
    class LLM ai
    class DB store
```

---

## 2. `POST /ingest`

Membaca file EVE (array/objek/JSONL) dan menyimpannya. Path relatif dihitung
dari root repo.

**Request**

```json
{
  "path": "data/raw/eve_synthetic.json",
  "group": true
}
```

| Field | Tipe | Default | Catatan |
|---|---|---|---|
| `path` | string | wajib | Relatif root repo atau absolut |
| `group` | bool | `true` | Jalankan `persist_groups` setelah ingest |

**Response 200**

```json
{
  "ingested": {
    "ingested": 549,
    "duplicates": 0,
    "skipped": 0,
    "invalid": 0
  },
  "groups": 160
}
```

`groups` bernilai `null` bila `group=false`.

**Error**

| Kode | Kondisi |
|---|---|
| `404` | File tidak ditemukan |
| `400` | File tidak bisa diparse / error ingest |

```bash
curl -s -X POST http://127.0.0.1:8000/ingest \
  -H 'Content-Type: application/json' \
  -d '{"path":"data/samples/eve_sample.json","group":true}' | python3 -m json.tool
```

---

## 3. `GET /groups`

Daftar grup untuk antrean analis.

**Query**

| Parameter | Nilai | Default |
|---|---|---|
| `status` | `labeled` \| `unlabeled` \| `triaged` \| `untriaged` | semua |
| `severity` | `info` \| `low` \| `medium` \| `high` \| `critical` | semua |
| `since` | ISO timestamp | — |
| `until` | ISO timestamp | — |
| `limit` | 1–1000 | `200` |
| `offset` | ≥ 0 | `0` |

**Response 200**

```json
{
  "count": 2,
  "items": [
    {
      "id": 42,
      "group_key": "2024311|172.28.0.10|172.28.0.20",
      "signature_id": 2024311,
      "signature": "ET INFO Potential SQL Injection Attack size (UNION SELECT)",
      "category": "Web Application Attack",
      "source_severity": 1,
      "src_ip": "172.28.0.10",
      "dst_ip": "172.28.0.20",
      "dst_ports": "[80]",
      "first_ts": "2026-11-20T08:15:00.000Z",
      "last_ts": "2026-11-20T08:15:41.000Z",
      "alert_count": 12,
      "gt_severity": "high",
      "split": "test",
      "triage_severity": "high",
      "verdict": "true_positive"
    }
  ]
}
```

Field label/triase hanya ada bila grup sudah punya datanya.

```bash
curl -s 'http://127.0.0.1:8000/groups?status=untriaged&limit=5' | python3 -m json.tool
```

---

## 4. `GET /groups/{group_id}`

Detail satu grup untuk panel analis.

**Response 200**

```json
{
  "group": { "id": 42, "signature": "...", "...": "..." },
  "alerts": [
    { "id": 501, "ts": "2026-11-20T08:15:00.000Z", "http_url": "/vulnerabilities/sqli/", "...": "..." }
  ],
  "label": {
    "group_id": 42,
    "gt_is_attack": 1,
    "gt_attack_type": "web_sqli",
    "gt_severity": "high",
    "split": "test",
    "label_source": "auto"
  },
  "triage": {
    "id": 77,
    "verdict": "true_positive",
    "severity": "high",
    "attack_category": "web_sqli",
    "confidence": 0.86,
    "indicators": ["UNION SELECT", "HTTP 200"],
    "recommended_actions": ["Periksa log aplikasi", "Blokir IP sementara"],
    "valid_json": 1,
    "attempts": 1,
    "inconsistent": 0,
    "latency_ms": 12134
  },
  "feedback": []
}
```

`triage` berisi hasil **terbaru**; `feedback` kosong bila belum ada.
`indicators` dan `recommended_actions` sudah diparse otomatis dari JSON.

**Error:** `404` bila grup tidak ada.

---

## 5. `POST /groups/{group_id}/triage`

Menjalankan triase LLM untuk satu grup.

**Request**

```json
{
  "model": null,
  "prompt_version": null,
  "enrichment": "on",
  "force": false
}
```

| Field | Catatan |
|---|---|
| `model` | `null` = model default provider aktif |
| `prompt_version` | `null` = `PROMPT_VERSION` |
| `enrichment` | `on`/`off` (regex divalidasi) |
| `force` | `true` = abaikan cache live |

**Response 200**

```json
{
  "triage_result_id": 78,
  "group_id": 42,
  "verdict": "true_positive",
  "severity": "high",
  "attack_category": "web_sqli",
  "confidence": 0.86,
  "summary": "Upaya SQL injection terdeteksi pada DVWA.",
  "reasoning": "Payload UNION SELECT dan respons HTTP 200.",
  "indicators": ["UNION SELECT", "sqlmap", "HTTP 200"],
  "recommended_actions": ["Periksa log aplikasi", "Gunakan prepared statement"],
  "valid_json": 1,
  "attempts": 1,
  "inconsistent": 0,
  "latency_ms": 11890,
  "cached": false
}
```

`cached=true` bila hasil diambil dari cache.

**Error**

| Kode | Kondisi |
|---|---|
| `404` | Grup tidak ada (`ValueError` dari service) |
| `502` | Provider gagal total / error tak terduga |

```bash
curl -s -X POST http://127.0.0.1:8000/groups/42/triage \
  -H 'Content-Type: application/json' \
  -d '{"enrichment":"on","force":true}' | python3 -m json.tool
```

---

## 6. `POST /triage/batch`

Triase banyak grup sekaligus.

**Request**

```json
{
  "model": null,
  "prompt_version": null,
  "enrichment": "on",
  "force": false,
  "split": "test",
  "limit": 20
}
```

| Field | Catatan |
|---|---|
| `split` | `dev`, `test`, atau `null` (semua grup) |
| `limit` | `null` = semua; minimal 1 |

**Response 200**

```json
{
  "model": "deepseek-v4.1-flash",
  "prompt_version": "v1",
  "enrichment": "on",
  "split": "test",
  "processed": 20,
  "group_ids": [41, 42, 43],
  "errors": []
}
```

`processed` adalah jumlah grup yang benar-benar ditriase pada pemanggilan ini;
grup yang sudah punya hasil live untuk konfigurasi yang sama dilewati (tidak
dihitung). Error per grup dikumpulkan di `errors` dan tidak menggagalkan
seluruh batch.

```bash
curl -s -X POST http://127.0.0.1:8000/triage/batch \
  -H 'Content-Type: application/json' \
  -d '{"split":"dev","limit":5}' | python3 -m json.tool
```

---

## 7. `POST /feedback`

Menyimpan umpan balik analis terhadap satu `triage_result`.

**Request**

```json
{
  "triage_result_id": 78,
  "is_correct": false,
  "correct_severity": "medium",
  "comment": "Port scan internal, bukan eskalasi."
}
```

`correct_severity` hanya boleh salah satu enum severity; `comment` opsional.

**Response 200**

```json
{ "id": 5, "status": "saved" }
```

**Error:** `404` bila `triage_result_id` tidak ada.

---

## 8. `GET /stats`

Ringkasan hitungan untuk dashboard.

**Response 200** (bentuk mengikuti `repo.stats`)

```json
{
  "alerts": 549,
  "groups": 160,
  "labels": 160,
  "unlabeled_groups": 0,
  "triage_results": 124,
  "eval_runs": 6,
  "feedback": 3,
  "split_distribution": { "dev": 50, "test": 110 },
  "label_severity_distribution": {
    "info": 25, "low": 45, "medium": 50, "high": 30, "critical": 10
  },
  "triage_severity_distribution": {
    "info": 20, "low": 30, "medium": 48, "high": 25, "invalid": 1
  }
}
```

Kunci `triage_severity_distribution` memakai `"invalid"` untuk hasil yang
`severity`-nya `NULL` (JSON tidak valid).

---

## 9. `GET /eval/runs`

**Query:** `limit` (1–500, default 100).

**Response 200**

```json
{
  "count": 2,
  "items": [
    {
      "id": 6,
      "name": "full-test",
      "kind": "eval",
      "model": "deepseek-v4.1-flash",
      "prompt_version": "v1",
      "enrichment": 1,
      "split": "test",
      "started_at": "2026-11-20T00:20:00Z",
      "finished_at": "2026-11-20T00:44:00Z"
    }
  ]
}
```

---

## 10. `GET /eval/runs/{run_id}`

**Response 200**

```json
{
  "run": { "id": 6, "name": "full-test", "metrics": { "...": "..." } },
  "metrics": {
    "binary": { "precision": 0.8696, "recall": 0.7143, "f1": 0.7843 },
    "severity": { "macro_f1": 0.7083 },
    "verdict": { "f1": 0.9667 },
    "category": { "accuracy": 0.9636 },
    "operational": { "valid_json_rate": 0.9909 }
  },
  "errors": [
    {
      "group_id": 129,
      "signature": "ET MALWARE Possible C2 Beacon Observed",
      "gt_severity": "critical",
      "pred_severity": "medium",
      "error_type": "FN"
    }
  ]
}
```

**Error:** `404` bila run tidak ada.

---

## 11. `GET /health`

Cek kesehatan database dan provider LLM. Dipakai healthcheck Docker.

**Response 200**

```json
{
  "status": "ok",
  "database": { "ok": true },
  "provider": "Ollama lokal (qwen2.5:7b-instruct)",
  "llm": {
    "ok": true,
    "provider": "ollama",
    "model": "qwen2.5:7b-instruct",
    "base_url": "http://host.docker.internal:11434"
  },
  "ollama": { "...": "alias lama dari llm" },
  "enrichment": "on",
  "prompt_version": "v1"
}
```

`status` menjadi `degraded` bila database atau LLM tidak sehat. Kunci `ollama`
dipertahankan sebagai alias kompatibilitas.

```bash
curl -s http://127.0.0.1:8000/health | python3 -m json.tool
```

---

## 12. Kode Error dan Pola Umum

| Kode | Arti | Sumber |
|---|---|---|
| `200` | Sukses | — |
| `400` | Input tidak valid / file gagal diparse | `/ingest` |
| `404` | Grup, run, file, atau triage_result tidak ditemukan | Beberapa endpoint |
| `422` | Validasi Pydantic gagal (enum, regex, rentang) | Otomatis FastAPI |
| `502` | Triase gagal karena provider/error server | `/groups/{id}/triage` |

Bentuk error standar FastAPI:

```json
{ "detail": "Group tidak ditemukan" }
```

Untuk `422`, `detail` berupa daftar lokasi + pesan validasi.

---

## 13. Catatan Keamanan API

- Tidak ada autentikasi; API dirancang untuk **loopback lokal** dan demo.
- Bind hanya `127.0.0.1:8000` di `docker-compose.yml`; jangan ubah ke
  `0.0.0.0` tanpa menambah autentikasi.
- CORS hanya origin lokal.
- API tidak mengeksekusi aksi dari keluaran LLM.
- `LLM_API_KEY` tidak pernah muncul di respons, log, atau `config_json`.
- `POST /ingest` menerima path file; jangan buka API ke pengguna tak tepercaya
  karena path dapat menunjuk file di dalam container.

---

## Dokumen Terkait

- [06-MODUL-KODE](06-MODUL-KODE.md) — modul di balik endpoint.
- [08-DASHBOARD](08-DASHBOARD.md) — pemakai utama API/DB.
- [14-KEAMANAN](14-KEAMANAN.md) — model ancaman.
- [13-OPERASIONAL](13-OPERASIONAL.md) — cara menyalakan API.
