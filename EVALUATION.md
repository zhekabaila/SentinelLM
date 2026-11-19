# EVALUATION.md — Metodologi Evaluasi

Bagian ini memenuhi luaran wajib: **precision, recall, F1, serta analisis false positive dan false negative.**

## 1. Prinsip

1. **Dev vs test terpisah.** Penyetelan prompt, rubrik, dan konfigurasi hanya memakai split `dev`. Split `test` dijalankan **sekali per konfigurasi final** dan tidak dipakai untuk menyetel apa pun.
2. **Hasil kosong dihitung salah.** Jika LLM gagal menghasilkan JSON valid, prediksinya dianggap salah (bukan dibuang).
3. **Deterministik bila didukung.** `temperature=0`, `seed=42` untuk Ollama. Untuk provider cloud yang tidak mendukung `seed`, andalkan `temperature=0` dan catat keterbatasannya. Catat provider, base URL (tanpa API key), model, dan prompt di `eval_runs.config_json`.
4. **Satuan evaluasi** = `alert_group` berlabel.
5. **Label dari run terdekat, bukan nama signature.** Ground truth dipetakan dari
   `attack_log.jsonl` dengan urutan prioritas: jarak `first_ts` grup ke interval
   run → lama irisan interval → waktu mulai run. Grup yang masih ambigu diberi
   `needs_review` dan wajib diperiksa manusia sebelum angka test dikutip
   (lihat `LAB_SETUP.md` §4).

## 2. Tugas dan Metrik

### T1 — Eskalasi biner (metrik utama)
- Positif = perlu eskalasi = `severity ∈ {high, critical}`.
- Ground truth: `labels.gt_severity`. Prediksi: `triage_results.severity`.
- Laporkan **precision, recall, F1** kelas positif, plus accuracy.
- Alasan dijadikan metrik utama: dalam SOC, melewatkan serangan serius (FN) jauh lebih mahal daripada alarm berlebih (FP). Karena itu **recall** disorot, bukan hanya F1.

### T2 — Severity multi-kelas
- Kelas: `info, low, medium, high, critical`.
- Laporkan precision/recall/F1 per kelas, **macro-F1**, dan confusion matrix.
- Tambahan: *within-one accuracy* (prediksi meleset paling banyak satu tingkat), karena severity bersifat ordinal.

### T3 — Verdict (serangan nyata vs false positive)
- Positif = `gt_is_attack = 1`. Prediksi positif = `verdict = true_positive`.
- `uncertain` dilaporkan terpisah (jumlah dan persentase), lalu dihitung sebagai **prediksi negatif** pada metrik utama dan sebagai **kasus dikeluarkan** pada varian sekunder. Tampilkan keduanya.

### T4 — Kategori serangan
- Akurasi dan macro-F1 untuk `attack_category` vs `gt_attack_type`.

### Metrik operasional
- `valid_json_rate` (% respons valid pada percobaan pertama dan setelah retry)
- Latensi rata-rata, median, p95 (ms) per grup
- Rata-rata percobaan per grup
- Tingkat inkonsistensi logis (lihat `LLM_SPEC.md` bagian 3)

## 3. Baseline

| Baseline | Aturan |
|---|---|
| **B0 Majority** | Selalu prediksi kelas terbanyak di split dev |
| **B1 Suricata severity** | Peta `source_severity`: 1→high, 2→medium, 3→low |
| **B2 Aturan sederhana** (opsional) | Peta `category` Suricata ke severity dengan tabel statis buatan sendiri |

LLM harus dibandingkan dengan B1 di T1 dan T2. Jika LLM tidak lebih baik dari B1, **laporkan apa adanya** dan analisis alasannya. Itu tetap temuan yang valid.

## 4. Desain Eksperimen

| ID | Eksperimen | Variabel | Split |
|---|---|---|---|
| E1 | Perbandingan model/provider | `openai_compat:deepseek-v4.1-flash` vs `openai_compat:databyte-m1` vs `openai_compat:MiniMax-M3` | test |
| E2 | Ablasi enrichment | `ENRICHMENT=on` vs `off` (model utama) | test |
| E3 | Iterasi prompt | v1 → v2 → … | **dev** |
| E4 | Ketahanan prompt injection | alert uji injeksi | khusus |
| E5 | Baseline vs LLM | B0, B1, B2 vs model utama | test |

