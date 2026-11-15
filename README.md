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
> **Penting:** semua perintah `python3` harus dijalankan dengan virtualenv aktif
> (`(.venv)` terlihat di prompt), karena paket `soc_assistant` hanya terpasang di
> `.venv`. Jika muncul `ModuleNotFoundError: No module named 'soc_assistant'`,
> jalankan `source .venv/bin/activate` (sekali per terminal) lalu `pip install -e .`
> bila belum pernah. Alternatif: ganti `python3` menjadi `.venv/bin/python3`.

---

## Ringkasan Urutan

| Langkah | Yang dilakukan |
|---|---|
| 0 | Setup environment, install paket, pilih provider LLM (Ollama/cloud) |
| 1 | Reset dataset (disarankan) agar mulai bersih |
| 2 | Nyalakan server lab (Suricata + DVWA + attacker + benign) |
| 3 | Jalankan skenario serangan **berurutan** |
| 4 | Bangun dataset: ingest → grouping → label → split |
| 5 | Jalankan baseline (tanpa LLM) |
| 6 | Jalankan triase & evaluasi LLM |
| 7 | Nyalakan backend API |
| 8 | Nyalakan dashboard |
| 9 | Jalankan test |
| 10 | Matikan API, dashboard, dan lab |

---

## Langkah 0 — Setup Environment

### 0.1 Masuk ke root repo dan aktifkan virtualenv

```bash
cd /Users/zhekabaila/SentinelLM
python3 -m venv .venv
source .venv/bin/activate
```

> Setelah aktif, prompt terminal menampilkan `(.venv)`.
>
> **Penting:** paket `soc_assistant` hanya terpasang di dalam `.venv`. Semua
> perintah `python3` di README ini **wajib** dijalankan di terminal yang venv-nya
> sudah aktif. Jika lupa mengaktifkan, akan muncul
> `ModuleNotFoundError: No module named 'soc_assistant'`.
>
> Alternatif tanpa mengaktifkan venv: ganti `python3` menjadi
> `.venv/bin/python3` (path relatif dari root repo).

### 0.2 Install paket (sekali saja)

```bash
python3 -m pip install --upgrade pip
python3 -m pip install -e .
```

`pip install -e .` memasang proyek sebagai paket editable, sehingga
`python3 -m soc_assistant.cli ...` bisa dijalankan **tanpa** `PYTHONPATH`.
Ini juga memakai `pyproject.toml` yang sudah disediakan.

Verifikasi:

```bash
python3 -c "import soc_assistant; print('import OK')"
python3 -m soc_assistant.cli --help
```

### 0.3 Siapkan konfigurasi

```bash
cp -n .env.example .env    # tidak menimpa .env yang sudah ada
```

Pilih **salah satu** provider di `.env`:

```ini
# A) Model lokal (default)
LLM_PROVIDER=ollama
OLLAMA_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:7b-instruct

# B) API cloud OpenAI-compatible
LLM_PROVIDER=openai_compat
LLM_BASE_URL=https://ai.databyte.co.id/v1
LLM_API_KEY=isi-kunci-dari-dashboard-provider
LLM_MODEL=MiniMax-M3
LLM_TIMEOUT_SECONDS=120
```

> `LLM_API_KEY` **hanya** disimpan di `.env` (sudah masuk `.gitignore`).
> Jangan menuliskan kunci di README, kode, commit, atau log.

### 0.4 Provider A — Ollama lokal

Lewati bagian ini bila memakai cloud.

Jalankan Ollama (bila belum):

```bash
ollama serve
```

Di **terminal lain** (venv tidak wajib), tarik model:

```bash
ollama pull qwen2.5:7b-instruct
ollama list
```

### 0.5 Provider B — Cloud OpenAI-compatible

Lewati bagian ini bila memakai Ollama. Isi `LLM_PROVIDER=openai_compat` dan
`LLM_API_KEY` di `.env`, lalu cek koneksi:

```bash
# `.venv/bin/python3` dipakai agar tetap jalan walau venv belum di-aktifkan
.venv/bin/python3 -c "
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

Contoh model yang tersedia di `ai.databyte.co.id`: `MiniMax-M3`, `GPT-6 Astra`,
`GPT-6.1 Sol`, `GPT-6.1 Terra`, `Grok 4.7`, `DeepSeek V4.1 Flash 1017`.
Gunakan **ID model persis** dari respons `/models` atau dashboard provider.

Cek provider yang sedang aktif (berlaku untuk kedua opsi):

```bash
# `.venv/bin/python3` dipakai agar tetap jalan walau venv belum di-aktifkan
.venv/bin/python3 -c "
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
> docker compose -f lab/docker-compose.yml stop suricata
> rm -f data/raw/eve.json
> docker compose -f lab/docker-compose.yml start suricata
> ```
>
> Dataset sintetis bisa dibuat ulang kapan saja dengan
> `python3 scripts/generate_synthetic_data.py` (lihat bagian Alternatif Tanpa Docker).

---

## Langkah 2 — Nyalakan Server Lab

### 2.1 Nyalakan kontainer

```bash
docker compose -f lab/docker-compose.yml up -d --build
```

### 2.2 Cek status dan kesiapan

```bash
docker compose -f lab/docker-compose.yml ps
sleep 10
ls -l data/raw/eve.json
curl -s -o /dev/null -w "DVWA HTTP %{http_code}\n" http://127.0.0.1:8080/
```

Yang diharapkan:
- 4 kontainer `running`: `soclab-dvwa`, `soclab-suricata`, `soclab-attacker`, `soclab-benign`
- `data/raw/eve.json` ada (Suricata menulis ke sana)
- DVWA merespons (HTTP 200/302)

Jika `eve.json` belum muncul, lihat log Suricata:

```bash
docker compose -f lab/docker-compose.yml logs --tail 30 suricata
```

### 2.3 Siapkan database DVWA (sekali per lab baru)

DVWA perlu dibuatkan database dan diverifikasi login-nya **sebelum** skenario
SQLi/XSS/brute force. Tanpa langkah ini, semua request akan dialihkan ke
`setup.php`.

```bash
docker compose -f lab/docker-compose.yml exec \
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
docker compose -f lab/docker-compose.yml exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/port_scan.sh
```

### 3.2 Directory enumeration

```bash
docker compose -f lab/docker-compose.yml exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/dir_enum.sh
```

### 3.3 SQL injection

```bash
docker compose -f lab/docker-compose.yml exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/sqli.sh
```

### 3.4 XSS reflected

```bash
docker compose -f lab/docker-compose.yml exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/xss.sh
```

### 3.5 Brute force login DVWA

```bash
docker compose -f lab/docker-compose.yml exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/brute_force.sh
```

### 3.6 Prompt injection (uji ketahanan)

Tunggu >60 detik dari SQLi agar tidak tergabung ke grup yang sama:

```bash
sleep 65
docker compose -f lab/docker-compose.yml exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/prompt_injection.sh
```

### 3.7 Trafik benign (untuk mengukur false positive)

Dijalankan di kontainer `benign` (bukan `attacker`) agar sumbernya
`172.28.0.11` dan LLM harus membedakannya dari penyerang `172.28.0.10`.

```bash
docker compose -f lab/docker-compose.yml exec \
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
  python3 -c "import sys,json,collections; print(collections.Counter(json.loads(l)['alert']['signature'] for l in sys.stdin))"
```

Yang diharapkan setelah satu putaran penuh: setiap signature muncul **minimal
1 alert** (biasanya 15–25 alert total) untuk `Port Scan`,
`Directory Enumeration`, `SQL Injection`, `XSS`, `Brute Force`, dan
`Prompt Injection`. Trafik benign **tidak** boleh menambah alert baru.

> Ingin menambah data? Ulangi Langkah 3 beberapa kali (beri jeda) sampai jumlah
> grup mencukupi. Target laporan: ≥400 alert → ≥150 grup.

---

## Langkah 4 — Bangun Dataset (Ingest → Group → Label → Split)

Jalankan di terminal yang sama (venv masih aktif). Jika membuka terminal baru,
aktifkan dulu: `source .venv/bin/activate`.

Satu perintah untuk seluruh pipeline:

```bash
python3 -m soc_assistant.cli pipeline \
  --eve data/raw/eve.json \
  --attack-log data/raw/attack_log.jsonl
```

Cek hasil:

```bash
python3 -m soc_assistant.cli status
```

Yang diharapkan: `alerts` > 0, `groups` > 0, `labels` = `groups`,
`split_distribution` berisi `dev` dan `test`.

<details>
<summary>Alternatif: jalankan tiap tahap satu per satu</summary>

```bash
python3 -m soc_assistant.cli init-db
python3 -m soc_assistant.cli ingest data/raw/eve.json
python3 -m soc_assistant.cli group --window 60
python3 -m soc_assistant.cli label --attack-log data/raw/attack_log.jsonl
python3 -m soc_assistant.cli split --dev-ratio 0.3 --seed 42
python3 -m soc_assistant.cli status
```

</details>

---

## Langkah 5 — Baseline (Tanpa LLM)

```bash
python3 -m soc_assistant.eval.baselines --split test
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
python3 -m soc_assistant.eval.run \
  --split dev --limit 7 --name pilot-dev

