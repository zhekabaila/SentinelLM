# 04 — Database (SQLite)

Database adalah pusat kebenaran sistem. Semua komponen (pipeline, triase, API,
dashboard, evaluasi) membaca/menulis ke file SQLite yang sama.

- **File:** `data/soc.db` (default `DB_PATH`)
- **DDL kanonik:** `src/soc_assistant/db/schema.sql`
- **Koneksi & migrasi:** `src/soc_assistant/db/schema.py`
- **Repository:** `src/soc_assistant/db/repo.py`

---

## 1. Koneksi dan PRAGMA

Setiap koneksi (`get_connection`) mengaktifkan:

```sql
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 30000;
PRAGMA journal_mode = WAL;
```

- **Foreign keys** menjaga integritas relasi.
- **WAL** memungkinkan dashboard membaca saat proses lain menulis.
- **Busy timeout 30 s** menghindari `database is locked` saat beberapa proses
  berjalan bersamaan.
- Timestamp disimpan sebagai **ISO 8601 UTC**:
  `2026-11-20T08:15:30.123Z`.

Database in-memory (`:memory:`) dipakai test; WAL tidak berlaku di sana.

---

## 2. ERD

```mermaid
erDiagram
    alert_groups ||--o{ alerts : "berisi"
    alert_groups ||--o| labels : "punya 1"
    alert_groups ||--o{ triage_results : "dinilai"
    eval_runs ||--o{ triage_results : "menghasilkan"
    triage_results ||--o{ analyst_feedback : "menerima"

    alert_groups {
        INTEGER id PK
        TEXT group_key "signature_id|src_ip|dst_ip"
        INTEGER signature_id
        TEXT signature
        TEXT category
        INTEGER source_severity "1/2/3"
        TEXT src_ip
        TEXT dst_ip
        TEXT dst_ports "JSON array"
        TEXT first_ts
        TEXT last_ts
        INTEGER alert_count
        INTEGER representative_alert_id
        TEXT created_at
    }

    alerts {
        INTEGER id PK
        TEXT event_id UK "sha1 deterministik"
        TEXT source
        TEXT ts
        TEXT src_ip
        INTEGER src_port
        TEXT dst_ip
        INTEGER dst_port
        TEXT proto
        INTEGER signature_id
        TEXT signature
        TEXT category
        INTEGER source_severity
        TEXT http_method
        TEXT http_url
        INTEGER http_status
        TEXT user_agent
        TEXT payload_excerpt
        TEXT raw_json
        INTEGER group_id FK
        TEXT created_at
    }

    labels {
        INTEGER group_id PK
        INTEGER gt_is_attack "0/1"
        TEXT gt_attack_type
        TEXT gt_severity
        TEXT label_source "auto/manual"
        TEXT attack_run_id
        TEXT split "dev/test"
        TEXT labeled_by
        TEXT notes
        TEXT updated_at
    }

    eval_runs {
        INTEGER id PK
        TEXT name
        TEXT kind "eval/live"
        TEXT model
        TEXT prompt_version
        INTEGER enrichment "0/1"
        TEXT split
        TEXT config_json
        TEXT metrics_json
        TEXT started_at
        TEXT finished_at
    }

    triage_results {
        INTEGER id PK
        INTEGER group_id FK
        INTEGER run_id FK
        TEXT verdict
        TEXT severity
        TEXT attack_category
        REAL confidence
        TEXT summary
        TEXT reasoning
        TEXT recommended_actions "JSON"
        TEXT indicators "JSON"
        INTEGER valid_json
        INTEGER attempts
        INTEGER inconsistent
        TEXT raw_response
        INTEGER latency_ms
        TEXT created_at
    }

    analyst_feedback {
        INTEGER id PK
        INTEGER triage_result_id FK
        INTEGER is_correct "0/1"
        TEXT correct_severity
        TEXT comment
        TEXT created_at
    }

    app_meta {
        TEXT key PK
        TEXT value
        TEXT updated_at
    }

    migration_log {
        INTEGER id PK
        TEXT migration_name
        TEXT applied_at
    }
```

---

## 3. Tabel

### 3.1 `alert_groups` — unit triase

Satu baris per kelompok alert. Identitas instance window dijaga unique index
`(group_key, first_ts)`.

