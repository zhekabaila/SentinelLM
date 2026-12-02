# 03 — Alur Data End-to-End

Dokumen ini menelusuri satu alert dari file EVE sampai menjadi baris evaluasi.
Setiap tahap menyebutkan fungsi yang dieksekusi, aturan tepi, dan wujud datanya.

---

## 1. Gambaran Pipeline

```mermaid
flowchart LR
    E["eve.json<br/>(array / objek / JSONL)"] --> I["1. ingest<br/>read_eve_events + ingest_events"]
    I --> N["2. normalize<br/>normalize_alert"]
    N --> DB1[("alerts")]
    DB1 --> G["3. grouping<br/>group_alerts + persist_groups"]
    G --> DB2[("alert_groups")]
    A["attack_log.jsonl"] --> L["4. labeling<br/>label_groups"]
    DB2 --> L
    L --> DB3[("labels")]
    DB3 --> S["5. split<br/>assign_splits<br/>(stratified + dibekukan)"]
    S --> DB3
    DB2 --> EN["6. enrichment<br/>build_context_from_group"]
    EN --> TR["7. triage<br/>TriageEngine + LLM"]
    TR --> DB4[("triage_results<br/>+ raw_response")]
    DB3 --> EV["8. evaluasi<br/>evaluate_run"]
    DB4 --> EV
    EV --> R[("reports/*")]

    classDef proc fill:#e8eef9,stroke:#5476a8,color:#172b4d
    classDef store fill:#e5f4e8,stroke:#559568,color:#173d25
    classDef ai fill:#f1e8fa,stroke:#9364b5,color:#43265d
    class I,N,G,L,S,EN,EV proc
    class E,A,DB1,DB2,DB3,DB4,R store
    class TR ai
```

| Tahap | Fungsi utama | Masukan | Keluaran |
|---|---|---|---|
| Ingest | `ingest_file`, `read_eve_events`, `ingest_events` | File EVE | Baris `alerts` |
| Normalize | `normalize_alert`, `sha1_deterministik` | Satu event EVE | Dict ternormalisasi |
| Grouping | `group_alerts`, `persist_groups` | Semua alert | Baris `alert_groups` |
| Labeling | `label_groups`, `_match_runs` | Grup + attack log | Baris `labels` |
| Split | `assign_splits` | Label | `labels.split` + `app_meta` |
| Enrichment | `build_context_from_group` | Grup + alert + aset | `TriageContext` |
| Triage | `TriageEngine.execute`, `triage_group` | Context | Baris `triage_results` |
| Evaluasi | `evaluate_run`, `compute_eval_metrics` | Triage + label | `metrics_json` + artefak |

---

## 2. Tahap 1 — Ingest

**Kode:** `src/soc_assistant/ingest/__init__.py`

### Format yang diterima

`read_eve_events` menerima tiga bentuk:

1. JSON array: `[{...}, {...}]`
2. Satu objek JSON: `{...}`
3. JSONL: satu objek per baris

Jika `json.loads` gagal pada seluruh teks, file diperlakukan sebagai JSONL dan
setiap baris di-parse. Baris rusak menghasilkan `ValueError` dengan nomor baris.

### Aturan

- Hanya `event_type == "alert"` yang diproses. Event `flow`, `http`, `dns`,
  `stats` dihitung sebagai `skipped`.
- Event tanpa `ts`, `src_ip`, atau `dst_ip` dihitung `invalid`.
- `INSERT OR IGNORE` ke `alerts`; `event_id` unik membuat ingest idempoten.
- Statistik yang dikembalikan:

```json
{"ingested": 549, "duplicates": 0, "skipped": 0, "invalid": 0}
```

Menjalankan ingest dua kali pada file yang sama menghasilkan
`ingested=0, duplicates=549`.

### Idempotensi

```python
event_id = sha1(f"{timestamp}{flow_id}{signature_id}{src}{dst}")
```

Bila `flow_id` tidak ada, dipakai `src:port->dst:port`. Karena seluruh komponen
deterministik, event yang sama selalu menghasilkan hash yang sama.

---

## 3. Tahap 2 — Normalize

**Kode:** `src/soc_assistant/normalize/__init__.py`

`normalize_alert(event)` adalah **satu-satunya** pemetaan EVE ke skema internal.
`ingest` mengimpornya; tidak ada normalizer duplikat.

### Pemetaan field