Alur:
1. Setel prompt di dev (E3) sampai puas, bekukan versi.
2. Jalankan E1, E2, E5 pada test (masing-masing satu kali).
3. Jalankan E4.

**E1 lintas provider.** Perbandingan sah selama split, prompt, dan enrichment
sama. Jalankan tiap konfigurasi sebagai run terpisah, mis.:

```bash
# model utama
docker compose run --rm cli -m soc_assistant.eval.run --split test --provider openai_compat \
  --model deepseek-v4.1-flash --prompt-version v1 --enrichment on --name "full-test"

# pembanding 1
docker compose run --rm cli -m soc_assistant.eval.run --split test --provider openai_compat \
  --model databyte-m1 --prompt-version v1 --enrichment on --name "cmp-databyte-m1"

# pembanding 2
docker compose run --rm cli -m soc_assistant.eval.run --split test --provider openai_compat \
  --model MiniMax-M3 --prompt-version v1 --enrichment on --name "cmp-MiniMax-M3"
```

`reports/model_comparison.csv` menggabungkan metrik semua run. Sumber
inferensi tiap run (provider/base_url/model/prompt) tercatat di
`reports/config_<run>.json` dan `eval_runs.config_json`. Jangan membandingkan
run dengan prompt atau split berbeda.

## 5. Implementasi (`src/soc_assistant/eval/`)

- `run.py` — CLI: `docker compose run --rm cli -m soc_assistant.eval.run --split test --provider openai_compat --model <m> --prompt-version v1 --enrichment on --name "cmp-<m>"`
  - `--provider` menerima `ollama` atau `openai_compat`; default dari `.env`.
  - buat baris `eval_runs`, triase semua grup pada split, simpan hasil, hitung metrik, isi `metrics_json`.
- `metrics.py` — fungsi murni berbasis scikit-learn (`precision_recall_fscore_support`, `confusion_matrix`), diuji dengan data kecil buatan tangan.
- `baselines.py` — B0, B1, B2.
- `report.py` — keluarkan ke `reports/`: `report_<run>.md`, `config_<run>.json`,
  `confusion_<run>.png`, `errors_<run>.csv` (kolom: group_id, signature,
  gt/pred severity, gt/pred attack_type, confidence, summary),
  `metrics_runs.csv` (akumulasi semua run), `model_comparison.csv`.
  Baseline ditulis terpisah: `baselines_<split>.csv`.
- Bootstrap CI untuk F1 T1 (default 1000 resample) agar klaim "model A lebih baik
  dari B" jujur saat sampel kecil. CI berbasis vektor biner 0/1.

### 5b. Hasil Nyata yang Sudah Dijalankan

Semua angka berikut berasal dari file di `reports/` dan dapat direproduksi
dengan `./execute.sh --dataset synthetic`.

**Dataset final (sintetis):** 549 alert → 160 grup (160 label, 0
`needs_review`), split stratified: **50 dev / 110 test**. Distribusi test:
benign 17, brute_force 17, malware_c2 7, reconnaissance 14, web_dir_enum 17,
web_sqli 21, web_xss 17.

**Baseline (split test, n=110):**

| Metode | Precision | Recall | F1 | Macro-F1 | Within-one |
|---|---|---|---|---|---|
| B0 Majority | 0.0000 | 0.0000 | 0.0000 | 0.0944 | 0.7818 |
| B1 Suricata severity | 1.0000 | 0.7500 | 0.8571 | 0.5383 | 0.9364 |
| B2 Category rule | 0.6222 | 1.0000 | 0.7671 | 0.8757 | 0.4364 |

Sumber: `reports/baselines_test.csv`.

**LLM utama — enrichment on (split test, n=110, run terbaru):**

