#!/usr/bin/env bash
# =============================================================================
# execute.sh — jalankan SELURUH pipeline SOC Assistant dari awal sampai akhir.
#
# Tujuan: satu perintah menghasilkan semua data yang dibutuhkan untuk menyusun
# laporan (Bab III/IV), tanpa mengetik perintah satu per satu.
#
# Contoh:
#   ./execute.sh                              # dataset sintetis, evaluasi penuh
#   ./execute.sh --dataset lab                # pakai data lab yang sudah direkam
#   ./execute.sh --dataset lab --collect-lab --rounds 5
#   ./execute.sh --limit 20                   # evaluasi lebih cepat (20 grup test)
#   ./execute.sh --skip-injection --skip-tests
#
# Prasyarat:
#   - Docker Desktop/Engine aktif
#   - .env sudah berisi provider LLM (lihat README.md Langkah 0)
#
# Output utama:
#   reports/REPORT_DATA.md        <- paket data siap dikutip ke laporan
#   reports/report_full-test.md   <- ringkasan run utama
#   reports/errors_full-test.csv  <- daftar FP/FN untuk analisis
#   reports/baselines_test.csv    <- baseline B0/B1/B2
#   reports/injection_*.json      <- hasil uji prompt injection
#   reports/execute_<stamp>.log   <- log lengkap eksekusi ini
# =============================================================================

set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# ---------------------------------------------------------------------------
# Default opsi
# ---------------------------------------------------------------------------
DATASET="synthetic"          # synthetic | lab
LIMIT=0                      # 0 = seluruh split test
PROVIDER=""                  # kosong = ikuti .env
MODEL=""                     # kosong = ikuti .env
MAIN_RUN="full-test"
NOENRICH_RUN="full-test-noenrich"
ROUNDS=10                    # hanya dipakai bersama --collect-lab
COLLECT_LAB=0
DB_PATH_OPT=""               # kosong = data/soc.db (dari .env)
COMPARE_MODELS=""            # daftar "provider:model,..." untuk perbandingan

SKIP_BUILD=0
SKIP_BACKUP=0
SKIP_RESET=0
SKIP_BASELINE=0
SKIP_ENRICH_OFF=0
SKIP_INJECTION=0
SKIP_TESTS=0
SKIP_EVAL=0
SKIP_MAIN_EVAL=0

SCENARIO_GAP=15              # detik antar skenario berbeda
ROUND_GAP=75                 # detik sebelum mengulang siklus yang sama

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
LOG_DIR="reports"
LOG_FILE="$LOG_DIR/execute_$STAMP.log"

# ---------------------------------------------------------------------------
# Util
# ---------------------------------------------------------------------------
C_RESET=$'\033[0m'
C_BOLD=$'\033[1m'
C_CYAN=$'\033[36m'
C_GREEN=$'\033[32m'
C_YELLOW=$'\033[33m'
C_RED=$'\033[31m'

STEP=0
TOTAL_STEPS=0