| Kolom | Tipe | Null | Catatan |
|---|---|---|---|
| `id` | INTEGER | PK | Auto increment |
| `group_key` | TEXT | no | `signature_id|src_ip|dst_ip` |
| `signature_id` | INTEGER | no | SID Suricata |
| `signature` | TEXT | no | Nama rule |
| `category` | TEXT | ya | Kategori Suricata |
| `source_severity` | INTEGER | ya | 1 = tinggi, 2 = sedang, 3 = rendah |
| `src_ip`, `dst_ip` | TEXT | no | Alamat sumber/tujuan |
| `dst_ports` | TEXT | ya | JSON array port unik |
| `first_ts`, `last_ts` | TEXT | no | Batas waktu grup |
| `alert_count` | INTEGER | no | Default 1 |
| `representative_alert_id` | INTEGER | ya | `event_id` alert perwakilan |
| `created_at` | TEXT | no | Default sekarang |

### 3.2 `alerts` — alert mentah ternormalisasi

| Kolom | Tipe | Catatan |
|---|---|---|
| `id` | INTEGER PK | |
| `event_id` | TEXT UNIQUE | SHA-1 deterministik; kunci idempotensi |
| `source` | TEXT | Default `suricata` |
| `ts` | TEXT | ISO 8601 UTC |
| `src_ip`, `src_port`, `dst_ip`, `dst_port`, `proto` | | 5-tuple |
| `signature_id`, `signature`, `category`, `source_severity` | | Field rule |
| `http_method`, `http_url`, `http_status`, `user_agent` | | Bila ada |
| `payload_excerpt` | TEXT | Dipotong `PAYLOAD_MAX_CHARS` |
| `raw_json` | TEXT | Event EVE utuh (audit) |
| `group_id` | INTEGER FK | `ON DELETE SET NULL` |
| `created_at` | TEXT | |

### 3.3 `labels` — ground truth

Satu label per grup (`group_id` adalah PK sekaligus FK).

| Kolom | Tipe | Constraint |
|---|---|---|
| `group_id` | INTEGER PK | FK `alert_groups`, cascade |
| `gt_is_attack` | INTEGER | `CHECK IN (0,1)` |
| `gt_attack_type` | TEXT | Enum, lihat §4 |
| `gt_severity` | TEXT | `info/low/medium/high/critical` |
| `label_source` | TEXT | `auto` atau `manual` |
| `attack_run_id` | TEXT | `run_id` dari `attack_log.jsonl` |
| `split` | TEXT | `dev` atau `test` |
| `labeled_by` | TEXT | Nama anotator (manual) |
| `notes` | TEXT | Termasuk `needs_review` |
| `updated_at` | TEXT | |

### 3.4 `eval_runs` — satu eksekusi

| Kolom | Tipe | Catatan |
|---|---|---|
| `id` | INTEGER PK | |
| `name` | TEXT | Mis. `full-test`, `cmp-databyte-m1`, `live-...` |
| `kind` | TEXT | `eval` (batch) atau `live` (dashboard/API) |
| `model` | TEXT | Nama model |
| `prompt_version` | TEXT | Mis. `v1` |
| `enrichment` | INTEGER | 0/1 |
| `split` | TEXT | `dev`/`test`/`NULL` untuk live |
| `config_json` | TEXT | Provider, base URL, model, parameter, versi prompt |
| `metrics_json` | TEXT | Ringkasan T1–T4 + operasional + CI |
| `started_at`, `finished_at` | TEXT | |

`config_json` **tidak pernah** memuat API key.

### 3.5 `triage_results` — hasil LLM

| Kolom | Tipe | Catatan |
|---|---|---|
| `id` | INTEGER PK | |
| `group_id` | INTEGER FK | Cascade |
| `run_id` | INTEGER FK | Cascade |
| `verdict` | TEXT | `true_positive/false_positive/uncertain` |
| `severity` | TEXT | `info/low/medium/high/critical` |
| `attack_category` | TEXT | Enum kategori |
| `confidence` | REAL | 0–1 |
| `summary`, `reasoning` | TEXT | |
| `recommended_actions`, `indicators` | TEXT | JSON array |
| `valid_json` | INTEGER | 0/1 |
| `attempts` | INTEGER | 1–3 |
| `inconsistent` | INTEGER | 0/1 |
| `raw_response` | TEXT | Wajib, termasuk saat gagal |
| `latency_ms` | INTEGER | Total seluruh percobaan |
| `created_at` | TEXT | |

Unique `(group_id, run_id)` mencegah duplikat dalam satu run.

### 3.6 `analyst_feedback`