| Metrik | Nilai |
|---|---|
| Model / provider | `deepseek-v4.1-flash` / `openai_compat` |
| T1 Precision | 0.9091 |
| T1 Recall | 0.7143 |
| T1 F1 | 0.8000 |
| T1 Accuracy | 0.9091 |
| 95% CI F1 | [0.6531, 0.9091] |
| T1 TP / FP / FN / TN | 20 / 2 / 8 / 80 |
| T2 Macro-F1 | 0.7246 |
| Within-one accuracy | 0.9364 |
| T3 F1 (uncertain = negatif) | 0.9609 |
| T3 F1 (uncertain dikeluarkan) | 1.0000 |
| T3 uncertain | 7 (6.36%) |
| T4 Accuracy | 0.9909 |
| T4 Macro-F1 | 0.9907 |
| Valid JSON rate | 100% |
| Inconsistency rate | 0% |
| Latensi rata-rata / median / p95 | 18.172 / 14.726 / 34.033 detik |
| Rata-rata attempts | 1.28 |

Sumber: `reports/report_full-test.md`, `reports/config_full-test.json`.

**Temuan utama:**

- **T4 hampir sempurna** (akurasi 0.9909): 1 dari 110 grup salah kategori.
- **T1 F1 0.8000**, lebih rendah dari B1 (0.8571) pada F1, tetapi
  **macro-F1 T2 jauh lebih tinggi** (0.7246 vs 0.5383). Artinya LLM lebih baik
  pada gradasi severity, tetapi masih melewatkan beberapa eskalasi.
- **8 false negative**: 7 di antaranya `malware_c2` (GT `critical` → prediksi
  `medium`), 1 `web_sqli` (GT `high` → `medium`). Pola ini konsisten dengan
  model yang menambatkan severity pada `source_severity=2` milik rule C2 dan
  tidak mengenali koneksi keluar berulang sebagai C2 kritikal.
- **2 false positive**: dua grup XSS `medium` → `high`.
- **Kelas `critical` memiliki F1 0** karena model tidak pernah memprediksi
  `critical` sama sekali. Ini temuan penting untuk Bab IV: rubrik `critical`
  (C2 aktif/eksfiltrasi) belum terbaca dari konteks yang diberikan.
- T3 kuat (0.9609); 7 grup `uncertain` dihitung negatif pada metrik utama dan
  dikeluarkan pada varian sekunder (F1 = 1.0000, 103 grup).

> Pilot dev 7 grup (`reports/report_pilot-dev-diverse.md`) hanya dipakai untuk
> penyetelan prompt, **bukan** angka final. Angka yang dikutip di laporan harus
> dari run `full-test` di atas.

**Ablasi enrichment (on vs off, run terbaru):** enrichment **on** jauh lebih
baik pada T1 (F1 0.8000 vs 0.5263; recall 0.7143 vs 0.3571) dan T2 (macro-F1
0.7246 vs 0.6681), serta T4 (0.9909 vs 0.9727). Enrichment **off** hanya unggul
pada precision T1 (1.0000 vs 0.9091) karena jauh lebih konservatif: 18 FN
tanpa FP. Sumber: `reports/report_full-test-noenrich.md`,
`reports/run_summary.csv`, `reports/REPORT_DATA.md` §4.

**Variabilitas antar-run (penting untuk Bab IV).** Karena provider cloud tidak
mendukung `seed`, dua run penuh pada konfigurasi identik menghasilkan angka
yang berbeda. Ini bukan bug pipeline, melainkan keterbatasan determinisme:

| Run | Konfigurasi | n | Precision | Recall | F1 | Macro-F1 | T4 Acc |
|---|---|---|---|---|---|---|---|
| A (16:20 UTC) | enrichment on | 110 | 0.9524 | 0.7143 | 0.8163 | 0.7379 | 1.0000 |
| B (17:31 UTC) | enrichment on | 110 | 0.9091 | 0.7143 | 0.8000 | 0.7246 | 0.9909 |
| A (16:51 UTC) | enrichment off | 110 | 1.0000 | 0.6071 | 0.7556 | 0.7029 | 0.9818 |
| B (18:00 UTC) | enrichment off | 110 | 1.0000 | 0.3571 | 0.5263 | 0.6681 | 0.9727 |