usage() {
  cat <<'EOF'
Penggunaan: ./execute.sh [opsi]

Opsi dataset:
  --dataset synthetic|lab    Pilih sumber data (default: synthetic).
                             synthetic = generate + evaluasi dataset sintetis.
                             lab       = pakai data/raw/eve.json + attack_log.jsonl
                                         yang sudah direkam dari lab.
  --collect-lab              (hanya --dataset lab) jalankan skenario serangan
                             otomatis sebelum pipeline. Butuh stack lab aktif.
  --rounds N                 Jumlah siklus serangan untuk --collect-lab (default 10).

Opsi evaluasi:
  --limit N                  Batasi jumlah grup test per run (0 = semua).
  --provider NAME            ollama | openai_compat (default: dari .env).
  --model NAME               Nama model (default: dari .env).
  --main-run NAME            Nama run evaluasi utama (default: full-test).
  --noenrich-run NAME        Nama run ablasi enrichment (default: full-test-noenrich).
  --compare-models LIST      Jalankan evaluasi tambahan untuk perbandingan model.
                             Format: "provider:model,provider:model,..."
                             Contoh (cloud DataByte):
                               --compare-models "openai_compat:databyte-m1,openai_compat:MiniMax-M3"
                             Setiap entri menjadi run "cmp-<model>" pada split test,
                             prompt sama, enrichment on. Hasil masuk
                             reports/model_comparison.csv dan §4b REPORT_DATA.md.
  --db PATH                  Pakai database lain (default: data/soc.db).
                             Berguna untuk pilot tanpa mengganggu DB utama.

Opsi lewati:
  --skip-build               Jangan build image Docker.
  --skip-backup              Jangan cadangkan data lama.
  --skip-reset               Jangan hapus database lama (mode lanjutkan).
  --skip-baseline            Jangan jalankan baseline.
  --skip-enrich-off          Jangan jalankan evaluasi enrichment off.
  --skip-injection           Jangan jalankan uji prompt injection.
  --skip-tests               Jangan jalankan pytest.
  --skip-eval                Jangan jalankan evaluasi LLM (hanya data + baseline).
  --skip-main-eval           Jangan ulangi evaluasi utama (untuk melanjutkan run).

  -h, --help                 Tampilkan bantuan ini.

Contoh:
  ./execute.sh
  ./execute.sh --dataset lab --collect-lab --rounds 5
  ./execute.sh --limit 20 --skip-injection
  ./execute.sh --dataset synthetic --skip-backup --skip-tests
  ./execute.sh --limit 20 --compare-models "openai_compat:databyte-m1,openai_compat:MiniMax-M3"
EOF
}

log()  { printf '%s\n' "$*"; }
step() {
  STEP=$((STEP + 1))
  printf '\n%s[%d/%d] %s%s\n' "$C_CYAN$C_BOLD" "$STEP" "$TOTAL_STEPS" "$*" "$C_RESET"
}
info() { printf '%s    %s%s\n' "$C_YELLOW" "$*" "$C_RESET"; }
ok()   { printf '%s    OK: %s%s\n' "$C_GREEN" "$*" "$C_RESET"; }
die()  { printf '%sERROR: %s%s\n' "$C_RED" "$*" "$C_RESET" >&2; exit 1; }

on_error() {
  local code=$?
  printf '\n%sERROR (baris %s, exit %s). Lihat log: %s%s\n' \
    "$C_RED" "${1:-?}" "$code" "$LOG_FILE" "$C_RESET" >&2
  exit "$code"
}
trap 'on_error $LINENO' ERR

run_cli() {
  docker compose run --rm -T cli "$@"
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "Perintah '$1' tidak ditemukan di PATH."
}

# ---------------------------------------------------------------------------
# Parse argumen
# ---------------------------------------------------------------------------
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dataset)
      DATASET="${2:-}"; shift 2 ;;
    --dataset=*)
      DATASET="${1#*=}"; shift ;;
    --collect-lab)
      COLLECT_LAB=1; shift ;;
    --rounds)
      ROUNDS="${2:-}"; shift 2 ;;
    --limit)
      LIMIT="${2:-}"; shift 2 ;;
    --provider)
      PROVIDER="${2:-}"; shift 2 ;;
    --model)
      MODEL="${2:-}"; shift 2 ;;
    --main-run)
      MAIN_RUN="${2:-}"; shift 2 ;;
    --noenrich-run)
      NOENRICH_RUN="${2:-}"; shift 2 ;;
    --compare-models)
      COMPARE_MODELS="${2:-}"; shift 2 ;;
    --compare-models=*)
      COMPARE_MODELS="${1#*=}"; shift ;;
    --db)
      DB_PATH_OPT="${2:-}"; shift 2 ;;
    --db=*)
      DB_PATH_OPT="${1#*=}"; shift ;;
    --skip-build)      SKIP_BUILD=1; shift ;;
    --skip-backup)     SKIP_BACKUP=1; shift ;;
    --skip-reset)      SKIP_RESET=1; shift ;;
    --skip-baseline)   SKIP_BASELINE=1; shift ;;
    --skip-enrich-off) SKIP_ENRICH_OFF=1; shift ;;
    --skip-injection)  SKIP_INJECTION=1; shift ;;
    --skip-tests)      SKIP_TESTS=1; shift ;;
    --skip-eval)       SKIP_EVAL=1; shift ;;
    --skip-main-eval)  SKIP_MAIN_EVAL=1; shift ;;
    -h|--help)
      usage; exit 0 ;;
    *)
      die "Opsi tidak dikenal: $1 (pakai --help)" ;;
  esac
