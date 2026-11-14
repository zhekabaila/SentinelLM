# DATABASE.md — Skema Database (SQLite)

File: `data/soc.db`. Setiap koneksi (via `db.schema.get_connection()`) mengaktifkan
`PRAGMA foreign_keys = ON;` dan `PRAGMA journal_mode = WAL;`. Semua timestamp
disimpan sebagai **ISO 8601 UTC** (`2026-11-20T08:15:30.123Z`).

DDL kanonik ada di `src/soc_assistant/db/schema.sql`; `db/schema.py` menjalankan
DDL tersebut lalu menambal kolom untuk database lama (migrasi idempotent).

## 1. Relasi

```
alert_groups 1───* alerts
alert_groups 1───1 labels
alert_groups 1───* triage_results *───1 eval_runs
triage_results 1───* analyst_feedback
app_meta (key/value)         migration_log (riwayat)
```

## 2. DDL

```sql
PRAGMA foreign_keys = ON;

-- Satu baris per kelompok alert (unit triase)
CREATE TABLE IF NOT EXISTS alert_groups (
  id                       INTEGER PRIMARY KEY AUTOINCREMENT,
  group_key                TEXT    NOT NULL,           -- "sigid|src_ip|dst_ip"
  signature_id             INTEGER NOT NULL,
  signature                TEXT    NOT NULL,
  category                 TEXT,
  source_severity          INTEGER,                    -- 1=tinggi, 2=sedang, 3=rendah
  src_ip                   TEXT    NOT NULL,
  dst_ip                   TEXT    NOT NULL,
  dst_ports                TEXT,                       -- JSON array
  first_ts                 TEXT    NOT NULL,
  last_ts                  TEXT    NOT NULL,
  alert_count              INTEGER NOT NULL DEFAULT 1,
  representative_alert_id  INTEGER,
  created_at               TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_groups_key ON alert_groups(group_key, last_ts);
CREATE INDEX IF NOT EXISTS idx_groups_src ON alert_groups(src_ip, first_ts);
-- Identitas instance window: satu (group_key, first_ts) unik -> grouping idempotent.
CREATE UNIQUE INDEX IF NOT EXISTS idx_groups_window
  ON alert_groups(group_key, first_ts);

-- Alert mentah ternormalisasi
CREATE TABLE IF NOT EXISTS alerts (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id         TEXT    NOT NULL UNIQUE,            -- sha1 deterministik (idempotent)
  source           TEXT    NOT NULL DEFAULT 'suricata',
  ts               TEXT    NOT NULL,
  src_ip           TEXT    NOT NULL,
  src_port         INTEGER,
  dst_ip           TEXT    NOT NULL,
  dst_port         INTEGER,
  proto            TEXT,
  signature_id     INTEGER NOT NULL,
  signature        TEXT    NOT NULL,
  category         TEXT,
  source_severity  INTEGER,                            -- 1=tinggi, 2=sedang, 3=rendah
  http_method      TEXT,
  http_url         TEXT,
  http_status      INTEGER,
  user_agent       TEXT,
  payload_excerpt  TEXT,                               -- maks PAYLOAD_MAX_CHARS
  raw_json         TEXT    NOT NULL,                   -- event EVE asli
  group_id         INTEGER REFERENCES alert_groups(id) ON DELETE SET NULL,
  created_at       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_alerts_group  ON alerts(group_id);
CREATE INDEX IF NOT EXISTS idx_alerts_ts     ON alerts(ts);
CREATE INDEX IF NOT EXISTS idx_alerts_src_ts ON alerts(src_ip, ts);

-- Ground truth (satu per grup)
CREATE TABLE IF NOT EXISTS labels (
  group_id       INTEGER PRIMARY KEY REFERENCES alert_groups(id) ON DELETE CASCADE,
  gt_is_attack   INTEGER NOT NULL CHECK (gt_is_attack IN (0,1)),
  gt_attack_type TEXT    NOT NULL,   -- enum, lihat bagian 3
  gt_severity    TEXT    NOT NULL CHECK (gt_severity IN ('info','low','medium','high','critical')),
  label_source   TEXT    NOT NULL CHECK (label_source IN ('auto','manual')),
  attack_run_id  TEXT,               -- id dari attack_log.jsonl
  split          TEXT    NOT NULL CHECK (split IN ('dev','test')),
  labeled_by     TEXT,
  notes          TEXT,
  updated_at     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_labels_split       ON labels(split);
CREATE INDEX IF NOT EXISTS idx_labels_attack_type ON labels(gt_attack_type);
CREATE INDEX IF NOT EXISTS idx_labels_severity    ON labels(gt_severity);

-- Satu eksekusi evaluasi (atau 'live' untuk penggunaan dashboard)
CREATE TABLE IF NOT EXISTS eval_runs (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  name           TEXT    NOT NULL,
  kind           TEXT    NOT NULL CHECK (kind IN ('eval','live')),
  model          TEXT    NOT NULL,
  prompt_version TEXT    NOT NULL,
  enrichment     INTEGER NOT NULL DEFAULT 1,
  split          TEXT,                                  -- 'dev' | 'test' | NULL untuk live
  config_json    TEXT,
  metrics_json   TEXT,                                  -- ringkasan metrik
  started_at     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  finished_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_eval_runs_kind ON eval_runs(kind, started_at);

-- Hasil triase LLM
CREATE TABLE IF NOT EXISTS triage_results (
  id                  INTEGER PRIMARY KEY AUTOINCREMENT,
  group_id            INTEGER NOT NULL REFERENCES alert_groups(id) ON DELETE CASCADE,
  run_id              INTEGER NOT NULL REFERENCES eval_runs(id)    ON DELETE CASCADE,
  verdict             TEXT CHECK (verdict IN ('true_positive','false_positive','uncertain')),
  severity            TEXT CHECK (severity IN ('info','low','medium','high','critical')),
  attack_category     TEXT,
  confidence          REAL,
  summary             TEXT,
  reasoning           TEXT,
  recommended_actions TEXT,                             -- JSON array
  indicators          TEXT,                             -- JSON array
  valid_json          INTEGER NOT NULL DEFAULT 1,
  attempts            INTEGER NOT NULL DEFAULT 1,
  inconsistent        INTEGER NOT NULL DEFAULT 0,       -- lihat LLM_SPEC bagian 3
  raw_response        TEXT    NOT NULL,
  latency_ms          INTEGER,
  created_at          TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (group_id, run_id)
);
CREATE INDEX IF NOT EXISTS idx_triage_run   ON triage_results(run_id);
CREATE INDEX IF NOT EXISTS idx_triage_group ON triage_results(group_id);

-- Umpan balik analis dari dashboard
CREATE TABLE IF NOT EXISTS analyst_feedback (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  triage_result_id  INTEGER NOT NULL REFERENCES triage_results(id) ON DELETE CASCADE,
  is_correct        INTEGER NOT NULL CHECK (is_correct IN (0,1)),
  correct_severity  TEXT,
  comment           TEXT,
  created_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_feedback_triage ON analyst_feedback(triage_result_id);

-- Metadata aplikasi (mis. split_frozen=1 setelah assign_splits)
CREATE TABLE IF NOT EXISTS app_meta (
  key        TEXT PRIMARY KEY,
  value      TEXT,
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Riwayat migrasi skema
CREATE TABLE IF NOT EXISTS migration_log (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  migration_name TEXT NOT NULL,
  applied_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
```