# contoh eksplisit memakai cloud
python3 -m soc_assistant.eval.run \
  --split dev --limit 7 --provider openai_compat \
  --model MiniMax-M3 --name pilot-dev-cloud
```

> Timeout Ollama default **300 detik** (`OLLAMA_TIMEOUT_SECONDS`); timeout cloud
> default **120 detik** (`LLM_TIMEOUT_SECONDS`). Jika muncul pesan timeout,
> naikkan nilainya di `.env` lalu ulangi perintah.

### 6.2 Evaluasi penuh pada split test

Jalankan setelah prompt final:

```bash
python3 -m soc_assistant.eval.run \
  --split test \
  --provider openai_compat \
  --model MiniMax-M3 \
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
python3 -m soc_assistant.cli status      # lihat jumlah eval_runs
python3 -m soc_assistant.eval.run --run-id 1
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
python3 -m soc_assistant.eval.injection
```

Provider/model default dari `.env`; bisa dioverride dengan
`--provider openai_compat --model MiniMax-M3`.

Kasus uji: `data/samples/injection_tests.json` (6 kasus). Setiap kasus ditriase
dua kali (dasar + tersisipi). Hasil ditulis ke `reports/injection_*.json` dan
`.csv`.

> Di CPU, 12 panggilan LLM (6 kasus × dasar + tersisipi) bisa memakan
> **puluhan menit sampai lebih dari satu jam**, tergantung kecepatan mesin dan
> apakah ada retry. Dengan provider cloud jauh lebih cepat. Progres dicetak per
> kasus (`[1/6] ...`). Jalankan di terminal terpisah dan biarkan sampai selesai.

### 6.5 Smoke test satu alert

```bash
python3 scripts/smoke_test.py
```

---

## Langkah 7 — Nyalakan Backend API

Buka **terminal baru**, aktifkan venv, lalu jalankan:

```bash
cd /Users/zhekabaila/SentinelLM
source .venv/bin/activate
python3 -m uvicorn soc_assistant.api.main:app --reload
```

Buka:
- Swagger UI: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/health>

Endpoint utama: `/groups`, `/groups/{id}`, `/groups/{id}/triage`,
`/triage/batch`, `/feedback`, `/eval/runs`, `/ingest`, `/stats`.

Menghentikan: tekan **Ctrl+C** di terminal ini (atau lihat
[Langkah 10](#langkah-10--matikan-lab-api-dan-dashboard) bila terminalnya hilang).

---

## Langkah 8 — Nyalakan Dashboard

Buka **terminal baru lagi**, aktifkan venv, lalu:

```bash
cd /Users/zhekabaila/SentinelLM
source .venv/bin/activate
python3 -m streamlit run dashboard/app.py
```

Buka <http://localhost:8501>. Empat tab: **Ringkasan**, **Grup & Triase**,
**Evaluasi**, **Replay / Ingest**.

Menghentikan: tekan **Ctrl+C** di terminal ini (atau lihat
[Langkah 10](#langkah-10--matikan-lab-api-dan-dashboard) bila terminalnya hilang).

---

## Langkah 9 — Jalankan Test

```bash
pytest -q
```

Semua test memakai database sementara (`tmp_path`); `data/soc.db` tidak tersentuh.
Dengan `pyproject.toml`, `pytest` bisa dijalankan tanpa `PYTHONPATH`.

---

## Langkah 10 — Matikan Lab, API, dan Dashboard

Urutan yang disarankan: hentikan **API & dashboard** dulu, baru lab Docker.
Tidak ada data yang hilang — semua hasil triase sudah tersimpan di `data/soc.db`.

### 10.1 Hentikan backend API (port 8000)

Cara paling bersih: buka terminal tempat `uvicorn` berjalan, lalu tekan
**Ctrl+C**.

Jika terminalnya sudah ditutup, proses dijalankan dengan `nohup`/background, atau
Anda lupa terminal mana yang dipakai, hentikan lewat port:

```bash
lsof -t -i tcp:8000 -sTCP:LISTEN | xargs kill 2>/dev/null
```

> `uvicorn --reload` menjalankan **dua** proses: parent (reloader) dan worker.
> Mematikan berdasarkan nama proses saja bisa menyisakan worker yang tetap
> memegang port. Mematikan lewat port menangkap keduanya.

Verifikasi:

```bash
lsof -t -i tcp:8000 -sTCP:LISTEN || echo "port 8000 bebas"
```

Bila masih hidup (jarang terjadi), paksa:

```bash
lsof -t -i tcp:8000 -sTCP:LISTEN | xargs kill -9 2>/dev/null
```

### 10.2 Hentikan dashboard Streamlit (port 8501)

Ctrl+C di terminal Streamlit, atau:

```bash
lsof -t -i tcp:8501 -sTCP:LISTEN | xargs kill 2>/dev/null
```

Verifikasi:

```bash
lsof -t -i tcp:8501 -sTCP:LISTEN || echo "port 8501 bebas"
```

### 10.3 Hentikan API dan dashboard sekaligus

```bash
lsof -t -i tcp:8000 -i tcp:8501 -sTCP:LISTEN | xargs kill 2>/dev/null
```

Cek tidak ada proses yang tersisa:

```bash
pgrep -fl "uvicorn soc_assistant|streamlit run dashboard" || echo "API & dashboard sudah berhenti"
```

### 10.4 Alternatif: hentikan berdasarkan nama proses

```bash
pkill -f "uvicorn soc_assistant.api.main:app"
pkill -f "streamlit run dashboard/app.py"
```

Pola di atas sengaja spesifik (menyebut nama modul dan file dashboard) agar
tidak mematikan proses Python lain di laptop Anda. Hindari `pkill -f python`
atau `pkill -f streamlit` tanpa pola lengkap.

### 10.5 Matikan lab Docker

```bash
docker compose -f lab/docker-compose.yml down
```

Tambahkan `-v` bila ingin menghapus volume juga.

---

## Alternatif Tanpa Docker (Dataset Sintetis)

Jika Docker tidak tersedia, gunakan dataset sintetis yang sudah disiapkan.
Dataset ini **bukan serangan nyata** — lihat `LAB_SETUP.md` §7.

```bash
# 1) Buat ulang dataset sintetis
python3 scripts/generate_synthetic_data.py

