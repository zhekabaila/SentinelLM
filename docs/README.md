# Dokumentasi SOC Assistant

Dokumentasi teknis lengkap untuk **SOC Assistant — Triase Alert Suricata Berbasis LLM**.

Dokumen di folder ini adalah peta menyeluruh proyek: arsitektur, jaringan, alur data,
database, integrasi LLM, API, dashboard, lab serangan, evaluasi, pengujian,
konfigurasi, operasional, keamanan, dan artefak laporan.

> **Sumber kebenaran:** kode di `src/`, `dashboard/`, `lab/`, `docker-compose.yml`,
> `.env.example`, serta artefak di `reports/`. Bila dokumen dan kode berbeda,
> kode menang; perbarui dokumen.

---

## Peta Dokumen

| No | Dokumen | Isi | Baca saat |
|---|---|---|---|
| 01 | [ARSITEKTUR](01-ARSITEKTUR.md) | Gambaran sistem, komponen, alur end-to-end, prinsip desain, struktur folder | Pertama kali masuk proyek |
| 02 | [NETWORK](02-NETWORK.md) | Topologi Docker, subnet lab, port, isolasi, alur paket, Suricata | Menyentuh jaringan atau container |
| 03 | [ALUR-DATA](03-ALUR-DATA.md) | Pipeline ingest → normalize → group → enrich → label → split → triage → evaluasi | Menelusuri kenapa sebuah alert jadi label/hasil |
| 04 | [DATABASE](04-DATABASE.md) | ERD, DDL, enum, indeks, aturan data, migrasi, query berguna | Menyentuh penyimpanan atau SQL |
| 05 | [LLM](05-LLM.md) | Provider, prompt v1, skema keluaran, retry, guardrail injection, determinisme | Mengerjakan triase atau prompt |
| 06 | [MODUL-KODE](06-MODUL-KODE.md) | Peta modul, fungsi/kelas publik, arah dependensi, cara menambah fitur | Membaca/mengubah kode |
| 07 | [API](07-API.md) | Seluruh endpoint FastAPI, contoh request/response, error | Integrasi atau demo backend |
| 08 | [DASHBOARD](08-DASHBOARD.md) | Empat tab Streamlit, alur triase, feedback analis | Demo aplikasi |
| 09 | [LAB](09-LAB.md) | Container lab, skenario S1–S8, rule Suricata, pengaman, dataset sintetis | Menjalankan atau mengubah lab |
| 10 | [EVALUASI](10-EVALUASI.md) | T1–T4, baseline, desain eksperimen, hasil nyata, analisis FP/FN | Menyusun Bab III/IV laporan |
| 11 | [TESTING](11-TESTING.md) | Peta 125 test, pola fake client, cara menjalankan | Menambah test atau debug regresi |
| 12 | [KONFIGURASI](12-KONFIGURASI.md) | Semua variabel `.env`, `assets.yaml`, prioritas konfigurasi | Mengubah perilaku sistem |
| 13 | [OPERASIONAL](13-OPERASIONAL.md) | Setup, `execute.sh`, perintah harian, troubleshooting, reset | Menjalankan sistem |
| 14 | [KEAMANAN](14-KEAMANAN.md) | Batas kepercayaan, prompt injection, rahasia, etika lab | Review keamanan atau etika |
| 15 | [LAPORAN-ARTEFAK](15-LAPORAN-ARTEFAK.md) | Isi `reports/`, pemetaan ke bab laporan, reproduksi | Menyusun laporan/video |
| 16 | [STATUS-ROADMAP](16-STATUS-ROADMAP.md) | Status fitur, keputusan desain, keterbatasan, langkah berikutnya | Menilai kesiapan proyek |
| 17 | [GLOSARIUM](17-GLOSARIUM.md) | Istilah alert, group, verdict, severity, split, dan metrik | Istilah terasa asing |

Dokumen sumber di root repo (`AGENTS.md`, `ARCHITECTURE.md`, `DATABASE.md`,
`LLM_SPEC.md`, `LAB_SETUP.md`, `EVALUATION.md`, `PLAN.md`, `README.md`) tetap
berlaku. Folder `docs/` menyatukan dan memperluasnya untuk pembaca baru.

---

## Arsitektur dalam Satu Diagram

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
    classDef lab fill:#fff4e5,stroke:#b07a3b,color:#4a2c0a
    class A,B,E,G,M,N,O process
    class C,D,F,P storage
    class H,J,K,I,L ai
```

Penjelasan tiap komponen ada di [01-ARSITEKTUR](01-ARSITEKTUR.md); detail
jaringan dan isolasi ada di [02-NETWORK](02-NETWORK.md).

---

## Alur Singkat (30 Detik)

1. **Lab** menjalankan serangan terkontrol ke DVWA; Suricata menulis `eve.json`,
   skrip menulis `attack_log.jsonl`.
2. **Pipeline CLI** membaca EVE, menormalkan alert, mengelompokkannya menjadi
   `alert_group`, memberi label dari `attack_log`, dan membagi `dev`/`test`.
3. **Enrichment** menambahkan peran aset, kritikalitas, layanan, dan alert
   terkait dari 10 menit sebelumnya.
4. **Triage Engine** merender prompt, memanggil provider LLM
   (`ollama` atau `openai_compat`), memvalidasi JSON dengan Pydantic, dan
   menyimpan hasil beserta respons mentah.
5. **Evaluasi** membandingkan hasil dengan ground truth memakai precision,
   recall, F1, macro-F1, confusion matrix, CI bootstrap, baseline, dan uji
   prompt injection.
6. **Dashboard/API** menampilkan antrean, hasil, dan menerima feedback analis.
   Tidak ada aksi otomatis dari keluaran LLM.

---

## Konvensi Penulisan

- Bahasa: Indonesia; istilah teknis (verdict, severity, split, group) tetap
  bahasa Inggris seperti di kode.
- Path ditulis relatif terhadap root repo, mis. `src/soc_assistant/triage/`.
- Perintah dijalankan dari root repo dan memakai Docker Compose.
- Diagram memakai **Mermaid** agar ter-render di GitHub. Bila diagram tidak
  tampil, pastikan file berekstensi `.md` dan blok berpagar `mermaid`.
- Angka evaluasi **wajib** disertai sumber file di `reports/` dan `n`. Angka
  dapat berubah antar-run karena provider cloud tidak mendukung `seed`.

---

## Mulai dari Mana?

| Kebutuhan | Mulai dari |
|---|---|
| Memahami sistem secara utuh | [01-ARSITEKTUR](01-ARSITEKTUR.md) → [03-ALUR-DATA](03-ALUR-DATA.md) |
| Menjalankan aplikasi | [13-OPERASIONAL](13-OPERASIONAL.md) |
| Demo dashboard | [08-DASHBOARD](08-DASHBOARD.md) |
| Menyusun laporan | [10-EVALUASI](10-EVALUASI.md) → [15-LAPORAN-ARTEFAK](15-LAPORAN-ARTEFAK.md) |
| Mengerjakan prompt/LLM | [05-LLM](05-LLM.md) |
| Debug data/label | [03-ALUR-DATA](03-ALUR-DATA.md) → [04-DATABASE](04-DATABASE.md) |
| Menambah test | [11-TESTING](11-TESTING.md) |
| Review keamanan/etika | [14-KEAMANAN](14-KEAMANAN.md) |