## 3. Enum

**`attack_category` / `gt_attack_type`** (dipakai di prompt, skema Pydantic, dan label):

| Nilai | Arti |
|---|---|
| `reconnaissance` | Port scan, host discovery, banner grabbing |
| `web_sqli` | SQL injection |
| `web_xss` | Cross-site scripting |
| `web_dir_enum` | Directory/file enumeration, path traversal probing |
| `brute_force` | Brute force login (HTTP/SSH) |
| `malware_c2` | Indikasi komunikasi malware / C2 |
| `policy_violation` | Pelanggaran kebijakan |
| `benign` | Trafik normal / alert palsu |
| `other` | Serangan lain |

**`severity`:** `info` < `low` < `medium` < `high` < `critical` (rubrik di `LAB_SETUP.md` §5).

**Ambang eskalasi:** `severity ∈ {high, critical}` dianggap **perlu eskalasi** (positif) untuk metrik biner T1.

**`inconsistent = 1`:** `verdict = false_positive` tetapi kategori bukan `benign`
atau severity bukan `info` (melanggar aturan `LLM_SPEC.md` §3). Flag ini dihitung,
bukan kegagalan validasi JSON.

## 4. Aturan Data

1. Reset data lab = hapus `data/soc.db` lalu jalankan ulang `ingest` (idempotent),
   bukan `DELETE` manual.
2. `labels.split` ditetapkan **sekali** dengan seed tetap (`SPLIT_SEED`, default 42)
   dan dibekukan via `app_meta.split_frozen`; tidak diubah setelah evaluasi test
   pertama, kecuali `--force` dengan catatan.
3. `triage_results` tidak di-overwrite. Hasil baru = `run_id` baru; unique
   `(group_id, run_id)` mencegah duplikat dalam satu run.
4. `raw_response` wajib terisi, termasuk saat JSON tidak valid.
5. Migrasi: DDL di `db/schema.sql`; `init_db()` menambal kolom baru untuk DB lama
   dan mencatatnya di `migration_log`.

## 5. Query Berguna

```sql
-- Distribusi label per split
SELECT split, gt_attack_type, COUNT(*) FROM labels GROUP BY 1,2;

-- Grup tanpa label (harus 0 sebelum evaluasi)
SELECT g.id FROM alert_groups g
LEFT JOIN labels l ON l.group_id = g.id
WHERE l.group_id IS NULL;

-- Hasil triase vs ground truth untuk satu run
SELECT g.id, g.signature, l.gt_severity, t.severity, l.gt_is_attack, t.verdict
FROM triage_results t
JOIN labels l ON l.group_id = t.group_id
JOIN alert_groups g ON g.id = t.group_id
WHERE t.run_id = :run_id;

-- Hasil tidak konsisten (aturan false_positive)
SELECT group_id, severity, attack_category, verdict
FROM triage_results WHERE inconsistent = 1;

-- Split sudah dibekukan?
SELECT value FROM app_meta WHERE key = 'split_frozen';
```

## 6. Riwayat Migrasi

| No | Tanggal | Perubahan |
|---|---|---|
| 001 | — | Skema awal |
| 002 | 2026-11-14 | Tambah `triage_results.inconsistent` |
| 003 | 2026-11-14 | Unique index `alert_groups(group_key, first_ts)`; tabel `app_meta` dan `migration_log`; index `idx_alerts_src_ts`, `idx_labels_*`, `idx_eval_runs_kind`, `idx_triage_group`, `idx_feedback_triage` |
