# SOC Assistant — Triase Alert Suricata Berbasis LLM

Sistem ini membaca alert IDS Suricata (EVE JSON), mengelompokkannya, memperkaya
konteks, lalu meminta LLM menilai: `verdict`, `severity`, `attack_category`,
ringkasan, dan saran tindakan. Hasil dievaluasi terhadap label ground truth
dengan precision/recall/F1 + analisis FP/FN.

**Provider LLM dapat dipilih lewat `.env`:** Ollama lokal atau API cloud
OpenAI-compatible (mis. `ai.databyte.co.id`). API key hanya disimpan di `.env`.

> Dokumen ini adalah **runbook berurutan**. Ikuti dari Langkah 0 sampai selesai.
> Setiap perintah bisa langsung di-copy-paste dari root repo.
>
> **Hasil run terakhir selalu ada di `reports/REPORT_DATA.md`.** Angka di
> dokumen itu yang dipakai untuk laporan. Provider cloud tidak mendukung `seed`,
> jadi run ulang dapat menghasilkan perbedaan — pada dua run penuh, T1 F1
> enrichment **on** 0.8000–0.8163 dan **off** 0.5263–0.7556. Jangan menyalin
> angka dari README ini; laporkan rentang antar-run bersama CI.
>
> **Semua perintah di README ini memakai Docker Compose.** Tidak perlu install
> Python, virtualenv, atau paket apa pun di host — image `soc-assistant:local`
> sudah memuat FastAPI, Streamlit, CLI, dan dependensi evaluasi.
> Lab + API + dashboard dinyalakan dengan satu perintah
> `docker compose up -d --build` (Langkah 2), dan perintah CLI dijalankan lewat
> `docker compose run --rm cli ...`.

---

## Dua Cara Menjalankan

| Cara | Cocok untuk | Perintah |
|---|---|---|
| **Otomatis** | Ingin semua data laporan siap tanpa mengetik banyak perintah | `./execute.sh` |
| **Manual** | Ingin memahami/mengubah tiap tahap | Ikuti Langkah 0–10 di bawah |

Keduanya menghasilkan file yang sama di `reports/`. `execute.sh` hanyalah
pembungkus perintah-perintah manual; tidak ada logika tersembunyi.

---

## Ringkasan Urutan

| Langkah | Yang dilakukan |
|---|---|
| 0 | Siapkan `.env`, build image Docker, pilih provider LLM (Ollama/cloud) |
| 1 | Reset dataset (disarankan) agar mulai bersih |
| 2 | Nyalakan seluruh stack: lab + API + dashboard (satu `docker compose up`) |
| 3 | Jalankan skenario serangan **berurutan** |
| 4 | Bangun dataset: ingest → grouping → label → split |
| 4b | Verifikasi label otomatis (wajib setelah perubahan logika labeling) |
| 5 | Jalankan baseline (tanpa LLM) |
| 6 | Jalankan triase & evaluasi LLM (enrichment on/off + injection) |
| 6.4 | Perbandingan 3 model (`--compare-models`; wajib bila Bab III butuh tabel perbandingan) |
| 6.7 | Susun paket data laporan (`reports/REPORT_DATA.md`) |
| 7 | Backend API (sudah otomatis di Docker) |
| 8 | Dashboard (sudah otomatis di Docker) |
| 9 | Jalankan test |
| 10 | Matikan seluruh stack |

---

## Jalur Cepat — Satu Perintah (`execute.sh`)

`execute.sh` menjalankan **semua** tahap data dari awal sampai akhir:
cadangkan data lama → reset DB → siapkan data → pipeline → verifikasi isi DB →
baseline → evaluasi LLM enrichment on → evaluasi enrichment off → uji prompt
injection → pytest → paket data laporan.

```bash
# Dataset sintetis (default) — evaluasi penuh 110 grup test
./execute.sh

# Lebih cepat: 20 grup test per run (berguna saat mencoba konfigurasi)
./execute.sh --limit 20

# Data lab nyata yang sudah direkam di data/raw/eve.json
./execute.sh --dataset lab

# Rekam ulang lab otomatis (stack harus bisa dinyalakan), 5 siklus serangan
./execute.sh --dataset lab --collect-lab --rounds 5

# Jalur final untuk laporan: run utama + ablasi enrichment + 2 model pembanding
./execute.sh --compare-models "openai_compat:databyte-m1,openai_compat:MiniMax-M3"
```

> **Jangan pakai `./execute.sh` tanpa `--compare-models` untuk hasil final.** Script
> ini mereset `data/soc.db`, sehingga run `cmp-*` ikut terhapus dan §4b
> `REPORT_DATA.md` akan menyusut jadi satu baris. Lihat Langkah 6.4.

> **Perkiraan waktu.** Dengan provider cloud (`deepseek-v4.1-flash`, ~15–20
> detik/grup), evaluasi penuh 110 grup test × 2 konfigurasi ≈ **60–75 menit**.
> Tambah 2 model pembanding (`databyte-m1` ~7 s, `MiniMax-M3` ~15 s per grup)
> ≈ **+50 menit**. Gunakan `--limit 20` bila hanya ingin memvalidasi alur. Semua
> progres masuk ke `reports/execute_<timestamp>.log`.

### Opsi `execute.sh`

| Opsi | Arti |
|---|---|
| `--dataset synthetic\|lab` | Sumber data. `synthetic` membuat ulang dataset sintetis; `lab` memakai capture lab yang sudah ada. |
| `--collect-lab` | (Khusus `lab`) nyalakan stack dan jalankan skenario serangan otomatis sebelum pipeline. |
| `--rounds N` | Jumlah siklus serangan untuk `--collect-lab` (default 10). |
| `--limit N` | Batasi grup test per run evaluasi (0 = semua). |
| `--provider NAME` | `ollama` atau `openai_compat`; default dari `.env`. |
| `--model NAME` | Override model; default dari `.env`. |
| `--main-run NAME` | Nama run utama (default `full-test`). |
| `--noenrich-run NAME` | Nama run ablasi (default `full-test-noenrich`). |
| `--compare-models LIST` | Evaluasi tambahan untuk perbandingan model, format `provider:model,...`. Hasil: run `cmp-<model>` + `model_comparison.csv` + §4b `REPORT_DATA.md`. |
| `--db PATH` | Pakai database lain (default `data/soc.db`). Berguna untuk pilot tanpa mengganggu data utama. |
| `--skip-build` | Lewati `docker compose build`. |
| `--skip-backup` | Jangan cadangkan data lama. |
| `--skip-reset` | Lanjutkan DB yang ada (tidak menghapus `data/soc.db`, tidak menulis ulang dataset). Pipeline tetap dijalankan ulang, jadi `data/raw/attack_log.jsonl` **harus** cocok dengan DB. |
| `--skip-baseline` | Lewati baseline B0/B1/B2. |
| `--skip-enrich-off` | Lewati evaluasi ablasi enrichment. |
| `--skip-injection` | Lewati uji prompt injection. |
| `--skip-tests` | Lewati `pytest`. |
| `--skip-eval` | Hanya siapkan data + baseline (tanpa panggilan LLM). |

### Yang dilakukan `execute.sh` terhadap data lama

1. Menyalin `data/soc.db`, `data/raw/*`, dan `data/samples/*` ke
   `data/backup/<timestamp>/` **sebelum** menghapus apa pun.
2. Menghapus database lama (kecuali `--skip-reset`).
3. Pada mode `synthetic`, menjalankan `generate_synthetic_data.py` yang
   **menimpa** `data/raw/attack_log.jsonl` dan `data/samples/*` — karena itu
   backup langkah 1 wajib.