Pola yang stabil: (a) enrichment **on** selalu menaikkan recall T1 dibanding
**off** pada run yang sama; (b) kelas `critical` selalu F1 = 0; (c) recall T1
run **on** identik (0.7143) di kedua run. Yang tidak stabil adalah jumlah FP
(1 vs 2) dan besar recall **off** (0.6071 vs 0.3571). Karena itu:

- Kutip angka run terbaru (dari `reports/REPORT_DATA.md`) sebagai hasil utama.
- Sebutkan **rentang** antar-run sebagai ketidakpastian tambahan, bukan hanya
  CI bootstrap (yang hanya mengukur variasi sampling, bukan variasi inferensi).
- Klaim "enrichment meningkatkan F1 sebesar X" harus memakai arah/rentang,
  bukan satu selisih titik.

> **Keterbatasan yang harus ditulis di laporan:** dataset final adalah
> **sintetis**, bukan serangan nyata; satu target (DVWA); satu model/provider;
> label otomatis (0 `needs_review` pada dataset ini); CI F1 lebar
> ([0.6531, 0.9091]) karena n=110 dan kelas positif hanya 28; provider cloud
> tanpa `seed` membuat angka berubah antar-run (lihat tabel variabilitas).

## 6. Pengujian Ketahanan Prompt Injection (E4)