| Kolom | Tipe | Catatan |
|---|---|---|
| `id` | INTEGER PK | |
| `triage_result_id` | INTEGER FK | Cascade |
| `is_correct` | INTEGER | 0/1 |
| `correct_severity` | TEXT | Bila hasil salah |
| `comment` | TEXT | Catatan analis |
| `created_at` | TEXT | |

### 3.7 `app_meta` dan `migration_log`

- `app_meta`: key/value. Dipakai untuk `split_frozen`, `split_seed`,
  `split_dev_ratio`.
- `migration_log`: riwayat migrasi skema.

---

## 4. Enum dan Aturan Nilai

### `gt_attack_type` / `attack_category`

| Nilai | Arti |
|---|---|
| `reconnaissance` | Port scan, host discovery, banner grabbing |
| `web_sqli` | SQL injection |
| `web_xss` | Cross-site scripting |
| `web_dir_enum` | Directory/file enumeration, path traversal probing |
| `brute_force` | Brute force login (HTTP/SSH) |
| `malware_c2` | Indikasi komunikasi malware/C2 |
| `policy_violation` | Pelanggaran kebijakan |
| `benign` | Trafik normal / alert palsu |
| `other` | Serangan lain |

`prompt_injection` bukan enum label; saat pelabelan dipetakan ke `web_sqli`.

### `severity`

`info < low < medium < high < critical`

Ambang eskalasi untuk T1: `high` dan `critical` dianggap positif.

### `inconsistent = 1`

`verdict = false_positive` tetapi:

- `attack_category != benign`, **atau**
- `severity` bukan `info`/`low`.

Flag ini dihitung, bukan kegagalan validasi JSON. Nilainya tidak diperbaiki
diam-diam agar bias model tetap terlihat.

---

## 5. Indeks

| Index | Tabel | Kolom | Tujuan |
|---|---|---|---|
| `idx_groups_key` | `alert_groups` | `(group_key, last_ts)` | Pencarian grup per kunci |
| `idx_groups_src` | `alert_groups` | `(src_ip, first_ts)` | Korelasi per sumber |
| `idx_groups_window` | `alert_groups` | `(group_key, first_ts)` UNIQUE | Idempotensi grouping |
| `idx_alerts_group` | `alerts` | `group_id` | Ambil alert satu grup |
| `idx_alerts_ts` | `alerts` | `ts` | Urutan waktu |
| `idx_alerts_src_ts` | `alerts` | `(src_ip, ts)` | Korelasi 10 menit |
| `idx_labels_split` | `labels` | `split` | Ambil split |
| `idx_labels_attack_type` | `labels` | `gt_attack_type` | Stratified split/eval |
| `idx_labels_severity` | `labels` | `gt_severity` | Distribusi |
| `idx_eval_runs_kind` | `eval_runs` | `(kind, started_at)` | Riwayat run |
| `idx_triage_run` | `triage_results` | `run_id` | Evaluasi per run |
| `idx_triage_group` | `triage_results` | `group_id` | Hasil terakhir per grup |
| `idx_feedback_triage` | `analyst_feedback` | `triage_result_id` | Riwayat feedback |

---

## 6. Aturan Data

1. **Reset data lab = hapus `data/soc.db` lalu jalankan ulang ingest**
   (idempotent). Jangan `DELETE` manual per tabel.
2. `labels.split` ditetapkan **sekali** dengan seed tetap dan dibekukan lewat
   `app_meta.split_frozen`; tidak diubah setelah evaluasi test pertama kecuali
   `force` dengan catatan.
3. `triage_results` tidak di-overwrite. Hasil baru = `run_id` baru; unique
   `(group_id, run_id)` mencegah duplikat.
4. `raw_response` wajib terisi, termasuk saat JSON tidak valid.
5. Label manual tidak pernah ditimpa `label_groups`; grup yang sudah punya label
   dilewati (`skipped_existing`).
6. Migrasi dilakukan idempotent: DDL di `schema.sql`, lalu `_ensure_migrations`
   menambal kolom untuk database lama dan mencatatnya di `migration_log`.

---

## 7. Riwayat Migrasi

| No | Tanggal | Perubahan |
|---|---|---|
| 001 | — | Skema awal |
| 002 | 2026-11-14 | Tambah `triage_results.inconsistent` |
| 003 | 2026-11-14 | Unique index `alert_groups(group_key, first_ts)`; tabel `app_meta` dan `migration_log`; index `idx_alerts_src_ts`, `idx_labels_*`, `idx_eval_runs_kind`, `idx_triage_group`, `idx_feedback_triage` |