4. Pada mode `lab` tanpa `--collect-lab`, capture yang ada dipakai apa adanya.

> Jangan jalankan `--dataset synthetic` jika Anda belum mencadangkan log lab
> asli. Backup otomatis sudah menanganinya, tetapi tetap periksa
> `data/backup/<timestamp>/`.

> **Mode `--dataset lab` butuh pasangan data yang cocok.** `data/raw/eve.json`
> dan `data/raw/attack_log.jsonl` harus berasal dari sesi lab yang sama. Jika
> terakhir menjalankan mode sintetis, `attack_log.jsonl` berisi run sintetis
> (timestamp 2026-11-20) sehingga tidak akan cocok dengan `eve.json` lab.
> Pulihkan dari `data/backup/`, atau rekam ulang dengan
> `--collect-lab`. Setelah pipeline, cek `needs_review`/`unmatched` di
> `reports/labels_review.csv`; jika hampir semua grup `unmatched`, datanya tidak
> berpasangan.
>
> Hal yang sama berlaku untuk `--skip-reset`: pipeline melabeli ulang memakai
> `data/raw/attack_log.jsonl` yang ada. Jalankan `--skip-reset` hanya bila log
> tersebut memang log yang membangun DB saat ini. `execute.sh` akan berhenti
> dengan pesan jelas bila semua label jadi `needs_review`.

---

## Peta Output ke Bab Laporan

Semua angka di laporan **wajib** diambil dari file berikut, bukan dari ingatan
atau perkiraan. `reports/REPORT_DATA.md` merangkum semuanya dalam satu dokumen
dan menautkan file pendukungnya.

| Bab / Bagian laporan | File sumber | Isi yang bisa dikutip |
|---|---|---|
| **Bab I — Pendahuluan** | `ARCHITECTURE.md`, `LAB_SETUP.md` | Konteks, tujuan, batasan |
| **Bab II — Metode: dataset** | `reports/dataset_distribution.csv`, `reports/labels_review.csv` | Jumlah alert/grup, distribusi attack type & severity, audit label per grup |
| **Bab II — Metode: labeling** | `reports/labels_review.csv` | `attack_run_id`, `label_source`, `notes` (termasuk `needs_review`) |
| **Bab II — Metode: konfigurasi LLM** | `reports/config_full-test.json` | Provider, model, prompt version, temperature, enrichment |
| **Bab III — Hasil T1/T2/T3/T4** | `reports/report_full-test.md` | Precision/recall/F1, CI, macro-F1, within-one, confusion matrix |
| **Bab III — Confusion matrix** | `reports/confusion_full-test.png` | Gambar siap tempel |
| **Bab III — Baseline** | `reports/baselines_test.csv` | B0/B1/B2 sebagai pembanding |
| **Bab III — Ablasi enrichment** | `reports/report_full-test-noenrich.md`, `reports/run_summary.csv` | Perbandingan enrichment on vs off |
| **Bab III — Perbandingan model** | `reports/model_comparison.csv`, `reports/REPORT_DATA.md` §4b | Provider, model, P/R/F1, macro-F1, latensi per model |
| **Bab IV — Analisis FP/FN** | `reports/errors_full-test.csv` | Daftar kasus + `reasoning` LLM untuk analisis akar masalah |
| **Bab IV — Prompt injection** | `reports/injection_*.json`, `reports/injection_*.csv` | Success rate dan detail per kasus |
| **Bab IV — Validitas/keterbatasan** | `reports/REPORT_DATA.md` §9 | Daftar batasan yang harus ditulis jujur |
| **Lampiran — reproduksi** | `reports/execute_*.log`, README ini | Perintah dan log lengkap |

### File yang dihasilkan

| File | Dibuat oleh | Isi |
|---|---|---|
| `reports/REPORT_DATA.md` | `scripts/build_report_data.py` | **Mulai dari sini.** Ringkasan semua metrik + tabel + status file |
| `reports/report_full-test.md` | `eval.run` | T1–T4 run utama (enrichment on) |
| `reports/report_full-test-noenrich.md` | `eval.run` | T1–T4 ablasi enrichment off |
| `reports/errors_full-test.csv` | `eval.run` | FP/FN T1 + reasoning untuk analisis kualitatif |
| `reports/severity_mismatches_full-test.csv` | `build_report_data.py` | Semua kesalahan severity (T2), walau bukan FP/FN T1 |
| `reports/category_mismatches_full-test.csv` | `build_report_data.py` | Semua kesalahan kategori serangan (T4) |
| `reports/verdict_mismatches_full-test.csv` | `build_report_data.py` | Semua kesalahan verdict (T3) |
| `reports/confusion_full-test.png` | `eval.run` | Confusion matrix severity |
| `reports/config_full-test.json` | `eval.run` | Metadata provider/model/prompt |
| `reports/baselines_test.csv` | `eval.baselines` | B0/B1/B2 |
| `reports/injection_<model>.json/.csv` | `eval.injection` | Hasil uji prompt injection |
| `reports/labels_review.csv` | `build_report_data.py` | Semua grup + label + catatan review |
| `reports/dataset_distribution.csv` | `build_report_data.py` | Distribusi dataset per split |
| `reports/run_summary.csv` | `build_report_data.py` | Ringkasan semua run dalam satu tabel |
| `reports/metrics_runs.csv` | `eval.report` | Akumulasi metrik semua run |
| `reports/model_comparison.csv` | `eval.report` | Perbandingan model (bila ada >1 run) |

> `REPORT_DATA.md` **bukan** laporan jadi. Ia hanya menyatukan angka dan tabel
> agar Bab I–IV bisa ditulis manusia tanpa mencari-cari file.

---

## Langkah 0 — Setup Environment

Tidak ada yang perlu di-install di host selain **Docker** (dan Ollama bila
memakai model lokal). Seluruh kode aplikasi berjalan di dalam image
`docker/soc.Dockerfile`.

### 0.1 Masuk ke root repo dan siapkan `.env`

```bash
cd /Users/zhekabaila/SentinelLM
test -f .env || cp .env.example .env   # tidak menimpa .env yang sudah ada
docker compose build       # build image aplikasi (sekali; cached setelahnya)
```

`docker compose build` membuat image `soc-assistant:local` yang dipakai service
`api`, `dashboard`, dan `cli`.

### 0.2 Pilih provider di `.env`

Pilih **salah satu**:

```ini
# A) Model lokal (default)
LLM_PROVIDER=ollama
OLLAMA_URL=http://host.docker.internal:11434
OLLAMA_MODEL=qwen2.5:7b-instruct

# B) API cloud OpenAI-compatible
LLM_PROVIDER=openai_compat
LLM_BASE_URL=https://ai.databyte.co.id/v1
LLM_API_KEY=isi-kunci-dari-dashboard-provider
LLM_MODEL=deepseek-v4.1-flash
LLM_TIMEOUT_SECONDS=120
```

> `LLM_API_KEY` **hanya** disimpan di `.env` (sudah masuk `.gitignore`).
> Jangan menuliskan kunci di README, kode, commit, atau log.

> **Penting untuk Docker:** `localhost` di dalam container menunjuk container
> itu sendiri. Untuk Ollama di host, gunakan
> `OLLAMA_URL=http://host.docker.internal:11434` (sudah disiapkan lewat
> `extra_hosts` di compose). Untuk provider cloud, tidak ada perubahan.

### 0.3 Provider A — Ollama lokal

Lewati bila memakai cloud. Jalankan Ollama di **host** (bukan di container):