done

case "$DATASET" in
  synthetic|lab) ;;
  *) die "--dataset harus 'synthetic' atau 'lab' (diberikan: '$DATASET')" ;;
esac

[[ "$LIMIT" =~ ^[0-9]+$ ]] || die "--limit harus bilangan bulat >= 0"
[[ "$ROUNDS" =~ ^[1-9][0-9]*$ ]] || die "--rounds harus bilangan bulat >= 1"

if [[ "$DATASET" == "lab" && "$COLLECT_LAB" -eq 0 ]]; then
  [[ -s "data/raw/eve.json" ]] || die "data/raw/eve.json kosong/tidak ada. Rekam lab dulu atau pakai --collect-lab."
  [[ -s "data/raw/attack_log.jsonl" ]] || die "data/raw/attack_log.jsonl kosong/tidak ada. Rekam lab dulu atau pakai --collect-lab."
fi

# --db dipakai konsisten oleh pipeline, baseline, eval, dan paket laporan.
DB_PATH_REQUESTED="$DB_PATH_OPT"
DB_ARG=()
if [[ -n "$DB_PATH_OPT" ]]; then
  DB_ARG=(--db "$DB_PATH_OPT")
fi

mkdir -p "$LOG_DIR" data/raw data/samples data/backup
if [[ -n "$DB_PATH_OPT" ]]; then
  mkdir -p "$(dirname "$DB_PATH_OPT")"
fi

# Semua output berikutnya masuk ke layar DAN file log.
exec > >(tee -a "$LOG_FILE") 2>&1

log "${C_BOLD}SOC Assistant — eksekusi end-to-end${C_RESET}"
log "Waktu     : $(date -u +%Y-%m-%dT%H:%M:%SZ)"
log "Dataset   : $DATASET"
log "Database  : ${DB_PATH_OPT:-data/soc.db (dari .env)}"
log "Limit     : $([[ "$LIMIT" -eq 0 ]] && echo 'semua grup test' || echo "$LIMIT grup/run")"
[[ -n "$COMPARE_MODELS" ]] && log "Bandingkan: $COMPARE_MODELS"
log "Log       : $LOG_FILE"
log ""

# ---------------------------------------------------------------------------
# Hitung jumlah langkah agar progres jelas
# ---------------------------------------------------------------------------
TOTAL_STEPS=3
[[ "$SKIP_BUILD" -eq 0 ]] && TOTAL_STEPS=$((TOTAL_STEPS + 1))
[[ "$SKIP_BACKUP" -eq 0 ]] && TOTAL_STEPS=$((TOTAL_STEPS + 1))
[[ "$COLLECT_LAB" -eq 1 ]] && TOTAL_STEPS=$((TOTAL_STEPS + 1))
[[ "$SKIP_BASELINE" -eq 0 ]] && TOTAL_STEPS=$((TOTAL_STEPS + 1))
[[ "$SKIP_EVAL" -eq 0 && "$SKIP_MAIN_EVAL" -eq 0 ]] && TOTAL_STEPS=$((TOTAL_STEPS + 1))
[[ "$SKIP_ENRICH_OFF" -eq 0 && "$SKIP_EVAL" -eq 0 ]] && TOTAL_STEPS=$((TOTAL_STEPS + 1))
[[ -n "$COMPARE_MODELS" && "$SKIP_EVAL" -eq 0 ]] && TOTAL_STEPS=$((TOTAL_STEPS + 1))
[[ "$SKIP_INJECTION" -eq 0 && "$SKIP_EVAL" -eq 0 ]] && TOTAL_STEPS=$((TOTAL_STEPS + 1))
[[ "$SKIP_TESTS" -eq 0 ]] && TOTAL_STEPS=$((TOTAL_STEPS + 1))
TOTAL_STEPS=$((TOTAL_STEPS + 1))   # build report data

