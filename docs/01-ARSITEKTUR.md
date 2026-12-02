# 01 — Arsitektur Sistem

Dokumen ini menjelaskan bentuk sistem secara menyeluruh: apa yang masuk, apa yang
keluar, komponen apa saja yang terlibat, dan mengapa batas-batasnya dibuat
demikian.

---

## 1. Ringkasan

**SOC Assistant** adalah sistem triase alert IDS berbasis LLM untuk lingkungan
SOC tingkat 1. Sistem menerima alert Suricata (EVE JSON), mengubahnya menjadi
unit triase yang bermakna (`alert_group`), memperkaya konteksnya, lalu meminta
LLM menilai apakah alert merupakan serangan nyata (`verdict`), seberapa parah
(`severity`), termasuk kategori apa (`attack_category`), disertai ringkasan dan
saran tindakan.

Keluaran sistem:

| Keluaran | Wujud |
|---|---|
| Keputusan triase | Baris `triage_results` di SQLite + JSON API |
| Antrean analis | Dashboard Streamlit 4 tab |
| Evaluasi model | `reports/report_*.md`, CSV, PNG, JSON |
| Audit | `raw_response`, `latency_ms`, `attempts`, `eval_runs.config_json` |
| Demo | API `:8000`, dashboard `:8501`, dataset replay |

Sistem **tidak** melakukan blokir, isolasi host, atau eksekusi perintah. Semua
rekomendasi LLM adalah teks saran untuk analis manusia.

---

## 2. Diagram Arsitektur

```mermaid
flowchart LR
    A["Aktivitas Jaringan Lab<br/>attacker 172.28.0.10<br/>benign 172.28.0.11"] --> B["Suricata IDS<br/>network_mode: service:dvwa"]
    B --> C[("EVE JSON<br/>data/raw/eve.json")]
    A -.->|"run_id + rentang waktu"| D[("Attack Log<br/>data/raw/attack_log.jsonl")]

    C --> E["Pipeline CLI<br/>ingest → normalize → group<br/>→ label → split"]
    D --> E

    E --> F[("SQLite<br/>data/soc.db")]
    F --> G["Context Enrichment<br/>assets.yaml + korelasi 10 menit"]
    G --> H["Triage Engine<br/>prompt v1 + skema Pydantic"]
    H --> I{"LLM_PROVIDER"}

    I -->|ollama| J["Ollama lokal<br/>POST /api/chat"]
    I -->|openai_compat| K["Cloud OpenAI-compatible<br/>POST /chat/completions"]

    J --> L["Hasil Triase<br/>verdict · severity · kategori<br/>ringkasan · rekomendasi"]
    K --> L
    L --> F

    F --> M["Dashboard Streamlit<br/>:8501"]
    F --> N["FastAPI<br/>:8000"]
    F --> O["Evaluation Harness<br/>T1–T4 · baseline · injeksi"]
    O --> P[("reports/<br/>MD · CSV · PNG · JSON")]
    M -.->|"feedback analis"| F

    classDef process fill:#e8eef9,stroke:#5476a8,color:#172b4d
    classDef storage fill:#e5f4e8,stroke:#559568,color:#173d25
    classDef ai fill:#f1e8fa,stroke:#9364b5,color:#43265d
    class A,B,E,G,M,N,O process
    class C,D,F,P storage
    class H,J,K,I,L ai
```

### Cara membaca diagram

- **Garis penuh** = aliran data utama.
- **Garis putus-putus** = metadata/pelengkap (attack log, feedback).
- Kotak **storage** menyimpan data; kotak **process** mengolah; kotak **ai**
  adalah bagian berciri LLM (termasuk pemilihan provider).
- Ada dua jalur penulisan ke SQLite: pipeline (data + label) dan triase
  (hasil). Keduanya memakai `db.repo` yang sama.

---

## 3. Aktor dan Batas Sistem