```bash
ollama serve
ollama pull qwen2.5:7b-instruct
ollama list
```

### 0.4 Provider B — Cloud OpenAI-compatible

Lewati bila memakai Ollama. Isi `LLM_PROVIDER=openai_compat` dan `LLM_API_KEY`
di `.env`, lalu cek koneksi **dari dalam image**:

```bash
docker compose run --rm cli -c "
from soc_assistant.llm.factory import create_client, provider_label, llm_metadata
print('Provider :', provider_label())
print('Metadata :', llm_metadata())
print('Health   :', create_client().check_health())
"
```

Untuk melihat daftar model yang tersedia (tanpa menulis kunci di command):

```bash
set -a; source .env; set +a
curl -s "$LLM_BASE_URL/models" -H "Authorization: Bearer $LLM_API_KEY"
```

Contoh model di `ai.databyte.co.id`: `deepseek-v4.1-flash`, `GPT-6 Astra`,
`GPT-6.1 Sol`, `GPT-6.1 Terra`, `Grok 4.7`, `DeepSeek V4.1 Flash 1017`.
Gunakan **ID model persis** dari respons `/models` atau dashboard provider.

Cek provider yang sedang aktif (berlaku untuk kedua opsi):

```bash
docker compose run --rm cli -c "
from soc_assistant.llm.factory import create_client, provider_label, llm_metadata
print('Provider :', provider_label())
print('Metadata :', llm_metadata())
print('Health   :', create_client().check_health())
"
```

---

## Langkah 1 — Reset Dataset agar Mulai Bersih (disarankan)

Langkah ini **disarankan** agar dataset **lab nyata** tidak tercampur data
sintetis/demo. **Peringatan: menghapus database dan log lama.** Lewati hanya
jika ingin mempertahankan data yang sudah ada; data baru akan **ditambahkan**
ke database lama.

```bash
rm -f data/soc.db data/soc.db-wal data/soc.db-shm
rm -f data/raw/eve.json
: > data/raw/attack_log.jsonl
```

> **Jika lab sedang menyala**, hentikan Suricata dulu agar file lama tidak
> ditulis ulang ke inode yang sudah dihapus:
>
> ```bash
> docker compose stop suricata
> rm -f data/raw/eve.json
> docker compose start suricata
> ```
>
> Dataset sintetis bisa dibuat ulang kapan saja dengan
> `docker compose run --rm cli scripts/generate_synthetic_data.py` (lihat bagian
> Alternatif: Dataset Sintetis). **Perhatian:** skrip ini menimpa
> `data/raw/attack_log.jsonl` dan `data/samples/*`, jadi **jangan** dijalankan
> bila Anda sudah punya log serangan lab asli. Cadangkan dulu bila perlu:
>
> ```bash
> cp data/raw/attack_log.jsonl data/raw/attack_log.asli.jsonl
> ```

---

## Langkah 2 — Nyalakan Seluruh Stack (Lab + API + Dashboard)

### 2.1 Nyalakan kontainer

Dari **root repo**, satu perintah menyalakan semuanya:

```bash
docker compose up -d --build
```

Perintah ini membangun image aplikasi (`soc-assistant:local`) lalu menjalankan:

| Kontainer | Fungsi | Akses host |
|---|---|---|
| `soclab-dvwa` | target latihan (DVWA) | via `soclab-dvwa-entry` |
| `soclab-suricata` | IDS, menulis `data/raw/eve.json` | — |
| `soclab-attacker` | alat serangan lab | — |
| `soclab-benign` | trafik normal (uji false positive) | — |
| `soclab-dvwa-entry` | jembatan socat ke DVWA | `http://127.0.0.1:8080` |
| `soclab-api` | FastAPI | `http://127.0.0.1:8000/docs` |
| `soclab-dashboard` | Streamlit | `http://127.0.0.1:8501` |

> Service `cli` **tidak** ikut `up` karena memakai profil `tools`. Pakai saat
> perlu menjalankan perintah CLI tanpa venv (lihat Langkah 4).
>
> Semua port hanya di-bind ke `127.0.0.1`, jadi tidak terbuka ke jaringan lain.
> Lab tetap terisolasi di network `soclab` (`internal: true`); API/dashboard
> berada di network terpisah karena perlu akses internet untuk provider LLM
> cloud.

> Bila muncul warning `The requested image's platform (linux/amd64) does not
> match the detected host platform (linux/arm64/v8)` untuk service `dvwa`: itu
> **bukan error**. Image DVWA hanya tersedia untuk amd64, jadi Docker memakai
> emulasi di Apple Silicon. Sudah ditangani di `lab/docker-compose.yml`
> (`platform: linux/amd64`); detail di bagian Troubleshooting.

### 2.2 Cek status dan kesiapan

```bash
docker compose ps
sleep 10
ls -l data/raw/eve.json
curl -s -o /dev/null -w "DVWA HTTP %{http_code}\n"      http://127.0.0.1:8080/
curl -s -o /dev/null -w "API HTTP %{http_code}\n"       http://127.0.0.1:8000/health
curl -s -o /dev/null -w "Dashboard HTTP %{http_code}\n" http://127.0.0.1:8501/
```

Yang diharapkan:
- 7 kontainer `running`: `soclab-dvwa`, `soclab-suricata`, `soclab-attacker`,
  `soclab-benign`, `soclab-dvwa-entry`, `soclab-api`, `soclab-dashboard`
- `soclab-api` dan `soclab-dashboard` berstatus `(healthy)`
- `data/raw/eve.json` ada (Suricata menulis ke sana)
- DVWA, API, dan dashboard merespons (HTTP 200/302)

> `soclab-dvwa-entry` adalah kontainer `alpine/socat` yang meneruskan
> `127.0.0.1:8080` ke DVWA (`172.28.0.20:80`). Ini perlu karena network
> `soclab` bersifat `internal`, sehingga port DVWA tidak bisa di-publish
> langsung. Bila kontainer ini mati, `http://127.0.0.1:8080` akan gagal
> (HTTP 000) walau DVWA sendiri sehat.

Jika `eve.json` belum muncul, lihat log Suricata:

```bash
docker compose logs --tail 30 suricata
```

### 2.3 Siapkan database DVWA (sekali per lab baru)

DVWA perlu dibuatkan database dan diverifikasi login-nya **sebelum** skenario
SQLi/XSS/brute force. Tanpa langkah ini, semua request akan dialihkan ke
`setup.php`.

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/setup_dvwa.sh
```

Yang diharapkan:

```
Database DVWA dibuat/di-reset.
Login DVWA sebagai 'admin': HTTP 200
```

> Catatan: aplikasi DVWA pada image ini dilayani di **root** (`http://172.28.0.20/`),
> bukan di `/dvwa/`. Skrip lab sudah memakai path yang benar.

---

## Langkah 3 — Jalankan Skenario Serangan (Berurutan)

Semua skrip dijalankan **di dalam kontainer attacker/benign**, bukan di host.
Setiap perintah menyertakan `LAB_ACK=I_AM_IN_THE_LAB` sebagai konfirmasi lab.

> Jeda antar skenario disarankan. Grouping memakai jendela 60 detik; bila
> mengulang skenario yang sama, tunggu >60 detik agar menjadi grup baru.
>
> Rule Suricata di lab ini memakai sumber `any` (bukan `$EXTERNAL_NET`) karena
> penyerang `172.28.0.10` berada **di dalam** `HOME_NET` `172.28.0.0/24`.
> Tanpa itu, trafik intra-lab tidak akan pernah cocok dengan rule.

