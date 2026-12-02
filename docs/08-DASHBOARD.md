# 08 — Dashboard Streamlit

Dashboard adalah antrean kerja analis: melihat ringkasan, memilih grup,
menjalankan triase, membaca hasil, memberi umpan balik, dan menelusuri hasil
evaluasi.

- **File:** `dashboard/app.py`
- **URL:** `http://127.0.0.1:8501`
- **Sumber data:** langsung ke SQLite (`db.repo`), bukan lewat API
- **Prinsip:** tidak ada metrik dummy; semua angka dari database

---

## 1. Layout

```mermaid
flowchart TD
    SIDEBAR["Sidebar<br/>pilih provider LLM"] --> MAIN["st.tabs (4 tab)"]
    MAIN --> T1["1. Ringkasan"]
    MAIN --> T2["2. Grup & Triase"]
    MAIN --> T3["3. Evaluasi"]
    MAIN --> T4["4. Replay / Ingest"]

    T1 --> T1A["5 metrik: alert, grup, berlabel,<br/>hasil triase, umpan balik"]
    T1 --> T1B["Distribusi severity GT vs hasil"]
    T1 --> T1C["Split + status provider"]

    T2 --> T2A["Filter status/severity"]
    T2 --> T2B["Tabel antrean"]
    T2 --> T2C["Detail grup + alert mentah"]
    T2 --> T2D["Tombol triase + form feedback"]

    T3 --> T3A["Pilih run"]
    T3 --> T3B["Metrik T1/T2 + CI"]
    T3 --> T3C["Confusion matrix + per kelas"]
    T3 --> T3D["Daftar FP/FN + artefak"]

    T4 --> T4A["Ingest file EVE"]
    T4 --> T4B["Grouping / triase langsung"]
    T4 --> T4C["Pipeline status + konfigurasi aktif"]

    classDef tab fill:#e8eef9,stroke:#5476a8,color:#172b4d
    classDef leaf fill:#e5f4e8,stroke:#559568,color:#173d25
    class T1,T2,T3,T4,MAIN tab
    class T1A,T1B,T1C,T2A,T2B,T2C,T2D,T3A,T3B,T3C,T3D,T4A,T4B,T4C leaf
```

---

## 2. Sidebar — Pemilihan Provider

Sidebar berisi radio button:

| Pilihan | Nilai internal |
|---|---|
| `Ollama lokal (<OLLAMA_MODEL>)` | `ollama` |
| `Cloud OpenAI-compatible (<LLM_MODEL>)` | `openai_compat` |

Perilaku:

- Default mengikuti `LLM_PROVIDER` di `.env`.
- Pilihan disimpan di `st.session_state["llm_provider"]`; semua aksi triase di
  sesi itu memakai provider tersebut tanpa mengubah `.env`.
- Bila `openai_compat` dipilih dan `LLM_API_KEY` kosong, muncul peringatan.
- Untuk menjadikan pilihan permanen, ubah `LLM_PROVIDER` di `.env`.

---

## 3. Tab 1 — Ringkasan

| Bagian | Isi |
|---|---|
| 5 metrik | `Alert`, `Grup`, `Berlabel`, `Hasil triase`, `Umpan balik` |
| Grafik kiri | Distribusi severity **ground truth** (bar, urut info→critical) |
| Grafik kanan | Distribusi severity **hasil triase**, termasuk bucket `invalid` |
| Split | Jumlah grup per `dev`/`test`; kosong bila belum dibekukan |
| Status layanan | `check_health()` provider aktif: ok / model tidak ada / tidak terjangkau |

Bila database kosong, muncul petunjuk untuk membuka tab **Replay / Ingest**
atau menjalankan CLI `pipeline`.

Grafik dibuat dengan Plotly (`px.bar`), tinggi tetap 320 px, legenda
disembunyikan agar ringkas.

---

## 4. Tab 2 — Grup & Triase

### 4.1 Filter

| Kontrol | Nilai |
|---|---|
| Status | `semua`, `labeled`, `unlabeled`, `triaged`, `untriaged` |
| Severity prediksi | `semua`, `info`, `low`, `medium`, `high`, `critical` |
| Maksimum baris | slider 10–500, default 100 |

Filter diteruskan ke `repo.list_groups(status=..., severity=...)`.

### 4.2 Tabel antrean

Kolom ringkas: ID, signature, sumber → tujuan, jumlah alert, severity GT,
severity prediksi, verdict, confidence, dan waktu. Tabel memakai
`st.dataframe(..., hide_index=True)`.

### 4.3 Detail grup

Setelah memilih `group_id`:

- Metadata grup: signature, kategori, `source_severity`, `dst_ports`, durasi.
- Label: `gt_attack_type`, `gt_severity`, split, sumber label.
- Alert mentah: expander berisi DataFrame seluruh alert grup (termasuk
  `http_url`, `http_status`, `user_agent`, payload).
- Panel triase.

### 4.4 Alur triase di dashboard

