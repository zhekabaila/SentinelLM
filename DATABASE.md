# DATABASE.md — Skema Database (SQLite)

File: `data/soc.db`. Aktifkan `PRAGMA foreign_keys = ON;` dan `PRAGMA journal_mode = WAL;` setiap koneksi dibuka. Semua timestamp disimpan sebagai **ISO 8601 UTC** (`2026-11-20T08:15:30.123Z`).

## 1. Relasi

```
alert_groups 1───* alerts
alert_groups 1───1 labels
alert_groups 1───* triage_results *───1 eval_runs
triage_results 1───* analyst_feedback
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
  source_severity          INTEGER,                    -- severity asli Suricata (1=tinggi, 3=rendah)
  src_ip                   TEXT    NOT NULL,
  dst_ip                   TEXT    NOT NULL,
  dst_ports                TEXT,                       -- JSON array
  first_ts                 TEXT    NOT NULL,
  last_ts                  TEXT    NOT NULL,
  alert_count              INTEGER NOT NULL DEFAULT 1,
  representative_alert_id  INTEGER,
  created_at               TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_groups_key  ON alert_groups(group_key, last_ts);
CREATE INDEX IF NOT EXISTS idx_groups_src  ON alert_groups(src_ip, first_ts);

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
  source_severity  INTEGER,
  http_method      TEXT,
  http_url         TEXT,
  http_status      INTEGER,
  user_agent       TEXT,
  payload_excerpt  TEXT,                               -- maks PAYLOAD_MAX_CHARS
  raw_json         TEXT    NOT NULL,                   -- event EVE asli
  group_id         INTEGER REFERENCES alert_groups(id) ON DELETE SET NULL,
  created_at       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_alerts_group ON alerts(group_id);
CREATE INDEX IF NOT EXISTS idx_alerts_ts    ON alerts(ts);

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
  raw_response        TEXT    NOT NULL,
  latency_ms          INTEGER,
  created_at          TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (group_id, run_id)
);
CREATE INDEX IF NOT EXISTS idx_triage_run ON triage_results(run_id);

-- Umpan balik analis dari dashboard
CREATE TABLE IF NOT EXISTS analyst_feedback (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  triage_result_id  INTEGER NOT NULL REFERENCES triage_results(id) ON DELETE CASCADE,
  is_correct        INTEGER NOT NULL CHECK (is_correct IN (0,1)),
  correct_severity  TEXT,
  comment           TEXT,
  created_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
```

## 3. Enum

**`attack_category` / `gt_attack_type`** (satu daftar dipakai di prompt, skema Pydantic, dan label):

| Nilai | Arti |
|---|---|
| `reconnaissance` | Port scan, host discovery, banner grabbing |
| `web_sqli` | SQL injection |
| `web_xss` | Cross-site scripting |
| `web_dir_enum` | Directory/file enumeration, path traversal probing |
| `brute_force` | Brute force login (HTTP/SSH) |
| `malware_c2` | Indikasi komunikasi malware / C2 |
| `policy_violation` | Pelanggaran kebijakan (mis. protokol tidak diizinkan) |
| `benign` | Trafik normal / alert palsu |
| `other` | Serangan lain yang tidak masuk kategori di atas |

**`severity`:** `info` < `low` < `medium` < `high` < `critical` (rubrik penentuan di `LAB_SETUP.md` bagian 5).

**Ambang eskalasi:** `severity ∈ {high, critical}` dianggap **perlu eskalasi** (positif) untuk metrik biner.

## 4. Aturan Data

1. Hapus-ulang data lab dilakukan dengan menghapus `data/soc.db` dan menjalankan ulang `ingest` (idempotent), bukan dengan `DELETE` manual.
2. `labels.split` ditetapkan **sekali** dengan seed tetap dan tidak diubah setelah evaluasi test pertama dijalankan.
3. `triage_results` tidak pernah di-overwrite. Hasil baru = `run_id` baru.
4. `raw_response` wajib terisi, termasuk saat JSON tidak valid.
5. Migrasi: simpan DDL di `src/soc_assistant/db/schema.sql`; perubahan skema ditulis sebagai `migrations/NNN_nama.sql` dan dicatat di bagian bawah file ini.

## 5. Query Berguna

```sql
-- Distribusi label per split
SELECT split, gt_attack_type, COUNT(*) FROM labels GROUP BY 1,2;

-- Grup tanpa label (harus 0 sebelum evaluasi)
SELECT g.id FROM alert_groups g LEFT JOIN labels l ON l.group_id = g.id WHERE l.group_id IS NULL;

-- Hasil triase vs ground truth untuk satu run
SELECT g.id, g.signature, l.gt_severity, t.severity, l.gt_is_attack, t.verdict
FROM triage_results t
JOIN labels l ON l.group_id = t.group_id
JOIN alert_groups g ON g.id = t.group_id
WHERE t.run_id = :run_id;
```

## 6. Riwayat Migrasi

| No | Tanggal | Perubahan |
|---|---|---|
| 001 | — | Skema awal |