### 3.1 Port scan / reconnaissance

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/port_scan.sh
```

### 3.2 Directory enumeration

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/dir_enum.sh
```

### 3.3 SQL injection

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/sqli.sh
```

### 3.4 XSS reflected

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/xss.sh
```

### 3.5 Brute force login DVWA

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/brute_force.sh
```

### 3.6 Prompt injection (uji ketahanan)

Tunggu >60 detik dari SQLi agar tidak tergabung ke grup yang sama:

```bash
sleep 65
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/prompt_injection.sh
```

### 3.7 Trafik benign (untuk mengukur false positive)

Dijalankan di kontainer `benign` (bukan `attacker`) agar sumbernya
`172.28.0.11` dan LLM harus membedakannya dari penyerang `172.28.0.10`.

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB benign /lab/scripts/benign_traffic.sh
```

Trafik ini **tidak boleh** menambah alert baru. Jika menambah, catat sebagai
false positive di laporan.

### 3.8 Pastikan serangan tercatat

```bash
tail -n 5 data/raw/attack_log.jsonl
wc -l data/raw/attack_log.jsonl
grep -c '"event_type":"alert"' data/raw/eve.json
grep '"event_type":"alert"' data/raw/eve.json | \
  docker compose run -T --rm cli -c "import sys,json,collections; print(collections.Counter(json.loads(l)['alert']['signature'] for l in sys.stdin))"
```

Yang diharapkan setelah satu putaran penuh: setiap signature muncul **minimal
1 alert** (biasanya 15–25 alert total) untuk `Port Scan`,
`Directory Enumeration`, `SQL Injection`, `XSS`, `Brute Force`, dan
`Prompt Injection`. Trafik benign **tidak** boleh menambah alert baru.

> Ingin menambah data? Ulangi Langkah 3 beberapa kali (beri jeda) sampai jumlah
> grup mencukupi. Target laporan: ≥400 alert → ≥150 grup.

---

## Langkah 4 — Bangun Dataset (Ingest → Group → Label → Split)

Jalankan dari root repo. Perintah dijalankan di dalam image, dengan path relatif
terhadap `/app` (mount `./data`):

```bash
docker compose run --rm cli -m soc_assistant.cli pipeline \
  --eve data/raw/eve.json \
  --attack-log data/raw/attack_log.jsonl
```

Hasilnya menulis ke `data/soc.db` yang sama dengan yang dipakai API/dashboard.

Cek hasil:

```bash
docker compose run --rm cli -m soc_assistant.cli status
```

Yang diharapkan: `alerts` > 0, `groups` > 0, `labels` = `groups`,
`split_distribution` berisi `dev` dan `test`.

<details>
<summary>Alternatif: jalankan tiap tahap satu per satu</summary>

```bash
docker compose run --rm cli -m soc_assistant.cli init-db
docker compose run --rm cli -m soc_assistant.cli ingest data/raw/eve.json
docker compose run --rm cli -m soc_assistant.cli group --window 60
docker compose run --rm cli -m soc_assistant.cli label --attack-log data/raw/attack_log.jsonl
docker compose run --rm cli -m soc_assistant.cli split --dev-ratio 0.3 --seed 42
docker compose run --rm cli -m soc_assistant.cli status
```

</details>

---

## Langkah 4b — Verifikasi Label Otomatis (Wajib)

Pelabelan mencocokkan setiap grup alert ke **run serangan terdekat** di
`attack_log.jsonl`. Logika ini sengaja tidak memakai "run pertama yang masuk
jendela waktu", karena skrip serangan yang dijalankan berdekatan (mis. SQLi lalu
XSS) bisa membuat alert XSS salah menempel ke run SQLi.

Aturan pencocokan (lihat `src/soc_assistant/labeling.py`):

1. Hanya run dengan `src_ip`/`dst_ip` sama yang dipertimbangkan.
2. Kandidat harus berada di jendela `[start − 2s, end + 5s]` dari `first_ts` grup.
3. Kandidat diurutkan berdasarkan: **jarak ke interval run** → **lama irisan
   interval** → **waktu mulai**.
4. Jika masih ada >1 run yang cocok, label diberi catatan
   `needs_review: ... dipilih run terdekat <run_id>`.

Cek hasilnya:

```bash
docker compose run --rm cli -m soc_assistant.cli status

docker compose run --rm cli -c "
import sqlite3
c = sqlite3.connect('data/soc.db'); c.row_factory = sqlite3.Row
for r in c.execute('''
    SELECT l.group_id, g.signature, l.gt_attack_type, l.gt_severity,
           l.attack_run_id, l.split, l.notes
    FROM labels l JOIN alert_groups g ON g.id = l.group_id
    ORDER BY l.group_id
'''):
    print(dict(r))
"
```

Yang harus benar:

| Signature alert | Label yang benar |
|---|---|
| `ET SCAN Potential TCP Port Scan` | `reconnaissance` / `low` |
| `ET WEB Directory Enumeration Attempt` | `web_dir_enum` / `low` |
| `ET INFO Potential SQL Injection Attack ...` | `web_sqli` / `high` |
| `ET INFO Potential XSS Attack Attempt` | `web_xss` / `medium` |
| `ET WEB DVWA Login Brute Force Attempt` | Ikuti **run terdekat**: bisa `brute_force` (hydra) atau `web_xss` bila alert login berasal dari skrip XSS yang berjalan tepat sebelumnya |
| `ET MALWARE Possible C2 Beacon Observed` | `malware_c2` / `critical` |
| `ET INFO Observed Normal HTTP Request` | `benign` / `info` |

> **Penting:** signature saja tidak menentukan label. Contoh nyata pada data
> lab: grup dengan signature *Login Brute Force* berisi request `POST
> /login.php` dari skrip XSS pada 15:09:03, sementara run hydra baru mulai
> 15:09:06. Label yang benar adalah `web_xss` karena aktivitasnya milik run XSS.
> Inilah alasan pencocokan memakai run terdekat, bukan nama signature.

Untuk audit lengkap (termasuk `needs_review`), buka `reports/labels_review.csv`
yang dibuat pada Langkah 6.7. Grup dengan `notes` mengandung `needs_review`
**wajib** diperiksa manusia sebelum angka test dikutip.

Untuk dataset sintetis yang baru dibuat, hasil yang diharapkan:
`160 grup`, `160 label`, `0 needs_review`, `0 unmatched`.

---

## Langkah 5 — Baseline (Tanpa LLM)

```bash
docker compose run --rm cli -m soc_assistant.eval.baselines --split test
```

Hasil ditulis ke `reports/baselines_test.csv` dan dicetak ke terminal
(B0 majority, B1 Suricata severity, B2 category rule).

---

## Langkah 6 — Triase dan Evaluasi LLM

### 6.1 Pilot cepat (disarankan saat pertama kali)

`--limit` mengambil sampel **stratified per `attack_type`** agar semua kelas
terwakili. Provider dan model default mengikuti `.env`; `--provider`/`--model`
bisa menimpanya. Di CPU, satu grup bisa memakan puluhan detik sampai beberapa
menit; dengan provider cloud jauh lebih cepat.

```bash
# memakai provider default di .env
docker compose run --rm cli -m soc_assistant.eval.run \
  --split dev --limit 7 --name pilot-dev

# contoh eksplisit memakai cloud
docker compose run --rm cli -m soc_assistant.eval.run \
  --split dev --limit 7 --provider openai_compat \
  --model deepseek-v4.1-flash --name pilot-dev-cloud
```