| EVE | Kolom `alerts` | Catatan |
|---|---|---|
| `timestamp` | `ts` | UTC ISO 8601 dengan milidetik + `Z` |
| `src_ip` / `srcip` | `src_ip` | Fallback kompatibilitas |
| `src_port` | `src_port` | Integer atau `NULL` |
| `dest_ip` / `dst_ip` / `destip` | `dst_ip` | Fallback kompatibilitas |
| `dest_port` / `dst_port` | `dst_port` | Integer atau `NULL` |
| `proto` | `proto` | Teks |
| `alert.signature_id` | `signature_id` | Fallback ke top-level |
| `alert.signature` | `signature` | Fallback ke top-level |
| `alert.category` | `category` | Nama kategori Suricata |
| `alert.severity` | `source_severity` | Integer 1/2/3 (1 = paling parah) |
| `http.http_method` / `http.method` | `http_method` | |
| `http.url` / `http.uri` | `http_url` | |
| `http.status` | `http_status` | Integer |
| `http.http_user_agent` / `http.user_agent` | `user_agent` | |
| `payload_printable` | `payload_excerpt` | Dipotong `PAYLOAD_MAX_CHARS` (default 500) |
| seluruh event | `raw_json` | Disimpan utuh untuk audit |

### Contoh

Masukan EVE:

```json
{
  "timestamp": "2026-11-20T08:15:30.123456+0000",
  "flow_id": 123456789,
  "event_type": "alert",
  "src_ip": "172.28.0.10",
  "src_port": 44123,
  "dest_ip": "172.28.0.20",
  "dest_port": 80,
  "proto": "TCP",
  "alert": {
    "signature_id": 2024311,
    "signature": "ET INFO Potential SQL Injection Attack size (UNION SELECT)",
    "category": "Web Application Attack",
    "severity": 1
  },
  "http": {
    "http_method": "GET",
    "url": "/vulnerabilities/sqli/?id=1%27%20UNION%20SELECT",
    "status": 200,
    "http_user_agent": "sqlmap/1.8.2"
  },
  "payload_printable": "GET /vulnerabilities/sqli/?id=1' UNION SELECT ..."
}
```

Keluaran internal (ringkas):

```json
{
  "event_id": "3f2c...",
  "source": "suricata",
  "ts": "2026-11-20T08:15:30.123Z",
  "src_ip": "172.28.0.10",
  "src_port": 44123,
  "dst_ip": "172.28.0.20",
  "dst_port": 80,
  "proto": "TCP",
  "signature_id": 2024311,
  "signature": "ET INFO Potential SQL Injection Attack size (UNION SELECT)",
  "category": "Web Application Attack",
  "source_severity": 1,
  "http_method": "GET",
  "http_url": "/vulnerabilities/sqli/?id=1%27%20UNION%20SELECT",
  "http_status": 200,
  "user_agent": "sqlmap/1.8.2",
  "payload_excerpt": "GET /vulnerabilities/sqli/?id=1' UNION SELECT ...",
  "raw_json": "{...}"
}
```

> Jika timestamp tidak dapat diparse, dipakai waktu sekarang (UTC). Ini menjaga
> ingest tetap berjalan, tetapi event seperti itu layak dicurigai saat audit.

---

## 4. Tahap 3 — Grouping

**Kode:** `src/soc_assistant/grouping/__init__.py`

### Mengapa grouping?

Satu scan nmap dapat menghasilkan ratusan alert dengan signature, sumber, dan
tujuan yang sama. Triase per alert akan:

- memanggil LLM ratusan kali untuk kejadian yang sama,
- kehilangan gambaran "ini satu kampanye",
- membuat metrik didominasi alert berulang.

Karena itu unit triase adalah `alert_group`.

### Kunci dan jendela

```text
group_key = "{signature_id}|{src_ip}|{dst_ip}"
```

- Alert diurutkan berdasarkan `(ts, event_id)`.
- Alert dengan kunci sama dan **gap ke alert terakhir di grup ≤
  `GROUP_WINDOW_SECONDS`** (default 60 detik) masuk grup yang sama.
- Gap lebih besar memulai grup baru.
- Identitas instance grup = `(group_key, first_ts)`, dijaga unique index
  `idx_groups_window`.

```mermaid
flowchart LR
    A1["alert t=0"] --> A2["alert t=20"] --> A3["alert t=55"] --> A4["alert t=120"]
    A1 --> G1["Grup A<br/>gap 20 s dan 35 s<br/>(≤ 60 s)"]
    A2 --> G1
    A3 --> G1
    A4 --> G2["Grup B<br/>gap 65 s dari t=55<br/>(> 60 s)"]

    classDef ok fill:#e5f4e8,stroke:#559568,color:#173d25
    class G1,G2 ok
```

