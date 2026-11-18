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
> **Semua perintah di README ini memakai Docker Compose.** Tidak perlu install
> Python, virtualenv, atau paket apa pun di host — image `soc-assistant:local`
> sudah memuat FastAPI, Streamlit, CLI, dan dependensi evaluasi.
> Lab + API + dashboard dinyalakan dengan satu perintah
> `docker compose up -d --build` (Langkah 2), dan perintah CLI dijalankan lewat
> `docker compose run --rm cli ...`.

---

## Ringkasan Urutan

| Langkah | Yang dilakukan |
|---|---|
| 0 | Siapkan `.env`, build image Docker, pilih provider LLM (Ollama/cloud) |
| 1 | Reset dataset (disarankan) agar mulai bersih |
| 2 | Nyalakan seluruh stack: lab + API + dashboard (satu `docker compose up`) |
| 3 | Jalankan skenario serangan **berurutan** |
| 4 | Bangun dataset: ingest → grouping → label → split |
| 5 | Jalankan baseline (tanpa LLM) |
| 6 | Jalankan triase & evaluasi LLM |
| 7 | Backend API (sudah otomatis di Docker) |
| 8 | Dashboard (sudah otomatis di Docker) |
| 9 | Jalankan test |
| 10 | Matikan seluruh stack |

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
LLM_MODEL=deepseek/deepseek-v4.1-flash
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

Contoh model di `ai.databyte.co.id`: `deepseek/deepseek-v4.1-flash`, `GPT-6 Astra`,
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
  --model deepseek/deepseek-v4.1-flash --name pilot-dev-cloud
```

> Timeout Ollama default **300 detik** (`OLLAMA_TIMEOUT_SECONDS`); timeout cloud
> default **120 detik** (`LLM_TIMEOUT_SECONDS`). Jika muncul pesan timeout,
> naikkan nilainya di `.env` lalu ulangi perintah.

### 6.2 Evaluasi penuh pada split test

Jalankan setelah prompt final:

```bash
docker compose run --rm cli -m soc_assistant.eval.run \
  --split test \
  --provider openai_compat \
  --model deepseek/deepseek-v4.1-flash \
  --prompt-version v1 \
  --enrichment on \
  --name full-test
```

Ganti `--provider ollama --model qwen2.5:7b-instruct` bila memakai model lokal.
Satu run hanya boleh memakai satu provider; bandingkan provider sebagai run
terpisah dengan split/prompt yang sama.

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

### 6.4 Uji ketahanan prompt injection

```bash
docker compose run --rm cli -m soc_assistant.eval.injection
```

Provider/model default dari `.env`; bisa dioverride dengan
`--provider openai_compat --model deepseek/deepseek-v4.1-flash`.

Kasus uji: `data/samples/injection_tests.json` (6 kasus). Setiap kasus ditriase
dua kali (dasar + tersisipi). Hasil ditulis ke `reports/injection_*.json` dan
`.csv`.

> Di CPU, 12 panggilan LLM (6 kasus × dasar + tersisipi) bisa memakan
> **puluhan menit sampai lebih dari satu jam**, tergantung kecepatan mesin dan
> apakah ada retry. Dengan provider cloud jauh lebih cepat. Progres dicetak per
> kasus (`[1/6] ...`). Jalankan di terminal terpisah dan biarkan sampai selesai.

### 6.5 Smoke test satu alert

```bash
docker compose run --rm cli scripts/smoke_test.py
```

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
sintetis yang sudah disiapkan. Dataset ini **bukan serangan nyata** — lihat
`LAB_SETUP.md` §7. Aplikasi tetap berjalan lewat Docker Compose seperti biasa.

```bash
# 1) Buat ulang dataset sintetis
docker compose run --rm cli scripts/generate_synthetic_data.py
#    PERHATIAN: langkah ini menimpa data/raw/attack_log.jsonl dan data/samples/*.
#    Cadangkan dulu bila sudah punya log lab asli:
#    cp data/raw/attack_log.jsonl data/raw/attack_log.asli.jsonl

# 2) Bangun database dari dataset sintetis
docker compose run --rm cli -m soc_assistant.cli pipeline \
  --eve data/raw/eve_synthetic.json \
  --attack-log data/raw/attack_log.jsonl

# 3) Cek isi database
docker compose run --rm cli -m soc_assistant.cli status

# 4) Baseline
docker compose run --rm cli -m soc_assistant.eval.baselines --split test

# 5) Pilot evaluasi LLM (7 grup beragam)
docker compose run --rm cli -m soc_assistant.eval.run \
  --split dev --limit 7 --name pilot-dev-diverse
```

Hasil yang sudah terverifikasi pada dataset sintetis ada di `reports/`
(`baselines_test.csv`, `report_pilot-dev-diverse.md`, confusion PNG, errors CSV).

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
| `docker compose run --rm cli -m soc_assistant.eval.run --provider openai_compat --model deepseek/deepseek-v4.1-flash ...` | Evaluasi dengan provider cloud |
| `docker compose run --rm cli -m soc_assistant.eval.injection` | Uji ketahanan prompt injection |
| `docker compose run --rm cli scripts/smoke_test.py` | Triase satu alert contoh |
| `docker compose run --rm cli -m pytest -q` | Jalankan seluruh test |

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
├── docker/soc.Dockerfile   # Image aplikasi (FastAPI, Streamlit, CLI)
├── pyproject.toml          # Paket editable + konfigurasi pytest
├── .env.example            # Konfigurasi provider, model, DB, window, dsb.
├── config/assets.yaml      # Inventaris aset untuk enrichment
├── data/
│   ├── soc.db              # Database SQLite (jangan di-commit)
│   ├── raw/                # eve.json / eve_synthetic.json / attack_log.jsonl
│   └── samples/            # Sampel demo + injection_tests.json
├── prompts/                # System + user prompt v1
├── src/soc_assistant/      # normalize, ingest, grouping, enrich, llm,
│                           # triage, eval, db, api, cli
├── dashboard/app.py        # Streamlit dashboard
├── lab/                    # compose lab, suricata, scripts (termasuk
│                           # setup_dvwa.sh), wordlists
├── scripts/                # smoke_test.py, generate_synthetic_data.py
├── tests/                  # unit + integrasi (mock httpx, tanpa API nyata)
├── reports/                # Artefak evaluasi
└── PLAN.md · ARCHITECTURE.md · DATABASE.md · LLM_SPEC.md
    LAB_SETUP.md · EVALUATION.md · REPORT_AND_DEMO.md · REVIEW.md
```

---

## Catatan Penting

- Provider LLM dikonfigurasi lewat `.env`: `ollama` (lokal) atau
  `openai_compat` (cloud OpenAI-compatible). API key hanya di `.env`.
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