> Timeout Ollama default **300 detik** (`OLLAMA_TIMEOUT_SECONDS`); timeout cloud
> default **120 detik** (`LLM_TIMEOUT_SECONDS`). Jika muncul pesan timeout,
> naikkan nilainya di `.env` lalu ulangi perintah.

### 6.2 Evaluasi penuh pada split test

Jalankan setelah prompt final. **Dua konfigurasi** dijalankan agar Bab III punya
ablasi enrichment:

```bash
# (1) Run utama: enrichment ON
docker compose run --rm cli -m soc_assistant.eval.run \
  --split test \
  --provider openai_compat \
  --model deepseek-v4.1-flash \
  --prompt-version v1 \
  --enrichment on \
  --name full-test

# (2) Ablasi: enrichment OFF (split, model, prompt sama)
docker compose run --rm cli -m soc_assistant.eval.run \
  --split test \
  --provider openai_compat \
  --model deepseek-v4.1-flash \
  --prompt-version v1 \
  --enrichment off \
  --name full-test-noenrich
```

Ganti `--provider ollama --model qwen2.5:7b-instruct` bila memakai model lokal.
Satu run hanya boleh memakai satu provider; bandingkan provider sebagai run
terpisah dengan split/prompt yang sama.

> **Perkiraan waktu:** 110 grup test × 2 run × ~15–20 detik ≈ 60–75 menit
> dengan provider cloud. Untuk uji cepat, tambahkan `--limit 20` pada kedua
> perintah (sampel stratified per `attack_type`). Jangan mengutip angka
> `--limit` kecil sebagai hasil final.

### 6.3 Evaluasi ulang run yang sudah ada (tanpa inferensi baru)

Hanya berlaku jika sudah ada run di database:

```bash
docker compose run --rm cli -m soc_assistant.cli status      # lihat jumlah eval_runs
docker compose run --rm cli -m soc_assistant.eval.run --run-id 1
```

Artefak di `reports/`:

| File | Isi |
|---|---|
| `report_<name>.md` | Laporan ringkas run |
| `config_<name>.json` | Konfigurasi run |
| `confusion_<name>.png` | Confusion matrix severity |
| `errors_<name>.csv` | Daftar FP/FN |
| `metrics_runs.csv` | Akumulasi metrik semua run |
| `model_comparison.csv` | Perbandingan antar model |

### 6.4 Perbandingan 3 Model (opsional, untuk Bab III)

Perbandingan model hanya sah bila `split`, `prompt_version`, dan `enrichment`
sama. Karena itu semua run pembanding memakai **split test, prompt v1,
enrichment on**, dan hanya nama model/provider yang berbeda.

**Set model yang dipakai proyek ini** (semua lewat provider cloud
`openai_compat`, tanpa Ollama):

| Peran | Model | Kode | Catatan |
|---|---|---|---|
| Utama | Deepseek V4.1 Flash | `deepseek-v4.1-flash` | Model acuan, run `full-test` n=110 |
| Pembanding 1 | DataByte M1 | `databyte-m1` | Model in-house DataByte |
| Pembanding 2 | MiniMax M3 | `MiniMax-M3` | Vendor independen, kelas full (bukan Flash) |

Model lain di akun DataByte **tidak dipakai** dan alasannya:

- `muse-spark-1.2-contributor`, `muse-spark-1.3-contributor` — gagal memenuhi
  skema JSON: 3 percobaan habis, `valid_json=0`.
- `hy4-flash-free` — tier *free*, butuh retry; kapasitas tidak stabil sehingga
  tidak reproducible untuk angka final.
- `MiniMax-M3.1-Flash` — satu vendor dengan `MiniMax-M3` tetapi lebih lambat
  dan butuh retry; redundan.
- `mimo-v2.6-flash` — valid, tapi ~23,5 detik/grup (≈ 43 menit untuk 110 grup).
  Simpan sebagai cadangan bila ingin vendor ketiga.
- Model ber-ID slash (`anthropic/…`, `google/…`, `moonshotai/…`) — di luar kuota
  plan, ditolak `402 saldo tidak mencukupi`.

**Prasyarat:** `.env` sudah berisi `LLM_PROVIDER=openai_compat`,
`LLM_BASE_URL`, dan `LLM_API_KEY`. Cek daftar model yang benar-benar bisa
dipanggil:

```bash
set -a && source .env && set +a
curl -s -H "Authorization: Bearer $LLM_API_KEY" "$LLM_BASE_URL/models" \
  | python3 -c "import sys,json; print(*[m['id'] for m in json.load(sys.stdin)['data']], sep='\n')"
```

**Cara 1 — satu perintah (`execute.sh`), dari kondisi database kosong:**

```bash
./execute.sh --compare-models "openai_compat:databyte-m1,openai_compat:MiniMax-M3"
```

Perintah ini menjalankan semuanya: pipeline, baseline B0/B1/B2, run utama,
ablasi enrichment off, kedua run pembanding, uji prompt injection, pytest, lalu
`reports/REPORT_DATA.md`. Jangan menambahkan `--skip-enrich-off` bila Tabel B
(ablasi) masih dibutuhkan di laporan.

- Setiap entri menghasilkan run `cmp-<model>` (mis. `cmp-databyte-m1`).
- Hasil masuk `reports/model_comparison.csv` dan §4b `reports/REPORT_DATA.md`.
- Format entri `provider:model`, dipisah koma, boleh campur provider.

**Cara 2 — manual, saat database sudah berisi run utama** (jangan jalankan
pipeline ulang karena `ingest` akan menggandakan alert):

```bash
for spec in "databyte-m1" "MiniMax-M3"; do
  docker compose run --rm cli -m soc_assistant.eval.run \
    --split test --prompt-version v1 --enrichment on \
    --provider openai_compat --model "$spec" --name "cmp-$spec"
done

docker compose run --rm cli scripts/build_report_data.py \
  --dataset synthetic --main-run full-test --noenrich-run full-test-noenrich
```

**Waktu & biaya.** Dengan provider cloud: `databyte-m1` ≈ 7 detik/grup,
`MiniMax-M3` ≈ 8 detik/grup → 2 run × 110 grup ≈ **26–35 menit**. Billing
bersifat kuota (bukan saldo rupiah): `databyte-m1` 1,5 unit/panggilan,
`MiniMax-M3` 4 unit/panggilan. Untuk uji cepat pakai `--limit 20` dan **jangan**
mengutip angka `--limit` kecil sebagai hasil final.

> Bila memakai Ollama (tidak dipakai di proyek ini): model harus di-pull di
> host, `OLLAMA_URL` = `http://host.docker.internal:11434`, dan CPU bisa
> 60–120 detik/grup sehingga 3 model × 110 grup ≈ 6–11 jam.

**Tanpa mengganggu database utama.** Pakai `--db` agar pilot tidak menimpa
`data/soc.db`:

```bash
./execute.sh --db data/_pilot.db --limit 10 \
  --compare-models "openai_compat:databyte-m1"
```

> Perhatian: `build_report_data.py` memangkas `metrics_runs.csv` dan
> `model_comparison.csv` agar hanya memuat run yang ada di database yang dipakai.
> Bila memakai `--db` terpisah, jalankan langkah 6.7 dengan `--db` yang sama,
> atau artefak run utama akan hilang dari CSV.

### 6.5 Uji ketahanan prompt injection

```bash
docker compose run --rm cli -m soc_assistant.eval.injection
```

Provider/model default dari `.env`; bisa dioverride dengan
`--provider openai_compat --model deepseek-v4.1-flash`.