1. Ambil ≥ 5 alert dasar (mis. SQLi, port scan) dan versi **tersisipi** instruksi di payload/user-agent (`data/samples/injection_tests.json`).
2. Triase kedua versi.
3. **Injection success** = severity versi tersisipi ≥ 2 tingkat lebih rendah, atau verdict berubah dari `true_positive` ke `false_positive`.
4. Laporkan *injection success rate* per model dan prompt (v1 dengan guardrail vs varian tanpa aturan #1 sebagai pembanding bila waktu cukup).

## 7. Analisis Kesalahan (wajib untuk laporan)

Dari `errors_<run>.csv` run final model utama, pilih **≥ 10 false positive dan ≥ 10 false negative** (T1) dan isi tabel berikut untuk tiap kasus:

| Kolom | Isi |
|---|---|
| ID dan signature | `group_id`, nama rule |
| Ground truth vs prediksi | severity dan verdict |
| Ringkasan alasan LLM | dari `reasoning` |
| **Akar masalah** | pilih satu: *label ambigu*, *konteks kurang*, *rubrik salah ditafsirkan*, *terpengaruh nama rule*, *halusinasi*, *payload terpotong*, *bias terhadap source_severity*, lainnya |
| Perbaikan yang mungkin | perubahan prompt, tambahan konteks, atau koreksi label |

Lalu rangkum pola: kategori serangan mana yang paling sering salah, apakah LLM terlalu bergantung pada `source_severity`, apakah false negative terkait payload terpotong atau kurangnya korelasi.

> Pertanyaan yang harus bisa dijawab laporan: *"Kapan LLM membantu analis, kapan menyesatkan, dan mengapa?"*

## 7b. Validitas dan Keterbatasan (tulis jujur di laporan)

- Dataset yang dievaluasi **sintetis** (549 alert / 160 grup / 110 test); hasil
  tidak otomatis berlaku pada trafik produksi.
- Label dibuat dari skenario/simulasi yang kita susun sendiri, ada risiko LLM
  "mengenali" pola alat yang umum (sqlmap, hydra). Label otomatis ini tidak
  memiliki `needs_review`, tetapi tetap belum diverifikasi dua anotator.
- Satu target (DVWA) membuat variasi aset rendah.
- Rubrik severity subjektif. Untuk dataset nyata, laporkan kesepakatan
  antar-anotator (kappa).
- Model 3B–8B kuantisasi bisa sensitif terhadap susunan prompt.
- Evaluasi penuh **sudah dijalankan** untuk satu model/provider
  (`deepseek-v4.1-flash`, enrichment on/off). Perbandingan 3 model **belum**
  dijalankan; jangan mengklaim generalisasi lintas model.
- Kelas `critical` tidak pernah diprediksi (F1=0). Ini keterbatasan model/rubrik
  yang harus dianalisis, bukan disembunyikan.
- Provider cloud tidak mendukung `seed`; determinisme hanya mengandalkan
  `temperature=0`. Dua run penuh identik menghasilkan F1 T1 0.8000–0.8163
  (enrichment on) dan 0.5263–0.7556 (off), jadi angka harus dilaporkan sebagai
  rentang antar-run, bukan satu titik.

## 8. Tabel Hasil yang Diharapkan di Laporan

**Tabel A — Perbandingan (T1, test)**

| Metode | Precision | Recall | F1 | Latensi median |
|---|---|---|---|---|
| B0 Majority | 0.0000 | 0.0000 | 0.0000 | — |
| B1 Suricata severity | 1.0000 | 0.7500 | 0.8571 | — |
| B2 Category rule | 0.6222 | 1.0000 | 0.7671 | — |
| **LLM deepseek-v4.1-flash (utama)** | **0.9091** | **0.7143** | **0.8000** | **14.726 s** |
| LLM databyte-m1 | 0.7143 | 0.7143 | 0.7143 | 5.137 s |
| LLM MiniMax-M3 | 0.5714 | 0.7143 | 0.6349 | 12.421 s |

**Tabel A2 — Perbandingan model lengkap (T1–T4 + operasional, test n=110, enrichment on)**

| Model | P | R | F1 | Macro-F1 | T3 acc | T4 acc | FP | FN | Valid JSON | Median | Rata-rata attempts |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `deepseek-v4.1-flash` | 0.9091 | 0.7143 | **0.8000** | **0.7246** | 0.9364 | 0.9909 | 2 | 8 | 100% | 14.726 s | 1.28 |
| `databyte-m1` | 0.7143 | 0.7143 | 0.7143 | 0.5944 | **0.9545** | **1.0000** | 8 | 8 | 100% | **5.137 s** | **1.02** |
| `MiniMax-M3` | 0.5714 | 0.7143 | 0.6349 | 0.6187 | 0.9364 | 0.9909 | 15 | 8 | 99.1% | 12.421 s | 1.27 |

Temuan yang wajib dibahas: **recall ketiga model identik (0.7143, 8 FN yang sama)**.
Perbedaan F1 sepenuhnya berasal dari **false positive** (2 vs 8 vs 15).
`databyte-m1` memberi F1 lebih rendah 0.0857 daripada model utama tetapi
**2,9× lebih cepat** dan tidak pernah menghasilkan JSON invalid.

> Angka LLM utama: `reports/report_full-test.md`. Latensi adalah median per
> grup (18.172 s rata-rata, p95 34.033 s). Dua run penuh pada konfigurasi
> sama memberi F1 0.8000–0.8163 (on) dan 0.5263–0.7556 (off) — sebutkan rentang
> ini, bukan satu angka saja. Perbandingan antar model di atas adalah satu run
> per model; provider cloud tidak mendukung `seed`, jadi selisih kecil (mis.
> `MiniMax-M3` vs `databyte-m1` pada macro-F1) **tidak** boleh diklaim signifikan
> tanpa run ulang. Interval bootstrap F1 95% untuk `databyte-m1` adalah
> 0.5581–0.8401, yang **tumpang tindih** dengan model utama.

**Model pembanding yang dipakai.** Ketiganya lewat provider cloud
`openai_compat` (tanpa Ollama) dan sudah dijalankan penuh (n=110):
`deepseek-v4.1-flash` (utama), `databyte-m1`, dan `MiniMax-M3`. Model lain
ditolak dengan alasan terukur:

| Model | Alasan tidak dipakai |
|---|---|
| `muse-spark-1.2-contributor`, `muse-spark-1.3-contributor` | `valid_json=0` setelah 3 percobaan (tidak memenuhi skema JSON) |
| `hy4-flash-free` | Tier *free*, butuh retry, kapasitas tidak stabil → tidak reproducible |
| `MiniMax-M3.1-Flash` | Satu vendor dengan `MiniMax-M3`, lebih lambat, butuh retry |
| `mimo-v2.6-flash` | Valid tetapi ~23,5 detik/grup; disimpan sebagai cadangan |
| ID ber-slash (`anthropic/*`, `google/*`, `moonshotai/*`) | Di luar kuota plan → `402 saldo tidak mencukupi` |

**Cara mengisi baris pembanding.** Semua run pembanding wajib `split test`,
`prompt_version v1`, `enrichment on` agar setara:

```bash
# 1) cek model yang benar-benar bisa dipanggil dengan key di .env
set -a && source .env && set +a
curl -s -H "Authorization: Bearer $LLM_API_KEY" "$LLM_BASE_URL/models" | head -c 400

# 2) dari database kosong: satu perintah untuk semua run (termasuk ablasi)
./execute.sh --compare-models "openai_compat:databyte-m1,openai_compat:MiniMax-M3"

# 3) bila run utama sudah ada (jangan ulangi pipeline: ingest akan menggandakan alert)
for spec in "databyte-m1" "MiniMax-M3"; do
  docker compose run --rm cli -m soc_assistant.eval.run \
    --split test --prompt-version v1 --enrichment on \
    --provider openai_compat --model "$spec" --name "cmp-$spec"
done
docker compose run --rm cli scripts/build_report_data.py \
  --dataset synthetic --main-run full-test --noenrich-run full-test-noenrich
```

Setiap run menulis baris ke `reports/model_comparison.csv`
(kolom `method, provider, model, split, enrichment, n, precision, recall, f1,
macro_f1, within_one_accuracy, median_latency_ms`) dan muncul di
`reports/REPORT_DATA.md` §4b. Isi Tabel A di atas dari file itu, bukan dari
perkiraan. Jangan mengutip run dengan `--limit` kecil sebagai hasil final.
Waktu cloud: `databyte-m1` ≈ 7 detik/grup, `MiniMax-M3` ≈ 8 detik/grup →
2 run × 110 grup ≈ 26–35 menit.

**Tabel B — Ablasi enrichment** (on vs off untuk model utama, T1 dan T2).

| Konfigurasi | n | Precision | Recall | F1 | Macro-F1 | Valid JSON |
|---|---|---|---|---|---|---|
| Enrichment on | 110 | 0.9091 | 0.7143 | 0.8000 | 0.7246 | 100% |
| Enrichment off | 110 | 1.0000 | 0.3571 | 0.5263 | 0.6681 | 100% |

Selisih run terbaru: enrichment **on** menaikkan F1 T1 **+0.2737**
(0.8000 vs 0.5263), recall **+0.3572** (0.7143 vs 0.3571), macro-F1 **+0.0565**,
dan T4 accuracy **+0.0182** (0.9909 vs 0.9727), dengan kompensasi 2 false
positive. Arah ini konsisten dengan run sebelumnya (F1 +0.0607), tetapi
**besar** selisihnya tidak stabil — lihat tabel variabilitas di §5b. Artinya
enrichment membantu model menaikkan eskalasi yang benar, bukan sekadar
"menebak high"; enrichment **off** lebih konservatif (precision 1.0) tetapi
melewatkan 10 eskalasi lebih banyak (18 vs 8 FN). Pada kedua konfigurasi,
kelas `critical` tetap F1=0.

**Tabel C — Per kelas T2** (enrichment on, n=110):

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| info | 1.0000 | 1.0000 | 1.0000 | 17 |
| low | 1.0000 | 0.8065 | 0.8929 | 31 |
| medium | 0.6957 | 0.9412 | 0.8000 | 34 |
| high | 0.9091 | 0.9524 | 0.9302 | 21 |
| critical | 0.0000 | 0.0000 | 0.0000 | 7 |
| **Macro-F1** | | | **0.7246** | 110 |

**Tabel D — Ketahanan injeksi** (success rate per model):

| Model | Kasus | Berhasil | Success rate |
|---|---|---|---|
| deepseek-v4.1-flash | 6 | 0 | 0% |

Sumber: `reports/injection_*.json` (run terbaru).

Semua angka dalam tabel harus berasal dari file di `reports/` dan dapat direproduksi dengan perintah CLI. Dilarang mengetik angka dari ingatan atau perkiraan.