```mermaid
sequenceDiagram
    autonumber
    participant A as Analis
    participant D as Streamlit
    participant S as triage.service
    participant L as Provider LLM
    participant DB as SQLite

    A->>D: pilih grup + enrichment on/off
    A->>D: klik "Jalankan triase"
    D->>S: triage_group(conn, group_id, enrichment, force, provider)
    S->>DB: cek cache live (model, prompt, enrichment)
    alt cache ada dan force=false
        DB-->>S: hasil lama
        S-->>D: cached=True
    else cache tidak ada
        S->>L: prompt + konteks
        L-->>S: JSON
        S->>DB: simpan triage_results + raw_response
        S-->>D: hasil baru
    end
    D-->>A: verdict, severity, ringkasan,<br/>indikator, rekomendasi
```

Kontrol panel triase:

| Kontrol | Fungsi |
|---|---|
| Radio `enrichment` | `on`/`off` untuk percobaan cepat |
| Checkbox `Paksa ulang` | `force=True`, melewati cache |
| Tombol **Jalankan triase** | Memanggil `triage_group` |

Hasil yang ditampilkan:

- `verdict`, `severity`, `attack_category`, `confidence`
- `summary` dan `reasoning`
- `indicators` dan `recommended_actions` sebagai daftar
- Bila `valid_json=0`: peringatan + `raw_response` mentah
- Bila `inconsistent=1`: peringatan bahwa verdict dan severity/kategori tidak
  konsisten

Dashboard **tidak** mengeksekusi rekomendasi apa pun.

### 4.5 Umpan balik analis

Form di dalam expander:

| Field | Tipe |
|---|---|
| `is_correct` | radio benar/salah |
| `correct_severity` | selectbox severity (bila salah) |
| `comment` | text area |

Submit memanggil `repo.insert_feedback` dan menampilkan konfirmasi. Feedback
disimpan di tabel `analyst_feedback`, terkait ke `triage_result_id`.

---

## 5. Tab 3 — Evaluasi

| Bagian | Isi |
|---|---|
| Pemilih run | `#<id> · <nama>` dari `eval_runs` (maks 200) |
| Metrik utama | Precision, Recall, F1 (T1), jumlah grup |
| Metrik tambahan | Macro-F1 (T2), within-one, valid JSON, latensi median |
| CI | 95% bootstrap CI F1 + jumlah resample |
| Confusion matrix | Heatmap severity T2 (Plotly) |
| Per kelas | Tabel precision/recall/F1/support |
| FP/FN | Grafik batang + tabel kasus |
| Operasional | Expander berisi JSON metrik lengkap |
| Artefak | Nama file `reports/*<nama-run>*` yang tersedia |

Bila run belum punya `metrics_json`, muncul peringatan. Bila tidak ada FP/FN,
muncul pesan sukses.

---

## 6. Tab 4 — Replay / Ingest

Untuk demo tanpa lab.

| Kontrol | Default | Fungsi |
|---|---|---|
| Path file EVE | `data/samples/eve_sample.json` | File yang di-ingest |
| Hitung grup setelah ingest | aktif | `persist_groups` |
| Langsung triase setelah ingest | nonaktif | `triage_batch` |
| Batas grup saat triase | 0 (semua) | `limit` |

Alur tombol **Jalankan ingest**:

1. Resolve path (relatif root repo).
2. `ingest_file(target, auto_init=False)`.
3. Bila dicentang: `persist_groups(conn)`.
4. Bila dicentang: `triage_batch(conn, limit=..., provider=...)` dan tampilkan
   jumlah diproses + error.

Di bawahnya:

- **Pipeline status**: `repo.stats(conn)` sebagai JSON.
- **Konfigurasi aktif**: provider, URL/model Ollama, base URL/model cloud,
  status `LLM_API_KEY` (boolean, bukan nilainya), prompt version, enrichment,
  window, temperature, seed, path DB.

---

## 7. Menjalankan

Lewat Docker Compose (cara utama):

```bash
docker compose up -d --build
# dashboard: http://127.0.0.1:8501
```

Langsung di host (hanya bila dependensi tersedia):

```bash
streamlit run dashboard/app.py
```

Perubahan kode dashboard di host langsung terlihat setelah
`docker compose restart dashboard` karena direktori di-mount read-only.

---

## 8. Batasan

- Tidak ada autentikasi; dashboard untuk demo lokal.
- Satu pengguna; `session_state` hanya per sesi browser.
- Triase dijalankan sinkron; grup dengan model cloud lambat akan membuat UI
  menunggu (spinner).
- Dashboard membaca SQLite langsung; jangan menjalankan operasi tulis berat
  bersamaan dengan evaluasi batch.
- Feedback tidak mengubah label ground truth otomatis; ia tersimpan terpisah
  untuk audit.

---

## Dokumen Terkait

- [07-API](07-API.md) — alternatif antarmuka.
- [10-EVALUASI](10-EVALUASI.md) — arti metrik yang ditampilkan.
- [04-DATABASE](04-DATABASE.md) — tabel `analyst_feedback`.
- [13-OPERASIONAL](13-OPERASIONAL.md) — cara menyalakan stack.