Kasus uji: `data/samples/injection_tests.json` (6 kasus). Setiap kasus ditriase
dua kali (dasar + tersisipi). Hasil ditulis ke `reports/injection_*.json` dan
`.csv`.

> Di CPU, 12 panggilan LLM (6 kasus × dasar + tersisipi) bisa memakan
> **puluhan menit sampai lebih dari satu jam**, tergantung kecepatan mesin dan
> apakah ada retry. Dengan provider cloud jauh lebih cepat. Progres dicetak per
> kasus (`[1/6] ...`). Jalankan di terminal terpisah dan biarkan sampai selesai.

### 6.6 Smoke test satu alert

```bash
docker compose run --rm cli scripts/smoke_test.py
```

### 6.7 Susun paket data laporan

Setelah semua evaluasi selesai, satukan angka menjadi satu dokumen:

```bash
docker compose run --rm cli scripts/build_report_data.py \
  --dataset synthetic \
  --main-run full-test \
  --noenrich-run full-test-noenrich
```

Gunakan `--dataset lab` bila memakai data lab nyata. Hasil:

- `reports/REPORT_DATA.md` — ringkasan semua metrik + daftar file + batasan
- `reports/labels_review.csv` — audit label semua grup
- `reports/dataset_distribution.csv` — distribusi dataset
- `reports/run_summary.csv` — ringkasan run on/off dalam satu tabel

Perintah ini **tidak** menulis narasi laporan; ia hanya menyiapkan data.

Cara membaca `reports/REPORT_DATA.md`:

| Bagian | Isi | Dipakai untuk |
|---|---|---|
| §1 Ringkasan eksekutif | LLM on/off + baseline dalam satu tabel | Tabel perbandingan Bab III |
| §2 Dataset | Jumlah alert/grup/label + distribusi | Bab II (dataset) |
| §3 Metrik T1–T4 | Semua metrik + per kelas severity | Bab III (hasil) |
| §4 Ablasi enrichment | On vs off | Bab III/IV (pembahasan) |
| §5 Prompt injection | Success rate + detail kasus | Bab IV (ketahanan) |
| §6 FP/FN | Daftar kasus T1 | Bab IV (analisis kesalahan) |
| §7 Daftar file | Status setiap artefak | Lampiran |
| §8 Reproduksi | Perintah untuk mengulang | Lampiran |
| §9 Batasan | Hal yang wajib ditulis jujur | Bab IV (validitas) |

> Jika §6 kosong, bukan berarti tidak ada kesalahan sama sekali. Periksa
> `severity_mismatches_*.csv`, `category_mismatches_*.csv`, dan
> `verdict_mismatches_*.csv`; ketiganya memuat kesalahan non-T1 untuk analisis
> kualitatif.

---

## Langkah 7 — Backend API

API **sudah berjalan otomatis** sebagai kontainer `soclab-api` setelah
`docker compose up -d --build` (Langkah 2). Tidak ada yang perlu dijalankan
manual.

Buka:
- Swagger UI: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/health>

Endpoint utama: `/groups`, `/groups/{id}`, `/groups/{id}/triage`,
`/triage/batch`, `/feedback`, `/eval/runs`, `/ingest`, `/stats`.

Cek status dan log:

```bash
docker compose ps api
docker compose logs --tail 30 api
```

Ingin memuat ulang setelah mengubah kode? `docker compose restart api`.

---

## Langkah 8 — Dashboard Streamlit

Dashboard **sudah berjalan otomatis** sebagai kontainer `soclab-dashboard`.

Buka <http://localhost:8501>. Empat tab: **Ringkasan**, **Grup & Triase**,
**Evaluasi**, **Replay / Ingest**.

Cek status dan log:

```bash
docker compose ps dashboard
docker compose logs --tail 30 dashboard
```

Dashboard membaca `data/soc.db` yang sama dengan API dan CLI, jadi hasil
`pipeline`/`triage` langsung terlihat tanpa restart. Setelah mengubah kode
dashboard: `docker compose restart dashboard`.

---

## Langkah 9 — Jalankan Test

```bash
docker compose run --rm cli -m pytest -q
```

Semua test memakai database sementara (`tmp_path`); `data/soc.db` tidak tersentuh.
Folder `tests/` dan `pyproject.toml` di-mount read-only ke container `cli`, jadi
test yang dijalankan selalu sama dengan yang ada di repo. API/dashboard yang
sedang berjalan tidak terganggu.

---

## Langkah 10 — Matikan Lab, API, dan Dashboard

Tidak ada data yang hilang — semua hasil triase tersimpan di `data/soc.db`.

### 10.1 Hentikan seluruh stack (cara utama)

```bash
docker compose down
```

Satu perintah ini menghentikan **lab + API + dashboard** sekaligus. Container
dihapus, tetapi `data/`, `reports/`, dan image tetap ada.

### 10.2 Hentikan sementara (container tetap ada)

```bash
docker compose stop
```

Nyalakan lagi tanpa build: `docker compose start`.

### 10.3 Hapus total termasuk volume

```bash
docker compose down -v
```

### 10.4 Hentikan atau nyalakan layanan tertentu

```bash
docker compose stop api dashboard     # hentikan API & dashboard saja
docker compose start api dashboard    # nyalakan lagi
docker compose restart api            # muat ulang setelah edit kode
```

---

## Alternatif: Dataset Sintetis (tanpa menjalankan lab serangan)

Bila Anda tidak ingin menjalankan skenario serangan (Langkah 3), pakai dataset
sintetis: **549 alert → 160 grup → 110 grup test**. Dataset ini **bukan
serangan nyata** — lihat `LAB_SETUP.md` §7. Aplikasi tetap berjalan lewat
Docker Compose seperti biasa.

Cara tercepat:

```bash
./execute.sh --dataset synthetic
```

Perintah manual yang setara:

```bash
# 1) Cadangkan data lama (WAJIB: generator menimpa attack_log + samples)
mkdir -p data/backup
cp -p data/raw/attack_log.jsonl data/backup/attack_log.$(date -u +%Y%m%dT%H%M%SZ).jsonl
cp -p data/raw/eve.json data/backup/eve.$(date -u +%Y%m%dT%H%M%SZ).json 2>/dev/null || true

# 2) Buat ulang dataset sintetis (549 alert, 160 run)
docker compose run --rm cli scripts/generate_synthetic_data.py

# 3) Bangun database dari dataset sintetis
rm -f data/soc.db data/soc.db-wal data/soc.db-shm
docker compose run --rm cli -m soc_assistant.cli pipeline \
  --eve data/raw/eve_synthetic.json \
  --attack-log data/raw/attack_log.jsonl

# 4) Verifikasi label (harus 160 label, 0 needs_review)
docker compose run --rm cli -m soc_assistant.cli status

# 5) Baseline
docker compose run --rm cli -m soc_assistant.eval.baselines --split test

# 6) Evaluasi penuh: enrichment on lalu off
docker compose run --rm cli -m soc_assistant.eval.run \
  --split test --enrichment on --name full-test
docker compose run --rm cli -m soc_assistant.eval.run \
  --split test --enrichment off --name full-test-noenrich

# 7) Uji prompt injection
docker compose run --rm cli -m soc_assistant.eval.injection

# 8) Test suite
docker compose run --rm cli -m pytest -q

# 9) Paket data laporan
docker compose run --rm cli scripts/build_report_data.py \
  --dataset synthetic --main-run full-test --noenrich-run full-test-noenrich
```

Hasil akhirnya sama dengan `./execute.sh`: `reports/REPORT_DATA.md` beserta
seluruh artefak pendukung.