```mermaid
flowchart LR
    subgraph HUMAN["Manusia"]
        ANALYST["Analis SOC<br/>dashboard/API"]
        OPERATOR["Operator lab<br/>skrip serangan"]
        RESEARCHER["Peneliti<br/>evaluasi & laporan"]
    end

    subgraph SYS["SOC Assistant"]
        PIPE["Pipeline & database"]
        TRIAGE["Triage LLM"]
        UI["API + dashboard"]
        EVAL["Evaluasi"]
    end

    subgraph EXT["Eksternal"]
        DVWA["DVWA (target lab)"]
        PROVIDER["Provider LLM"]
    end

    OPERATOR -->|"serangan terkontrol"| DVWA
    DVWA -->|"alert"| PIPE
    PIPE --> TRIAGE
    TRIAGE -->|"prompt + konteks"| PROVIDER
    PROVIDER -->|"JSON"| TRIAGE
    ANALYST -->|"lihat, triase, feedback"| UI
    UI --> PIPE
    RESEARCHER --> EVAL
    PIPE --> EVAL
    EVAL -->|"laporan"| RESEARCHER

    classDef outside fill:#f5f5f5,stroke:#999,color:#333
    class DVWA,PROVIDER outside
```

Batas kepercayaan yang penting:

1. **Payload HTTP dan EVE JSON tidak tepercaya.** Payload dapat berisi prompt
   injection. Perlakukan sebagai data, bukan instruksi.
2. **Keluaran LLM tidak tepercaya untuk aksi.** Hanya disimpan dan ditampilkan.
3. **Provider cloud menerima data lab sintetis**, bukan data produksi. API key
   hanya ada di `.env`.

---

## 4. Komponen Inti

| Komponen | Lokasi | Tanggung jawab |
|---|---|---|
| Suricata | `lab/` (container) | Menghasilkan alert EVE JSON dari trafik lab |
| Ingest | `src/soc_assistant/ingest/` | Membaca EVE, normalisasi, simpan idempoten |
| Normalize | `src/soc_assistant/normalize/` | Satu-satunya pemetaan EVE → skema `alerts` |
| Grouping | `src/soc_assistant/grouping/` | Mengubah alert menjadi `alert_group` per jendela waktu |
| Enrichment | `src/soc_assistant/enrich/` | Menambah peran aset, layanan, korelasi |
| Labeling | `src/soc_assistant/labeling.py` | Ground truth dari `attack_log.jsonl`, split dev/test |
| LLM clients | `src/soc_assistant/llm/` | Kontrak `LLMClient`, implementasi Ollama & cloud |
| Triage | `src/soc_assistant/triage/` | Prompt, skema Pydantic, engine, service + cache |
| Database | `src/soc_assistant/db/` | DDL, migrasi, koneksi, repository |
| API | `src/soc_assistant/api/` | REST FastAPI di root path |
| Dashboard | `dashboard/app.py` | Streamlit 4 tab, baca SQLite langsung |
| Evaluasi | `src/soc_assistant/eval/` | Metrik, baseline, laporan, uji injeksi |
| Orkestrasi | `execute.sh`, `docker-compose.yml` | Satu perintah untuk seluruh pipeline |
| Dataset | `scripts/generate_synthetic_data.py` | Fallback dataset sintetis 549 alert / 160 grup |

---

## 5. Alur End-to-End

```mermaid
flowchart TD
    S1["1. Rekam trafik lab<br/>Suricata → eve.json"] --> S2["2. Catat run serangan<br/>attack_log.jsonl"]
    S2 --> S3["3. Ingest<br/>event_type=alert, INSERT OR IGNORE"]
    S3 --> S4["4. Grouping<br/>signature_id + src + dst, window 60 s"]
    S4 --> S5["5. Label otomatis<br/>run terdekat → gt_attack_type + gt_severity"]
    S5 --> S6["6. Split stratified<br/>30% dev / 70% test, dibekukan"]
    S6 --> S7["7. Enrichment + triase LLM<br/>per grup, hasil + raw_response"]
    S7 --> S8["8. Evaluasi<br/>T1–T4, baseline, CI, FP/FN"]
    S8 --> S9["9. Dashboard / laporan<br/>antrean, feedback, artefak"]

    classDef step fill:#e8eef9,stroke:#5476a8,color:#172b4d
    classDef final fill:#e5f4e8,stroke:#559568,color:#173d25
    class S1,S2,S3,S4,S5,S6,S7,S8 step
    class S9 final
```