> Aturannya memakai gap **antar alert berurutan**. Bila `t=120` dan alert
> terakhir grup `t=55`, gap 65 s > 60 s, sehingga `t=120` memulai grup baru.
> Sebaliknya, alert pada `t=70` masih masuk Grup A karena gap 15 s ≤ 60 s.

### Data yang disimpan per grup

| Field | Isi |
|---|---|
| `group_key` | `signature_id|src_ip|dst_ip` |
| `signature_id`, `signature`, `category`, `source_severity` | Dari alert perwakilan |
| `src_ip`, `dst_ip` | Kunci |
| `dst_ports` | JSON array port unik, terurut |
| `first_ts`, `last_ts` | Batas waktu grup |
| `alert_count` | Jumlah alert |
| `representative_alert_id` | Event pertama di grup |

### Recompute dan idempotensi

`persist_groups(conn)`:

1. Membaca **seluruh** alert dari tabel `alerts` (atau daftar yang diberikan).
2. Menghitung ulang grup.
3. `UPDATE alerts SET group_id = NULL`.
4. Upsert grup dengan `ON CONFLICT(group_key, first_ts) DO UPDATE`.
5. Assign ulang `alerts.group_id`.
6. Hapus grup yatim yang tidak punya alert, label, atau hasil triase.

Panggil hanya dengan set alert penuh. Memanggil dengan subset akan menghapus
assignment alert di luar subset.

---

## 5. Tahap 4 — Enrichment

**Kode:** `src/soc_assistant/enrich/__init__.py`

`build_triage_context(alerts, ...)` membangun `TriageContext` dari satu grup.
`build_context_from_group(conn, group_id, enrichment)` menambahkan korelasi dari
database.

### Field konteks

| Field | Sumber | Mode `off` |
|---|---|---|
| `signature`, `signature_id`, `category`, `source_severity` | Alert | Tetap |
| `alert_count`, `duration_seconds`, `dst_ports` | Grup | Tetap |
| `src_ip`, `dst_ip` | Grup | Tetap |
| `http_method`, `http_url`, `http_status`, `user_agent` | Field `http` EVE | Tetap |
| `payload_excerpt` | Payload (tidak tepercaya) | Tetap |
| `src_role`, `dst_role` | `config/assets.yaml` | **Dihilangkan** |
| `dst_criticality` | `config/assets.yaml` | **Dihilangkan** |
| `dst_service` | Peta port → layanan | **Dihilangkan** |
| `related_signatures` | Signature lain dari `src_ip` sama dalam 10 menit sebelum grup | **Dihilangkan** |

Mode `off` benar-benar menghapus field, bukan mengosongkan nilai. Ini membuat
ablasi E2 bersih: prompt `off` tidak memuat peran, kritikalitas, layanan, atau
korelasi.

### Korelasi 10 menit

Untuk grup dengan `first_ts = T`, query mengambil signature unik dari
`src_ip` yang sama pada `[T − 600 s, T)`, mengecualikan signature grup itu
sendiri. Hasilnya diurutkan dan dimasukkan ke `related_signatures`.

Contoh hasil konteks:

```json
{
  "signature": "ET INFO Potential SQL Injection Attack size (UNION SELECT)",
  "signature_id": 2024311,
  "category": "Web Application Attack",
  "source_severity": 1,
  "alert_count": 12,
  "duration_seconds": 41,
  "src_ip": "172.28.0.10",
  "dst_ip": "172.28.0.20",
  "dst_ports": [80],
  "http_method": "GET",
  "http_url": "/vulnerabilities/sqli/?id=1",
  "http_status": 200,
  "user_agent": "sqlmap/1.8.2",
  "payload_excerpt": "id=1' UNION SELECT NULL--",
  "enrichment": "on",
  "src_role": "host eksternal tidak dikenal",
  "dst_role": "web server internal",
  "dst_criticality": "high",
  "dst_service": "http",
  "related_signatures": ["ET SCAN Potential TCP Port Scan"]
}
```

---

## 6. Tahap 5 — Labeling Otomatis

**Kode:** `src/soc_assistant/labeling.py`

Ground truth berasal dari `data/raw/attack_log.jsonl`, satu JSON per baris:

```json
{"run_id":"sqli-007","attack_type":"web_sqli","expected_severity":"high",
 "src_ip":"172.28.0.10","dst_ip":"172.28.0.20",
 "start_ts":"2026-11-20T08:15:00Z","end_ts":"2026-11-20T08:15:42Z",
 "tool":"sqlmap","notes":"level=2 risk=1"}
```

### Algoritma `_match_runs`

1. Filter run dengan `src_ip` sama; bila run punya `dst_ip`, harus sama juga.
2. Ambil run yang jendelanya `[start_ts − 2 s, end_ts + 5 s]` memuat
   `first_ts` grup.
3. Urutkan kandidat:
   - **jarak** `first_ts` ke interval run (terdekat dulu),
   - **lama irisan** interval grup/run (terbesar dulu),
   - **waktu mulai run**.
4. Ambil kandidat pertama.

```mermaid
flowchart TD
    G["Grup: src, dst, first_ts, last_ts"] --> F["Filter run: src sama<br/>(dst sama bila diisi)"]
    F --> W{"first_ts di<br/>[start−2 s, end+5 s]?"}
    W -->|tidak| N["Tidak cocok"]
    W -->|ya| S["Urutkan: jarak → −irisan → start"]
    S --> P["Pilih run pertama"]
    P --> L["gt_attack_type, gt_severity,<br/>gt_is_attack, attack_run_id"]
    N --> B["Fallback: benign / info<br/>+ needs_review"]
```

### Mengapa bukan run paling awal?

Skrip serangan sering berjalan berdekatan. SQLi selesai 15:09:02, XSS mulai
15:09:03, dan alert login XSS bisa masuk jendela toleransi run SQLi. Dengan
mengurutkan berdasarkan jarak/irisan, alert tersebut menempel ke run XSS yang
benar. **Nama signature tidak menentukan label**; yang menentukan adalah run
aktivitas terdekat.

### Aturan label

- `gt_is_attack = 0` jika `attack_type == "benign"`, selain itu `1`.
- `attack_type` `prompt_injection` dipetakan ke `web_sqli` lewat
  `ATTACK_TYPE_ALIASES`.
- Bila > 1 run cocok, dicatat `needs_review: ... dipilih run terdekat <run_id>`.
- Bila tidak ada yang cocok: `benign` / `info`, `needs_review`.
- Label yang sudah ada **tidak ditimpa** (`skipped_existing`). Label manual
  aman dari proses otomatis.

Statistik keluaran:

```json
{"groups": 160, "labeled": 160, "skipped_existing": 0,
 "needs_review": 0, "unmatched": 0}
```

---

## 7. Tahap 6 — Split Dev/Test

**Kode:** `assign_splits` di `labeling.py`

- Stratified per `gt_attack_type`.
- Rasio dev default `SPLIT_DEV_RATIO=0.3` (50 dev / 110 test pada dataset 160).
- Seed default `SPLIT_SEED=42`.
- Untuk tiap tipe: urutkan `group_id`, acak dengan
  `random.Random(f"{seed}:{attack_type}")`.
- Jika `n >= 2`, `n_dev = round(n × ratio)` dijepit ke `[1, n−1]`; jika `n == 1`,
  grup masuk dev.
- Setelah dijalankan, `app_meta.split_frozen = "1"`; pemanggilan berikutnya
  tidak mengubah apa pun kecuali `force=True`.

Split dibekukan agar evaluasi test tidak terkontaminasi penyetelan ulang.

---

## 8. Tahap 7 — Triase LLM

```mermaid
sequenceDiagram
    autonumber
    participant C as CLI/API/Dashboard
    participant S as triage.service
    participant R as db.repo
    participant E as enrich
    participant G as TriageEngine
    participant P as Provider LLM

    C->>S: triage_group(group_id, model, prompt, enrichment)
    S->>R: find_cached_triage(kind=live)
    alt cache hit dan force=False
        R-->>S: hasil lama
        S-->>C: cached=True
    else cache miss
        S->>R: get_group + get_group_alerts
        S->>E: build_context_from_group()
        E-->>S: TriageContext
        S->>G: execute(context, model)
        G->>G: render system + user prompt
        G->>P: POST chat/completions atau /api/chat
        P-->>G: JSON
        G->>G: parse + validasi Pydantic + is_inconsistent()
        G-->>S: result + attempts + latency + raw
        S->>R: create_eval_run(kind=live) + insert_triage_result
        S-->>C: hasil baru
    end
```

### Cache