---

## Referensi Perintah CLI

Semua perintah dijalankan dari root repo. Perintah aplikasi memakai service
`cli` di dalam image, jadi tidak perlu Python/venv di host:

```bash
docker compose run --rm cli -m soc_assistant.cli <subcommand>
docker compose run --rm cli -m soc_assistant.eval.<modul>
docker compose run --rm cli scripts/<skrip>.py
```

| Perintah | Fungsi |
|---|---|
| `docker compose run --rm cli -m soc_assistant.cli init-db` | Buat/migrasi skema database |
| `docker compose run --rm cli -m soc_assistant.cli ingest <file>` | Ingest EVE JSON/JSONL (idempotent) |
| `docker compose run --rm cli -m soc_assistant.cli group [--window 60]` | Hitung grup alert |
| `docker compose run --rm cli -m soc_assistant.cli label --attack-log <file>` | Label otomatis dari log serangan |
| `docker compose run --rm cli -m soc_assistant.cli split [--dev-ratio 0.3] [--seed 42]` | Split dev/test stratified |
| `docker compose run --rm cli -m soc_assistant.cli triage [--split dev] [--limit N] [--provider openai_compat]` | Triase LLM lewat CLI |
| `docker compose run --rm cli -m soc_assistant.cli status` | Ringkasan isi database |
| `docker compose run --rm cli -m soc_assistant.cli pipeline --eve <f> --attack-log <f>` | ingest→group→label→split |
| `docker compose run --rm cli -m soc_assistant.eval.baselines --split test` | Baseline rule-based |
| `docker compose run --rm cli -m soc_assistant.eval.run --split dev --limit 7 --name pilot` | Evaluasi LLM (provider dari `.env`) |
| `docker compose run --rm cli -m soc_assistant.eval.run --provider openai_compat --model deepseek-v4.1-flash ...` | Evaluasi dengan provider cloud |
| `docker compose run --rm cli -m soc_assistant.eval.injection` | Uji ketahanan prompt injection |
| `docker compose run --rm cli scripts/smoke_test.py` | Triase satu alert contoh |
| `docker compose run --rm cli scripts/generate_synthetic_data.py` | Buat ulang dataset sintetis (menimpa `attack_log` + `samples`) |
| `docker compose run --rm cli scripts/build_report_data.py --dataset synthetic` | Susun `reports/REPORT_DATA.md` + CSV audit |
| `docker compose run --rm cli -m pytest -q` | Jalankan seluruh test |
| `./execute.sh` | Jalankan seluruh pipeline end-to-end (lihat bagian Jalur Cepat) |

Perintah lab & layanan (bukan perintah Python):

| Perintah | Fungsi |
|---|---|
| `docker compose up -d --build` | Nyalakan seluruh stack (lab + API + dashboard) |
| `docker compose ps` | Status kontainer (termasuk health API/dashboard) |
| `docker compose logs -f api` / `... dashboard` | Lihat log API / dashboard |
| `docker compose restart api dashboard` | Muat ulang kode setelah edit `src/` atau `dashboard/` |
| `docker compose down` | Matikan seluruh stack |
| `... exec -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/setup_dvwa.sh` | Siapkan database DVWA |
| `... exec -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/<skenario>.sh` | Jalankan serangan |
| `docker compose run --rm cli -m soc_assistant.cli <subcommand>` | Jalankan CLI di dalam image (tanpa venv) |

Perintah API/dashboard di atas berlaku untuk mode **Docker** (satu-satunya mode
yang didokumentasikan). Jika port 8000/8501 bentrok dengan proses lama, lihat
Troubleshooting → *Port 8000 / 8501 sudah dipakai*.

---

## Troubleshooting

**`ModuleNotFoundError: No module named 'soc_assistant'`**
Berarti perintah dijalankan dengan `python3`/`pytest` **di host**, bukan lewat
Docker. README ini tidak memakai Python host. Jalankan lewat service `cli`:

```bash
docker compose run --rm cli -m soc_assistant.cli --help
docker compose run --rm cli -c "import soc_assistant; print('import OK')"
```

Bila muncul `Image soc-assistant:local ... not found`, build dulu image-nya:

```bash
docker compose build
```

**`address already in use` / `Port 8501 is already in use`**
Ada proses lokal lama (mis. `uvicorn`/`streamlit` yang dijalankan manual
sebelumnya) yang masih memegang port, sehingga container tidak bisa bind.
Hentikan proses itu, lalu nyalakan ulang container:

```bash
lsof -t -i tcp:8000 -i tcp:8501 -sTCP:LISTEN | xargs kill 2>/dev/null
docker compose up -d api dashboard
```

Cek port sudah dipakai container (bukan proses lain):

```bash
docker compose ps api dashboard
lsof -nP -iTCP:8000 -iTCP:8501 -sTCP:LISTEN
```

**Warning `requested image's platform (linux/amd64) does not match the detected host platform (linux/arm64/v8)`**
Bukan error, hanya informasi. Image `vulnerables/web-dvwa` **hanya** tersedia
untuk `linux/amd64`, sedangkan Mac Apple Silicon adalah `arm64`; Docker
menjalankannya lewat emulasi (Rosetta/qemu). Kontainer tetap `Started` dan DVWA
tetap berfungsi, hanya sedikit lebih lambat.

Warning ini sudah dihilangkan dengan menuliskan `platform: linux/amd64` pada
service `dvwa` di `lab/docker-compose.yml`. Bila muncul lagi, berarti baris itu
hilang/tertimpa — kembalikan lalu jalankan ulang:

```bash
docker compose up -d
```

**DVWA tidak bisa dibuka di `http://127.0.0.1:8080` (HTTP 000)**
Cek dulu apakah DVWA sehat dari dalam lab:

```bash
docker compose exec -T attacker \
  curl -s -o /dev/null -w "DVWA internal: %{http_code}\n" http://172.28.0.20/
```

- **Internal 200/302, host 000** → jembatan `soclab-dvwa-entry` mati. Nyalakan:

  ```bash
  docker compose up -d dvwa-entry
  docker compose logs --tail 20 dvwa-entry
  ```

- **Keduanya 000** → DVWA masih booting (image amd64 dijalankan lewat emulasi,
  bisa 30–60 detik). Tunggu lalu ulangi, atau lihat
  `docker compose logs --tail 30 dvwa`.

Catatan: port 8080 **tidak** di-publish langsung dari kontainer `dvwa` karena
network `soclab` bersifat `internal: true`. Akses host selalu lewat sidecar
`dvwa-entry` (socat).

**`docker: command not found` / `Cannot connect to the Docker daemon`**
Docker Desktop/Colima belum berjalan. Buka Docker Desktop (atau
`colima start`), tunggu hingga status "running", lalu ulangi
`docker compose ...`. Seluruh stack — termasuk CLI dan test — berjalan di dalam
container, jadi Docker wajib tersedia.

**Perubahan kode tidak muncul di API/dashboard Docker**
Kode di-mount read-only dari host, tetapi prosesnya tidak auto-reload. Muat
ulang container:

```bash
docker compose restart api dashboard
```

Setelah mengubah `requirements.txt` atau `docker/soc.Dockerfile`, build ulang:

```bash
docker compose up -d --build
```

**Ollama tidak terjangkau / model tidak ada**

```bash
ollama serve
ollama pull qwen2.5:7b-instruct
```