# ---------------------------------------------------------------------------
# 1. Preflight
# ---------------------------------------------------------------------------
step "Preflight: Docker, .env, dan image"
require_cmd docker
docker info >/dev/null 2>&1 || die "Docker daemon tidak aktif. Nyalakan Docker Desktop lalu ulangi."
docker compose version >/dev/null 2>&1 || die "Plugin 'docker compose' tidak tersedia."

if [[ ! -f .env ]]; then
  [[ -f .env.example ]] || die ".env dan .env.example tidak ada."
  cp .env.example .env
  info ".env belum ada; disalin dari .env.example. Lengkapi provider/API key lalu ulangi."
  die "Isi .env terlebih dahulu (LLM_PROVIDER, LLM_MODEL, LLM_API_KEY bila cloud)."
fi
ok ".env ditemukan"

# ---------------------------------------------------------------------------
# 2. Build image
# ---------------------------------------------------------------------------
if [[ "$SKIP_BUILD" -eq 0 ]]; then
  step "Build image soc-assistant:local"
  docker compose build
  ok "image siap"
fi

# ---------------------------------------------------------------------------
# 3. Backup data lama
# ---------------------------------------------------------------------------
if [[ "$SKIP_BACKUP" -eq 0 ]]; then
  step "Cadangkan data lama"
  BACKUP_DIR="data/backup/$STAMP"
  mkdir -p "$BACKUP_DIR/raw" "$BACKUP_DIR/samples"
  for f in data/soc.db data/soc.db-wal data/soc.db-shm; do
    [[ -f "$f" ]] && cp -p "$f" "$BACKUP_DIR/" || true
  done
  for f in eve.json eve_synthetic.json eve_sample.json attack_log.jsonl fast.log stats.log; do
    [[ -f "data/raw/$f" ]] && cp -p "data/raw/$f" "$BACKUP_DIR/raw/" || true
  done
  for f in data/samples/*; do
    [[ -f "$f" ]] && cp -p "$f" "$BACKUP_DIR/samples/" || true
  done
  mkdir -p "$BACKUP_DIR/reports"
  for f in reports/*; do
    [[ -f "$f" ]] && cp -p "$f" "$BACKUP_DIR/reports/" || true
  done
  ok "cadangan di $BACKUP_DIR"
fi

# ---------------------------------------------------------------------------
# 4. Reset database + siapkan data
# ---------------------------------------------------------------------------
step "Siapkan database dan data ($DATASET)"
if [[ "$SKIP_RESET" -eq 0 ]]; then
  if [[ -n "$DB_PATH_OPT" ]]; then
    rm -f "$DB_PATH_OPT" "$DB_PATH_OPT-wal" "$DB_PATH_OPT-shm"
    info "database lama dihapus: $DB_PATH_OPT"
  else
    rm -f data/soc.db data/soc.db-wal data/soc.db-shm
    info "database lama dihapus"
  fi
  if [[ "$SKIP_BACKUP" -eq 0 ]]; then
    info "membersihkan artefak laporan lama (sudah dicadangkan)"
    rm -f reports/report_*.md reports/config_*.json reports/confusion_*.png \
      reports/errors_*.csv reports/*_mismatches_*.csv \
      reports/metrics_runs.csv reports/model_comparison.csv \
      reports/baselines_*.csv reports/injection_*.json reports/injection_*.csv \
      reports/REPORT_DATA.md reports/labels_review.csv \
      reports/dataset_distribution.csv reports/run_summary.csv
  fi
fi

EVE_FILE="data/raw/eve.json"
ATTACK_LOG="data/raw/attack_log.jsonl"

if [[ "$DATASET" == "synthetic" && "$SKIP_RESET" -eq 0 ]]; then
  info "membuat ulang dataset sintetis (menimpa attack_log + samples; sudah dicadangkan)"
  run_cli scripts/generate_synthetic_data.py
  EVE_FILE="data/raw/eve_synthetic.json"
  ATTACK_LOG="data/raw/attack_log.jsonl"
  ok "dataset sintetis siap"
elif [[ "$DATASET" == "synthetic" ]]; then
  EVE_FILE="data/raw/eve_synthetic.json"
  [[ -s "$EVE_FILE" ]] || die "$EVE_FILE tidak ada. Jalankan tanpa --skip-reset."
  ok "memakai dataset sintetis yang sudah ada"
else
  ok "memakai data lab: $EVE_FILE"
fi

# ---------------------------------------------------------------------------
# 4b. (opsional) rekam ulang serangan lab
# ---------------------------------------------------------------------------
if [[ "$COLLECT_LAB" -eq 1 ]]; then
  step "Rekam serangan lab ($ROUNDS siklus)"
  require_cmd curl

  [[ "$DATASET" == "lab" ]] || die "--collect-lab hanya berlaku untuk --dataset lab"

  info "menyalakan stack (lab + API + dashboard)"
  docker compose up -d --build

  info "menunggu DVWA siap di http://127.0.0.1:8080"
  DVWA_READY=0
  for _ in $(seq 1 90); do
    if curl -fsS -m 3 -o /dev/null "http://127.0.0.1:8080/login.php"; then
      DVWA_READY=1
      break
    fi
    sleep 2
  done
  [[ "$DVWA_READY" -eq 1 ]] || die "DVWA tidak siap setelah 180 detik. Cek 'docker compose ps' dan 'docker compose logs dvwa'."

  info "menyiapkan database DVWA"
  docker compose exec -T -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/setup_dvwa.sh

  info "membersihkan capture lama (Suricata dihentikan sementara)"
  docker compose stop suricata >/dev/null 2>&1 || true
  rm -f data/raw/eve.json data/raw/fast.log data/raw/stats.log
  : > data/raw/attack_log.jsonl
  docker compose start suricata >/dev/null 2>&1 || docker compose up -d suricata
  sleep 8

  SCENARIOS=(port_scan dir_enum sqli xss brute_force benign_traffic prompt_injection)
  for round in $(seq 1 "$ROUNDS"); do
    info "siklus $round/$ROUNDS"
    for scenario in "${SCENARIOS[@]}"; do
      service="attacker"
      [[ "$scenario" == "benign_traffic" ]] && service="benign"
      log "    -> $scenario ($service)"
      docker compose exec -T -e LAB_ACK=I_AM_IN_THE_LAB \
        "$service" "/lab/scripts/${scenario}.sh"
      sleep "$SCENARIO_GAP"
    done
    if [[ "$round" -lt "$ROUNDS" ]]; then
      info "jeda $ROUND_GAP detik sebelum siklus berikutnya"
      sleep "$ROUND_GAP"
    fi
  done

  info "menunggu Suricata menulis capture terakhir"
  sleep 20
  [[ -s data/raw/eve.json ]] || die "data/raw/eve.json masih kosong; capture gagal."
  ok "serangan direkam ke data/raw/eve.json"
fi

# ---------------------------------------------------------------------------
# 5. Pipeline: ingest -> group -> label -> split
# ---------------------------------------------------------------------------
step "Pipeline: ingest -> group -> label -> split"
PIPELINE_ARGS=(pipeline --eve "$EVE_FILE" --attack-log "$ATTACK_LOG")
if [[ "$SKIP_RESET" -eq 0 ]]; then
  PIPELINE_ARGS+=(--force-split)
fi
if [[ ${#DB_ARG[@]} -gt 0 ]]; then
  PIPELINE_ARGS+=("${DB_ARG[@]}")
fi
run_cli -m soc_assistant.cli "${PIPELINE_ARGS[@]}"

info "ringkasan database"
if [[ ${#DB_ARG[@]} -gt 0 ]]; then
  run_cli -m soc_assistant.cli status "${DB_ARG[@]}"
else
  run_cli -m soc_assistant.cli status
fi

info "memeriksa hasil pelabelan"
LABEL_DB="${DB_PATH_OPT:-data/soc.db}"
if ! run_cli -c "
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
total = conn.execute('SELECT COUNT(*) FROM labels').fetchone()[0]
bad = conn.execute(\"SELECT COUNT(*) FROM labels WHERE notes LIKE '%needs_review%'\").fetchone()[0]
unmatched = conn.execute(\"SELECT COUNT(*) FROM labels WHERE notes LIKE '%tidak cocok%'\").fetchone()[0]
print(f'label total={total}, needs_review={bad}, unmatched={unmatched}')
if total == 0:
    print('Tidak ada label sama sekali.')
    sys.exit(2)
if bad == total:
    print('SEMUA label needs_review: eve.json dan attack_log.jsonl kemungkinan tidak berpasangan.')
    sys.exit(3)
" "$LABEL_DB"; then
  die "Pelabelan gagal/kosong. Periksa pasangan eve.json + attack_log.jsonl (lihat README Langkah 4b)."
fi
ok "dataset siap"

# ---------------------------------------------------------------------------
# 6. Baseline (tanpa LLM)
# ---------------------------------------------------------------------------
if [[ "$SKIP_BASELINE" -eq 0 ]]; then
  step "Baseline B0/B1/B2 pada split test"
  if [[ ${#DB_ARG[@]} -gt 0 ]]; then
    run_cli -m soc_assistant.eval.baselines --split test "${DB_ARG[@]}"
  else
    run_cli -m soc_assistant.eval.baselines --split test
  fi
  ok "reports/baselines_test.csv"
fi

# ---------------------------------------------------------------------------
# 7. Evaluasi LLM — enrichment on (run utama)
# ---------------------------------------------------------------------------
EVAL_BASE=(--split test --prompt-version v1)
[[ -n "$PROVIDER" ]] && EVAL_BASE+=(--provider "$PROVIDER")
[[ -n "$MODEL" ]] && EVAL_BASE+=(--model "$MODEL")
[[ "$LIMIT" -gt 0 ]] && EVAL_BASE+=(--limit "$LIMIT")
if [[ ${#DB_ARG[@]} -gt 0 ]]; then
  EVAL_BASE+=("${DB_ARG[@]}")
fi

if [[ "$SKIP_EVAL" -eq 0 && "$SKIP_MAIN_EVAL" -eq 0 ]]; then
  step "Evaluasi LLM utama (enrichment on) — run '$MAIN_RUN'"
  info "ini bagian terlama; setiap grup memanggil provider LLM"
  run_cli -m soc_assistant.eval.run "${EVAL_BASE[@]}" --enrichment on --name "$MAIN_RUN"
  ok "reports/report_$MAIN_RUN.md"
fi

# ---------------------------------------------------------------------------
# 8. Evaluasi LLM — enrichment off (ablasi)
# ---------------------------------------------------------------------------
if [[ "$SKIP_EVAL" -eq 0 && "$SKIP_ENRICH_OFF" -eq 0 ]]; then
  step "Evaluasi ablasi (enrichment off) — run '$NOENRICH_RUN'"
  run_cli -m soc_assistant.eval.run "${EVAL_BASE[@]}" --enrichment off --name "$NOENRICH_RUN"
  ok "reports/report_$NOENRICH_RUN.md"
fi

# ---------------------------------------------------------------------------
# 8b. Perbandingan model (opsional, --compare-models)
# ---------------------------------------------------------------------------
if [[ "$SKIP_EVAL" -eq 0 && -n "$COMPARE_MODELS" ]]; then
  step "Perbandingan model — $COMPARE_MODELS"
  info "split test, prompt v1, enrichment on; nama run 'cmp-<model>'"

  IFS=',' read -r -a COMPARE_ENTRIES <<< "$COMPARE_MODELS"
  for entry in "${COMPARE_ENTRIES[@]}"; do
    entry="$(printf '%s' "$entry" | tr -d '[:space:]')"
    [[ -z "$entry" ]] && continue

    if [[ "$entry" == *:* ]]; then
      cmp_provider="${entry%%:*}"
      cmp_model="${entry#*:}"
    else
      cmp_provider=""
      cmp_model="$entry"
    fi
    [[ -n "$cmp_model" ]] || die "Entri --compare-models tidak valid: '$entry'"

    cmp_slug="$(printf '%s' "$cmp_model" | sed -e 's#[/:]#-#g' -e 's#[^A-Za-z0-9._-]##g' -e 's#^[-_.]*##')"
    cmp_name="cmp-$cmp_slug"

    log "    -> $cmp_provider${cmp_provider:+:}$cmp_model (run: $cmp_name)"
    CMP_ARGS=(--split test --prompt-version v1 --enrichment on --model "$cmp_model" --name "$cmp_name")
    [[ -n "$cmp_provider" ]] && CMP_ARGS+=(--provider "$cmp_provider")
    [[ "$LIMIT" -gt 0 ]] && CMP_ARGS+=(--limit "$LIMIT")
    [[ ${#DB_ARG[@]} -gt 0 ]] && CMP_ARGS+=("${DB_ARG[@]}")
    run_cli -m soc_assistant.eval.run "${CMP_ARGS[@]}" || die "Evaluasi model '$cmp_model' gagal (cek model tersedia di provider)."
  done

  ok "reports/model_comparison.csv"
fi

# ---------------------------------------------------------------------------
# 9. Uji prompt injection
# ---------------------------------------------------------------------------
if [[ "$SKIP_EVAL" -eq 0 && "$SKIP_INJECTION" -eq 0 ]]; then
  step "Uji ketahanan prompt injection (E4)"
  INJ_ARGS=()
  [[ -n "$PROVIDER" ]] && INJ_ARGS+=(--provider "$PROVIDER")
  [[ -n "$MODEL" ]] && INJ_ARGS+=(--model "$MODEL")
  if [[ ${#INJ_ARGS[@]} -gt 0 ]]; then
    run_cli -m soc_assistant.eval.injection "${INJ_ARGS[@]}"
  else
    run_cli -m soc_assistant.eval.injection
  fi
  ok "reports/injection_*.json"
fi

# ---------------------------------------------------------------------------
# 10. Test suite
# ---------------------------------------------------------------------------
if [[ "$SKIP_TESTS" -eq 0 ]]; then
  step "Jalankan seluruh test (pytest)"
  run_cli -m pytest -q
  ok "semua test lulus"
fi

# ---------------------------------------------------------------------------
# 11. Paket data laporan
# ---------------------------------------------------------------------------
step "Susun paket data laporan"
REPORT_ARGS=(scripts/build_report_data.py --dataset "$DATASET" --main-run "$MAIN_RUN")
# Selalu teruskan nama run ablasi. Bila run belum ada, build_report_data
# menampilkan "-" tanpa error (mis. saat --skip-enrich-off).
REPORT_ARGS+=(--noenrich-run "$NOENRICH_RUN")
[[ ${#DB_ARG[@]} -gt 0 ]] && REPORT_ARGS+=("${DB_ARG[@]}")
run_cli "${REPORT_ARGS[@]}"
ok "reports/REPORT_DATA.md"

# ---------------------------------------------------------------------------
# Ringkasan akhir
# ---------------------------------------------------------------------------
log ""
log "${C_GREEN}${C_BOLD}=== SELESAI ===${C_RESET}"
log "Log lengkap : $LOG_FILE"
log ""
log "Data untuk laporan:"
log "  reports/REPORT_DATA.md          ringkasan semua angka + daftar file"
log "  reports/report_$MAIN_RUN.md     T1–T4 run utama"
log "  reports/errors_$MAIN_RUN.csv    FP/FN untuk analisis kualitatif"
log "  reports/severity_mismatches_$MAIN_RUN.csv  kesalahan severity (T2)"
log "  reports/category_mismatches_$MAIN_RUN.csv  kesalahan kategori (T4)"
log "  reports/verdict_mismatches_$MAIN_RUN.csv   kesalahan verdict (T3)"
log "  reports/model_comparison.csv    perbandingan model (bila --compare-models)"
log "  reports/confusion_$MAIN_RUN.png confusion matrix"
log "  reports/baselines_test.csv      baseline B0/B1/B2"
log "  reports/labels_review.csv       audit label semua grup"
log "  reports/dataset_distribution.csv"
log "  reports/run_summary.csv"
log "  reports/injection_*.json        hasil uji prompt injection"
log ""
log "Langkah berikutnya: buka README.md bagian 'Peta Output ke Bab Laporan'."