Detail tiap tahap, termasuk rumus dan aturan tepi, ada di
[03-ALUR-DATA](03-ALUR-DATA.md).

---

## 6. Dependensi Modul

```mermaid
flowchart TB
    CONFIG["config.py<br/>settings"] --> INGEST
    CONFIG --> NORMALIZE
    CONFIG --> GROUP
    CONFIG --> ENRICH
    CONFIG --> TRIAGE
    CONFIG --> EVAL
    CONFIG --> API
    CONFIG --> DASH["dashboard/app.py"]

    NORMALIZE["normalize"] --> INGEST["ingest"]
    INGEST --> GROUP["grouping"]
    GROUP --> DB["db (schema + repo)"]
    INGEST --> DB
    ENRICH["enrich"] --> DB
    DB --> TRIAGE["triage<br/>prompt + schema + engine + service"]
    TRIAGE --> LLM["llm<br/>base + ollama + openai_compat + factory"]
    LLM --> TRIAGE
    TRIAGE --> API["api"]
    DB --> API
    DB --> DASH
    DB --> EVAL["eval<br/>metrics + baselines + report + injection"]
    TRIAGE --> EVAL
    LABEL["labeling"] --> DB
    GROUP --> LABEL

    classDef core fill:#e8eef9,stroke:#5476a8,color:#172b4d
    classDef store fill:#e5f4e8,stroke:#559568,color:#173d25
    classDef ai fill:#f1e8fa,stroke:#9364b5,color:#43265d
    class CONFIG,INGEST,NORMALIZE,GROUP,ENRICH,LABEL,API,DASH,EVAL core
    class DB store
    class TRIAGE,LLM ai
```

Aturan dependensi:

- `config.py` tidak mengimpor modul domain lain (tidak ada siklus).
- `normalize` adalah satu-satunya normalizer; `ingest` mengimpornya.
- `llm` hanya bergantung pada `triage.schema` dan `config`.
- `triage.service` boleh memanggil `db.repo` dan `enrich`; `engine` tidak
  menyentuh database.
- `api` dan `dashboard` adalah adapter; logika bisnis tetap di service/repo.

---

## 7. Prinsip Desain

1. **Unit triase = grup, bukan alert tunggal.**
   Satu nmap scan dapat menghasilkan ratusan alert. Mengirim semuanya ke LLM
   boros dan tidak realistis. Grouping menekan biaya tanpa menghilangkan bukti
   (jumlah alert, port, durasi tetap disimpan).
2. **Provider terkonfigurasi, bukan ter-hardcode.**
   `LLM_PROVIDER` memilih `ollama` atau `openai_compat`. Kode triase hanya tahu
   kontrak `LLMClient`, sehingga penambahan provider tidak menduplikasi logika.
3. **Auditable.**
   Respons mentah, model, prompt version, enrichment, jumlah percobaan, dan
   latensi selalu tersimpan. API key tidak pernah ikut tersimpan.
4. **Human-in-the-loop.**
   LLM memberi saran teks. Tidak ada eksekusi otomatis (blokir IP, restart
   service, dsb.). Feedback analis disimpan terpisah.
5. **Reproducible sejauh mungkin.**
   `temperature=0`, `seed=42` untuk Ollama, split dibekukan dengan seed tetap,
   versi prompt tidak ditimpa. Untuk cloud tanpa `seed`, variabilitas dilaporkan
   sebagai rentang.