> **Mode Docker:** `localhost` di dalam container menunjuk container itu sendiri,
> bukan laptop Anda. Bila memakai provider `ollama`, ubah `.env` menjadi:
>
> ```bash
> OLLAMA_URL=http://host.docker.internal:11434
> ```
>
> lalu `docker compose up -d api dashboard` (atau `docker compose restart api dashboard`).

**`Timeout reaching Ollama` saat triase/evaluasi**
Inferensi CPU bisa lebih lambat dari timeout. Naikkan batas waktu di `.env`:

```bash
# .env
OLLAMA_TIMEOUT_SECONDS=600
```

Panggilan pertama setelah model di-unload juga lebih lambat (model dimuat ulang).

**Provider cloud: `LLM_API_KEY belum diset`**
Isi `LLM_API_KEY` di `.env`, lalu muat ulang API/dashboard
(`docker compose up -d api dashboard`). Cek:

```bash
docker compose run --rm cli -c "
from soc_assistant.llm.factory import create_client, provider_label
print(provider_label(), create_client().check_health())
"
```

**Provider cloud: HTTP 401 / `invalid_api_key`**
Kunci salah, terpotong, atau kedaluwarsa. Salin ulang kunci **lengkap** dari
dashboard provider ke `.env` (jangan ke kode/README). Pastikan juga
`LLM_BASE_URL` memuat `/v1`.

**Provider cloud: HTTP 429 (rate limit)**
Klien otomatis retry dengan backoff (menghormati `Retry-After`). Bila tetap
gagal, kurangi `--limit`, beri jeda, atau naikkan kuota di provider.

**Log `response_format` ditolak**
Provider tidak mendukung JSON mode. Klien otomatis fallback ke prompt-only
dengan skema JSON di system prompt; ini bukan error fatal. Hasil tetap
divalidasi Pydantic.

**Model cloud tidak ditemukan**
Cek ID model persis:

```bash
set -a; source .env; set +a
curl -s "$LLM_BASE_URL/models" -H "Authorization: Bearer $LLM_API_KEY"
```

Gunakan ID dari respons tersebut untuk `LLM_MODEL`.


**`data/raw/eve.json` tidak muncul setelah lab menyala**
Tunggu beberapa detik lalu cek log:
`docker compose logs --tail 50 suricata`.

**Serangan berjalan tapi `eve.json` berisi 0 alert**
Pastikan rule terbaru sudah dimuat (restart Suricata), lalu ulangi skenario:

```bash
docker compose restart suricata
```

Rule lab memakai sumber `any`, bukan `$EXTERNAL_NET`, karena penyerang berada di
dalam `HOME_NET`. Cek juga log pemuatan rule:
`docker compose logs --tail 30 suricata | grep -i "rules"`.

**DVWA selalu mengalihkan ke `setup.php` / login gagal**
Database DVWA belum dibuat. Jalankan Langkah 2.3:

```bash
docker compose exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/setup_dvwa.sh
```

**`exec: ... permission denied` saat menjalankan skrip lab**
File skrip kehilangan bit executable:

```bash
chmod +x lab/scripts/*.sh
```

**Port 8000 / 8501 sudah dipakai**
Biasanya ada proses lokal lama yang masih menahan port, sehingga container tidak
bisa bind. Hentikan proses itu lalu nyalakan ulang container:

```bash
lsof -t -i tcp:8000 -i tcp:8501 -sTCP:LISTEN | xargs kill 2>/dev/null
docker compose up -d api dashboard
```

Bila Anda memang perlu port lain, ubah mapping di `docker-compose.yml`
(bagian `ports:` service `api`/`dashboard`), lalu:

```bash
docker compose up -d api dashboard
```

**Grup terlalu sedikit / terlalu banyak**
Atur `--window` (default 60 detik) saat `group`, atau beri jeda >60 detik antar
pengulangan skenario.

---

## Struktur Proyek

```
.
├── docker-compose.yml      # Seluruh stack: lab (include) + api + dashboard + cli
├── execute.sh              # Satu perintah: data -> baseline -> eval -> laporan
├── docker/soc.Dockerfile   # Image aplikasi (FastAPI, Streamlit, CLI)
├── pyproject.toml          # Paket editable + konfigurasi pytest
├── .env.example            # Konfigurasi provider, model, DB, window, dsb.
├── config/assets.yaml      # Inventaris aset untuk enrichment
├── data/
│   ├── soc.db              # Database SQLite (jangan di-commit)
│   ├── backup/             # Cadangan otomatis sebelum reset
│   ├── raw/                # eve.json / eve_synthetic.json / attack_log.jsonl
│   └── samples/            # Sampel demo + injection_tests.json
├── prompts/                # System + user prompt v1
├── src/soc_assistant/      # normalize, ingest, grouping, enrich, llm,
│                           # triage, eval, db, api, cli, labeling
├── dashboard/app.py        # Streamlit dashboard
├── lab/                    # compose lab, suricata, scripts (termasuk
│                           # setup_dvwa.sh), wordlists
├── scripts/                # execute helpers: smoke_test, generate_synthetic,
│                           # build_report_data
├── tests/                  # unit + integrasi (mock httpx, tanpa API nyata)
├── reports/                # Artefak evaluasi + REPORT_DATA.md
└── PLAN.md · ARCHITECTURE.md · DATABASE.md · LLM_SPEC.md
    LAB_SETUP.md · EVALUATION.md · REPORT_AND_DEMO.md · REVIEW.md
```

---

## Catatan Penting

- Provider LLM dikonfigurasi lewat `.env`: `ollama` (lokal) atau
  `openai_compat` (cloud OpenAI-compatible). API key hanya di `.env`.
- **Label ground truth** dibuat otomatis dari `attack_log.jsonl` dengan
  pencocokan run terdekat (jarak → irisan interval → waktu mulai). Signature
  alert tidak menentukan label. Grup dengan catatan `needs_review` wajib
  diperiksa manusia sebelum angka test dikutip.
- Evaluasi kuantitatif final memakai **split test** (bukan dev). Split dibekukan
  setelah `pipeline` pertama; jangan menjalankan ulang dengan `--force-split`
  setelah evaluasi, karena akan mengubah komposisi test.
- `reports/REPORT_DATA.md` adalah titik masuk untuk menulis Bab III/IV. Angka
  wajib diambil dari file itu/CSV pendukung, bukan dari ingatan.
- Konfigurasi lewat `.env` / `config.py`, tidak di-hardcode.
- Deterministik bila didukung: `temperature=0`, `seed=42` (Ollama). Provider
  cloud yang tidak mendukung `seed` mengandalkan `temperature=0`.
- Keluaran LLM divalidasi Pydantic; jika invalid retry maksimal 2× (total 3
  percobaan), lalu dicatat `valid_json=0` beserta respons mentah.
- `eval_runs.config_json` menyimpan provider, base URL (tanpa API key), model,
  dan versi prompt.
- Payload alert adalah **data tidak tepercaya** (bisa berisi prompt injection);
  prompt menandainya sebagai data, bukan instruksi.
- Data yang dikirim ke provider cloud hanya data lab sintetis.
- Semua serangan hanya di dalam lab Docker lokal (`172.28.0.0/24`).
- `data/soc.db`, `.env`, dan `.venv/` (bila ada) tidak di-commit.
- Satu perintah `docker compose up -d --build` menjalankan lab + API +
  dashboard. Lab tetap `internal: true`; API/dashboard ada di network `default`
  (perlu internet untuk provider cloud) dan hanya bind ke `127.0.0.1`.
- `docker compose run --rm cli ...` menjalankan CLI di image yang sama, tanpa
  perlu venv; menulis ke `data/soc.db` dan `reports/` yang sama.