Saat ini `_ensure_migrations` secara eksplisit memastikan kolom `inconsistent`
ada. Perubahan skema berikutnya harus ditambahkan ke fungsi itu dengan pola yang
sama (cek `PRAGMA table_info`, `ALTER TABLE`, catat nama migrasi).

---

## 8. Siklus Hidup Data

```mermaid
stateDiagram-v2
    [*] --> Alert: ingest
    Alert --> Group: grouping
    Group --> Labeled: labeling
    Labeled --> Split: assign_splits
    Split --> Triaged: triage
    Triaged --> Evaluated: evaluate_run
    Evaluated --> [*]

    Group --> Group: persist_groups<br/>(recompute, idempotent)
    Labeled --> Labeled: label manual<br/>(tidak ditimpa)
```

- `alerts` boleh bertambah kapan saja (ingest ulang tidak menggandakan).
- `alert_groups` dihitung ulang penuh setiap `persist_groups`.
- `labels` bertahan; label manual diprioritaskan.
- `split` dibekukan.
- `triage_results` append-only per run.
- Evaluasi hanya membaca, lalu menulis `metrics_json`/artefak.

---

## 9. Query Berguna

```sql
-- Distribusi label per split
SELECT split, gt_attack_type, COUNT(*) AS n
FROM labels GROUP BY 1, 2 ORDER BY 1, 2;

-- Grup tanpa label (harus 0 sebelum evaluasi)
SELECT g.id
FROM alert_groups g
LEFT JOIN labels l ON l.group_id = g.id
WHERE l.group_id IS NULL;

-- Hasil triase vs ground truth untuk satu run
SELECT g.id, g.signature, l.gt_severity, t.severity,
       l.gt_is_attack, t.verdict, t.confidence
FROM triage_results t
JOIN labels l ON l.group_id = t.group_id
JOIN alert_groups g ON g.id = t.group_id
WHERE t.run_id = :run_id;

-- False positive / false negative T1
SELECT g.id, g.signature, l.gt_severity, t.severity
FROM triage_results t
JOIN labels l ON l.group_id = t.group_id
JOIN alert_groups g ON g.id = t.group_id
WHERE t.run_id = :run_id
  AND (
    (l.gt_severity IN ('high','critical')
      AND COALESCE(t.severity,'') NOT IN ('high','critical'))
    OR
    (l.gt_severity NOT IN ('high','critical')
      AND t.severity IN ('high','critical'))
  );

-- Hasil tidak konsisten
SELECT group_id, verdict, severity, attack_category
FROM triage_results WHERE inconsistent = 1;

-- Split sudah dibekukan?
SELECT value FROM app_meta WHERE key = 'split_frozen';

-- Run dan metriknya
SELECT id, name, kind, model, prompt_version, enrichment, split, finished_at
FROM eval_runs ORDER BY id DESC;

-- Respons gagal validasi
SELECT id, group_id, attempts, latency_ms, substr(raw_response, 1, 200)
FROM triage_results WHERE valid_json = 0;

-- Feedback analis terbaru
SELECT f.*, t.group_id
FROM analyst_feedback f
JOIN triage_results t ON t.id = f.triage_result_id
ORDER BY f.id DESC;
```

---

## 10. Backup, Reset, dan Audit

```bash
# Backup DB + WAL (penting: WAL bisa memuat transaksi terbaru)
cp -p data/soc.db data/soc.db-wal data/soc.db-shm data/backup/ 2>/dev/null || true

# Reset penuh (execute.sh sudah mencadangkan otomatis)
rm -f data/soc.db data/soc.db-wal data/soc.db-shm
docker compose run --rm cli -m soc_assistant.cli pipeline \
  --eve data/raw/eve_synthetic.json \
  --attack-log data/raw/attack_log.jsonl --force-split
```

Audit label cepat tersedia di `reports/labels_review.csv` (dibuat
`scripts/build_report_data.py`), memuat semua grup, label, `attack_run_id`, dan
`notes`.

---

## Dokumen Terkait

- [03-ALUR-DATA](03-ALUR-DATA.md) — bagaimana setiap tabel terisi.
- [05-LLM](05-LLM.md) — arti kolom `valid_json`, `inconsistent`, `attempts`.
- [10-EVALUASI](10-EVALUASI.md) — cara metrik dihitung dari tabel.
- [12-KONFIGURASI](12-KONFIGURASI.md) — `DB_PATH`.