6. **Modular terhadap sumber alert.**
   Modul triase tidak bergantung pada Suricata. Sumber lain cukup menambah
   parser di `ingest/` + pemetaan di `normalize/`.
7. **Satu kontrak untuk dua hal kritis.**
   `normalize.normalize_alert` untuk normalisasi dan `llm.base.LLMClient` untuk
   provider, agar implementasi tidak menyimpang.

---

## 8. Struktur Folder

```text
.
├── AGENTS.md  PLAN.md  ARCHITECTURE.md  DATABASE.md
├── LLM_SPEC.md  LAB_SETUP.md  EVALUATION.md  REPORT_AND_DEMO.md
├── README.md                 # panduan langkah 0–10
├── docs/                     # dokumentasi ini
├── docker-compose.yml        # seluruh stack: lab + api + dashboard + cli
├── execute.sh                # orkestrasi penuh + paket data laporan
├── docker/soc.Dockerfile     # image aplikasi (FastAPI, Streamlit, CLI)
├── config/assets.yaml        # inventaris aset + peta port → layanan
├── prompts/                  # triage_v1.system.txt, triage_v1.user.jinja
├── lab/
│   ├── docker-compose.yml    # DVWA, suricata, attacker, benign, dvwa-entry
│   ├── suricata/             # suricata.yaml + local.rules
│   ├── scripts/              # skenario serangan + pengaman
│   └── wordlists/
├── data/
│   ├── raw/                  # eve.json, attack_log.jsonl, dataset sintetis
│   ├── samples/              # sample demo + kasus prompt injection
│   └── soc.db                # SQLite (gitignored)
├── scripts/                  # generate dataset, build report, smoke test
├── src/soc_assistant/
│   ├── config.py  cli.py  labeling.py
│   ├── ingest/ normalize/ grouping/ enrich/
│   ├── llm/                  # base, ollama_client, openai_compat_client, factory
│   ├── triage/               # schema, prompt, engine, service
│   ├── db/                   # schema.sql, schema.py, repo.py
│   ├── api/                  # main.py, routes.py
│   └── eval/                 # metrics, baselines, report, run, injection
├── dashboard/app.py
├── reports/                  # artefak evaluasi
└── tests/                    # 125 test
```

---

## 9. Profil Deployment

Sistem punya dua mode operasi yang berbagi kode yang sama:

| Mode | Cara | LLM | Dataset |
|---|---|---|---|
| **Lab penuh** | `docker compose up -d --build`, jalankan skrip serangan | Ollama host atau cloud | Hasil serangan nyata di lab |
| **Sintetis/replay** | `execute.sh` atau dashboard tab Replay | Cloud atau Ollama | `data/raw/eve_synthetic.json` |

Keduanya memakai pipeline, database, API, dan dashboard yang identik. Yang
berbeda hanya sumber EVE dan `attack_log`. Ini memungkinkan demo dan evaluasi
tetap berjalan saat Docker lab tidak tersedia, dengan catatan kejujuran bahwa
data sintetis bukan serangan nyata.

---

## 10. Non-Goals

Agar ruang lingkup jelas, hal berikut **bukan** bagian sistem:

- IPS aktif atau pemblokiran otomatis.
- SOAR/playbook execution.
- Multi-tenant atau autentikasi pengguna produksi.
- Skala trafik produksi (sistem dirancang untuk lab dan evaluasi).
- Fine-tuning model.
- Deteksi malware berbasis file/sandbox.
- Menyimpan atau memproses data pribadi nyata.

---

## Dokumen Terkait

- [02-NETWORK](02-NETWORK.md) — topologi dan isolasi container.
- [03-ALUR-DATA](03-ALUR-DATA.md) — detail transformasi data.
- [06-MODUL-KODE](06-MODUL-KODE.md) — peta fungsi dan kelas.
- [14-KEAMANAN](14-KEAMANAN.md) — batas kepercayaan dan guardrail.