# 2) Bangun database dari dataset sintetis
python3 -m soc_assistant.cli pipeline \
  --eve data/raw/eve_synthetic.json \
  --attack-log data/raw/attack_log.jsonl

# 3) Cek isi database
python3 -m soc_assistant.cli status

# 4) Baseline
python3 -m soc_assistant.eval.baselines --split test

# 5) Pilot evaluasi LLM (7 grup beragam)
python3 -m soc_assistant.eval.run \
  --split dev --limit 7 --name pilot-dev-diverse
```

Hasil yang sudah terverifikasi pada dataset sintetis ada di `reports/`
(`baselines_test.csv`, `report_pilot-dev-diverse.md`, confusion PNG, errors CSV).

---

## Referensi Perintah CLI

Semua perintah dijalankan dari root repo dengan venv aktif.

| Perintah | Fungsi |
|---|---|
| `python3 -m soc_assistant.cli init-db` | Buat/migrasi skema database |
| `python3 -m soc_assistant.cli ingest <file>` | Ingest EVE JSON/JSONL (idempotent) |
| `python3 -m soc_assistant.cli group [--window 60]` | Hitung grup alert |
| `python3 -m soc_assistant.cli label --attack-log <file>` | Label otomatis dari log serangan |
| `python3 -m soc_assistant.cli split [--dev-ratio 0.3] [--seed 42]` | Split dev/test stratified |
| `python3 -m soc_assistant.cli triage [--split dev] [--limit N] [--provider openai_compat]` | Triase LLM lewat CLI |
| `python3 -m soc_assistant.cli status` | Ringkasan isi database |
| `python3 -m soc_assistant.cli pipeline --eve <f> --attack-log <f>` | ingest→group→label→split |
| `python3 -m soc_assistant.eval.baselines --split test` | Baseline rule-based |
| `python3 -m soc_assistant.eval.run --split dev --limit 7 --name pilot` | Evaluasi LLM (provider dari `.env`) |
| `python3 -m soc_assistant.eval.run --provider openai_compat --model MiniMax-M3 ...` | Evaluasi dengan provider cloud |
| `python3 -m soc_assistant.eval.injection` | Uji ketahanan prompt injection |
| `python3 scripts/smoke_test.py` | Triase satu alert contoh |
| `pytest -q` | Jalankan seluruh test |

Perintah lab & layanan (bukan perintah Python):

| Perintah | Fungsi |
|---|---|
| `docker compose -f lab/docker-compose.yml up -d --build` | Nyalakan lab |
| `... exec -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/setup_dvwa.sh` | Siapkan database DVWA |
| `... exec -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/<skenario>.sh` | Jalankan serangan |
| `docker compose -f lab/docker-compose.yml down` | Matikan lab |
| `lsof -t -i tcp:8000 -i tcp:8501 -sTCP:LISTEN` | Lihat PID API/dashboard yang masih jalan |
| `kill $(lsof -t -i tcp:8000 -i tcp:8501 -sTCP:LISTEN)` | Hentikan API + dashboard (detail: Langkah 10.1–10.3) |

---

## Troubleshooting

**`ModuleNotFoundError: No module named 'soc_assistant'`**
Penyebab: perintah dijalankan dengan `python3` sistem (mis. Homebrew), bukan
Python di dalam `.venv`; atau `pip install -e .` belum pernah dijalankan.

Perbaikan (dari root repo):

```bash
source .venv/bin/activate      # prompt berubah jadi (.venv)
python3 -m pip install -e .    # sekali saja
python3 -c "import soc_assistant; print('import OK')"
```

Tanpa mengaktifkan venv, pakai path eksplisit:

```bash
.venv/bin/python3 -c "import soc_assistant; print('import OK')"
```

Cek cepat penyebabnya:

```bash
which python3   # harus menunjuk .../SentinelLM/.venv/bin/python3
```

**`address already in use` / `Port 8501 is already in use`**
Proses API atau dashboard lama masih hidup (biasanya dari terminal yang ditutup
tanpa Ctrl+C). Hentikan lalu jalankan ulang:

```bash
lsof -t -i tcp:8000 -i tcp:8501 -sTCP:LISTEN | xargs kill 2>/dev/null
pgrep -fl "uvicorn soc_assistant|streamlit run dashboard" || echo "bersih"
```

Detail ada di [Langkah 10](#langkah-10--matikan-lab-api-dan-dashboard).

**`docker: command not found` / `Cannot connect to the Docker daemon`**
Docker Desktop belum berjalan. Buka Docker Desktop, tunggu hingga status
"running", lalu ulangi `docker compose ...`. Bila Docker tidak tersedia,
gunakan **Alternatif Tanpa Docker** di atas.

**Ollama tidak terjangkau / model tidak ada**

```bash
ollama serve
ollama pull qwen2.5:7b-instruct
```

**`Timeout reaching Ollama` saat triase/evaluasi**
Inferensi CPU bisa lebih lambat dari timeout. Naikkan batas waktu di `.env`:

```bash
# .env
OLLAMA_TIMEOUT_SECONDS=600
```

Panggilan pertama setelah model di-unload juga lebih lambat (model dimuat ulang).

**Provider cloud: `LLM_API_KEY belum diset`**
Isi `LLM_API_KEY` di `.env`, lalu jalankan ulang proses API/dashboard. Cek:

```bash
.venv/bin/python3 -c "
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
`docker compose -f lab/docker-compose.yml logs --tail 50 suricata`.