`find_cached_triage` mencari hasil `kind='live'` dengan kombinasi
`(group_id, model, prompt_version, enrichment)`. Batch melewati grup yang sudah
punya hasil live; `force=True` memaksa inferensi baru.

### Batch

`triage_batch` memilih grup:

- `split` diisi → `repo.groups_for_split` (grup berlabel pada split itu),
- `split` kosong → semua `alert_groups`,

lalu membatasi `limit` bila diberikan. Error per grup dicatat dan batch tetap
berjalan; hasil tidak menggagalkan seluruh batch.

### Penyimpanan

- Satu baris `eval_runs` bertipe `live` per grup (nama
  `live-<model>-<prompt>-<enrichment>`), berisi `config_json` tanpa API key.
- Satu baris `triage_results` per `(group_id, run_id)`.
- `raw_response` selalu diisi, termasuk saat JSON invalid atau timeout.
- `valid_json=0` bila semua percobaan gagal; `verdict`/`severity`/kategori
  `NULL`.
- `inconsistent=1` bila `verdict=false_positive` tetapi kategori bukan `benign`
  atau severity bukan `info`/`low`.

---

## 9. Tahap 8 — Evaluasi

**Kode:** `src/soc_assistant/eval/`

```mermaid
flowchart LR
    DB[("labels + triage_results")] --> ROWS["triage_rows_for_run"]
    ROWS --> M["compute_eval_metrics"]
    M --> T1["T1 biner"]
    M --> T2["T2 multi-kelas"]
    M --> T3["T3 verdict"]
    M --> T4["T4 kategori"]
    M --> OPS["Operasional"]
    T1 --> CI["bootstrap_f1_ci<br/>1000 resample"]
    T1 --> J["metrics_json"]
    T2 --> J
    T3 --> J
    T4 --> J
    OPS --> J
    CI --> J
    J --> ART["write_run_artifacts"]
    ART --> F1[("report_*.md")]
    ART --> F2[("confusion_*.png")]
    ART --> F3[("errors_*.csv")]
    ART --> F4[("config_*.json")]
    ART --> F5[("metrics_runs.csv<br/>model_comparison.csv")]
```

Detail metrik dan angka ada di [10-EVALUASI](10-EVALUASI.md).

---

## 10. Contoh Perjalanan Satu Grup

| Tahap | Nilai |
|---|---|
| EVE | `signature_id=2024311`, src `172.28.0.10`, dst `172.28.0.20`, 12 alert dalam 41 s |
| `alerts` | 12 baris, `event_id` unik, payload dipotong 500 char |
| `alert_groups` | 1 baris, `group_key=2024311|172.28.0.10|172.28.0.20`, `dst_ports=[80]` |
| `labels` | `gt_attack_type=web_sqli`, `gt_severity=high`, `gt_is_attack=1`, split `test` |
| Context | peran aset, `dst_criticality=high`, `dst_service=http`, korelasi port scan |
| LLM | `true_positive`, `high`, `web_sqli`, confidence 0.86, 1 attempt, ~12 s |
| `triage_results` | hasil + `raw_response` + `latency_ms` + `inconsistent=0` |
| Evaluasi | T1 TP, T2 correct, T3 TP, T4 correct |

---

## 11. Titik yang Sering Menjadi Sumber Bug

| Gejala | Periksa |
|---|---|
| Jumlah alert 0 | `event_type` bukan `alert`, atau file EVE kosong/salah path |
| Semua label `needs_review` | `eve.json` dan `attack_log.jsonl` tidak berasal dari run yang sama |
| Grup terlalu banyak | `GROUP_WINDOW_SECONDS` terlalu kecil atau timestamp tidak berurutan |
| Grup terlalu sedikit | Window terlalu besar atau `group_key` sama untuk kejadian berbeda |
| Triase selalu `cached=True` | Sudah ada hasil live untuk model/prompt/enrichment yang sama; pakai `force` |
| `valid_json=0` | Model tidak mengikuti skema, timeout, atau kuota; lihat `raw_response` |
| Metrik tidak muncul | Run belum `finish_eval_run`, atau split kosong |
| Label berubah setelah ingest ulang | `label_groups` tidak menimpa label lama; cek `skipped_existing` |

---

## Dokumen Terkait

- [04-DATABASE](04-DATABASE.md) — tabel dan relasi.
- [05-LLM](05-LLM.md) — prompt, skema, retry.
- [09-LAB](09-LAB.md) — cara menghasilkan `eve.json` dan `attack_log`.
- [10-EVALUASI](10-EVALUASI.md) — perhitungan metrik.
