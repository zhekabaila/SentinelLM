-- Database schema for SOC Assistant
-- File: data/soc.db (SQLite)
-- PRAGMA foreign_keys = ON dan journal_mode = WAL diaktifkan pada setiap
-- koneksi oleh soc_assistant.db.schema.get_connection().
-- Semua timestamp disimpan sebagai ISO 8601 UTC (2026-11-20T08:15:30.123Z).

PRAGMA foreign_keys = ON;

-- ============================================================
-- Tabel: alert_groups
-- ============================================================
-- Satu baris per kelompok alert (unit triase)
CREATE TABLE IF NOT EXISTS alert_groups (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  group_key TEXT NOT NULL,           -- "signature_id|src_ip|dst_ip"
  signature_id INTEGER NOT NULL,
  signature TEXT NOT NULL,
  category TEXT,
  source_severity INTEGER,           -- severity asli Suricata (1=tinggi, 3=rendah)
  src_ip TEXT NOT NULL,
  dst_ip TEXT NOT NULL,
  dst_ports TEXT,                    -- JSON array
  first_ts TEXT NOT NULL,
  last_ts TEXT NOT NULL,
  alert_count INTEGER NOT NULL DEFAULT 1,
  representative_alert_id INTEGER,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_groups_key ON alert_groups(group_key, last_ts);
CREATE INDEX IF NOT EXISTS idx_groups_src ON alert_groups(src_ip, first_ts);
-- Satu instance window untuk satu group_key. first_ts deterministik sehingga
-- menjalankan grouping ulang bersifat idempotent.
CREATE UNIQUE INDEX IF NOT EXISTS idx_groups_window
  ON alert_groups(group_key, first_ts);

-- ============================================================
-- Tabel: alerts
-- ============================================================
-- Alert mentah ternormalisasi
CREATE TABLE IF NOT EXISTS alerts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE,     -- sha1 deterministik (idempotent)
  source TEXT NOT NULL DEFAULT 'suricata',
  ts TEXT NOT NULL,
  src_ip TEXT NOT NULL,
  src_port INTEGER,
  dst_ip TEXT NOT NULL,
  dst_port INTEGER,
  proto TEXT,
  signature_id INTEGER NOT NULL,
  signature TEXT NOT NULL,
  category TEXT,
  source_severity INTEGER,           -- 1=tinggi, 2=sedang, 3=rendah
  http_method TEXT,
  http_url TEXT,
  http_status INTEGER,
  user_agent TEXT,
  payload_excerpt TEXT,              -- maks PAYLOAD_MAX_CHARS
  raw_json TEXT NOT NULL,            -- event EVE asli
  group_id INTEGER REFERENCES alert_groups(id) ON DELETE SET NULL,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_alerts_group ON alerts(group_id);
CREATE INDEX IF NOT EXISTS idx_alerts_ts ON alerts(ts);
CREATE INDEX IF NOT EXISTS idx_alerts_src_ts ON alerts(src_ip, ts);

-- ============================================================
-- Tabel: labels
-- ============================================================
-- Ground truth (satu per grup)
CREATE TABLE IF NOT EXISTS labels (
  group_id INTEGER PRIMARY KEY REFERENCES alert_groups(id) ON DELETE CASCADE,
  gt_is_attack INTEGER NOT NULL CHECK (gt_is_attack IN (0,1)),
  gt_attack_type TEXT NOT NULL,      -- enum, lihat DATABASE.md bagian 3
  gt_severity TEXT NOT NULL CHECK (gt_severity IN ('info','low','medium','high','critical')),
  label_source TEXT NOT NULL CHECK (label_source IN ('auto','manual')),
  attack_run_id TEXT,                -- id dari attack_log.jsonl
  split TEXT NOT NULL CHECK (split IN ('dev','test')),
  labeled_by TEXT,
  notes TEXT,
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_labels_split ON labels(split);
CREATE INDEX IF NOT EXISTS idx_labels_attack_type ON labels(gt_attack_type);
CREATE INDEX IF NOT EXISTS idx_labels_severity ON labels(gt_severity);

-- ============================================================
-- Tabel: eval_runs
-- ============================================================
-- Satu eksekusi evaluasi (atau 'live' untuk penggunaan dashboard)
CREATE TABLE IF NOT EXISTS eval_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('eval','live')),
  model TEXT NOT NULL,
  prompt_version TEXT NOT NULL,
  enrichment INTEGER NOT NULL DEFAULT 1,
  split TEXT,                        -- 'dev' | 'test' | NULL untuk live
  config_json TEXT,
  metrics_json TEXT,                 -- ringkasan metrik
  started_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_eval_runs_kind ON eval_runs(kind, started_at);

-- ============================================================
-- Tabel: triage_results
-- ============================================================
-- Hasil triase LLM
CREATE TABLE IF NOT EXISTS triage_results (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  group_id INTEGER NOT NULL REFERENCES alert_groups(id) ON DELETE CASCADE,
  run_id INTEGER NOT NULL REFERENCES eval_runs(id) ON DELETE CASCADE,
  verdict TEXT CHECK (verdict IN ('true_positive','false_positive','uncertain')),
  severity TEXT CHECK (severity IN ('info','low','medium','high','critical')),
  attack_category TEXT,
  confidence REAL,
  summary TEXT,
  reasoning TEXT,
  recommended_actions TEXT,          -- JSON array
  indicators TEXT,                   -- JSON array
  valid_json INTEGER NOT NULL DEFAULT 1,
  attempts INTEGER NOT NULL DEFAULT 1,
  inconsistent INTEGER NOT NULL DEFAULT 0,  -- flag LLM_SPEC bagian 3
  raw_response TEXT NOT NULL,
  latency_ms INTEGER,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (group_id, run_id)
);
CREATE INDEX IF NOT EXISTS idx_triage_run ON triage_results(run_id);
CREATE INDEX IF NOT EXISTS idx_triage_group ON triage_results(group_id);

-- ============================================================
-- Tabel: analyst_feedback
-- ============================================================
-- Umpan balik analis dari dashboard
CREATE TABLE IF NOT EXISTS analyst_feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  triage_result_id INTEGER NOT NULL REFERENCES triage_results(id) ON DELETE CASCADE,
  is_correct INTEGER NOT NULL CHECK (is_correct IN (0,1)),
  correct_severity TEXT,
  comment TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_feedback_triage ON analyst_feedback(triage_result_id);

-- ============================================================
-- Tabel: app_meta
-- ============================================================
-- Metadata aplikasi (mis. split sudah dibekukan dengan seed tertentu)
CREATE TABLE IF NOT EXISTS app_meta (
  key TEXT PRIMARY KEY,
  value TEXT,
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- ============================================================
-- Tabel: migration_log
-- ============================================================
-- Riwayat migrasi skema
CREATE TABLE IF NOT EXISTS migration_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  migration_name TEXT NOT NULL,
  applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Migrasi idempotent (catatan saja; ALTER TABLE untuk DB lama ditangani
-- oleh init_db()).
INSERT OR IGNORE INTO migration_log (migration_name) VALUES ('schema_awal');
INSERT OR IGNORE INTO migration_log (migration_name) VALUES ('002_triage_inconsistent');