**Serangan berjalan tapi `eve.json` berisi 0 alert**
Pastikan rule terbaru sudah dimuat (restart Suricata), lalu ulangi skenario:

```bash
docker compose -f lab/docker-compose.yml restart suricata
```

Rule lab memakai sumber `any`, bukan `$EXTERNAL_NET`, karena penyerang berada di
dalam `HOME_NET`. Cek juga log pemuatan rule:
`docker compose -f lab/docker-compose.yml logs --tail 30 suricata | grep -i "rules"`.

**DVWA selalu mengalihkan ke `setup.php` / login gagal**
Database DVWA belum dibuat. Jalankan Langkah 2.3:

```bash
docker compose -f lab/docker-compose.yml exec \
  -e LAB_ACK=I_AM_IN_THE_LAB attacker /lab/scripts/setup_dvwa.sh
```

**`exec: ... permission denied` saat menjalankan skrip lab**
File skrip kehilangan bit executable:

```bash
chmod +x lab/scripts/*.sh
```

**Port 8000 / 8501 sudah dipakai**
Hentikan proses lain, atau pakai port alternatif:

```bash
python3 -m uvicorn soc_assistant.api.main:app --port 8001
python3 -m streamlit run dashboard/app.py --server.port 8502
```

**Grup terlalu sedikit / terlalu banyak**
Atur `--window` (default 60 detik) saat `group`, atau beri jeda >60 detik antar
pengulangan skenario.

---

## Struktur Proyek

```
.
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
├── lab/                    # docker-compose, suricata, scripts (termasuk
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
- `data/soc.db`, `.env`, dan `.venv/` tidak di-commit.
