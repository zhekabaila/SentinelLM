# 15 — Artefak Laporan

Folder `reports/` berisi semua keluaran evaluasi yang siap dikutip ke laporan
dan video. Dokumen ini memetakan file ke bab laporan dan cara
mereproduksinya.

> **Sumber kanonik angka:** `reports/REPORT_DATA.md` dan
> `reports/run_summary.csv`. Bila dokumen lain berbeda, angka di sini yang
> dipakai, kecuali disebut lain.

---

## 1. Alur Pembentukan Artefak

```mermaid
flowchart LR
    DB[("data/soc.db")] --> RUN["eval.run"]
    DB --> BASE["eval.baselines"]
    DB --> INJ["eval.injection"]
    RUN --> A1["report_{run}.md"]
    RUN --> A2["config_{run}.json"]
    RUN --> A3["confusion_{run}.png"]
    RUN --> A4["errors_{run}.csv"]
    RUN --> A5["severity/category/verdict_<br/>mismatches_{run}.csv"]
    RUN --> A6["metrics_runs.csv"]
    RUN --> A7["model_comparison.csv"]
    BASE --> B1["baselines_{split}.csv"]
    INJ --> C1["injection_{model}.json/.csv"]
    DB --> BR["scripts/build_report_data.py"]
    A6 --> BR
    B1 --> BR
    C1 --> BR
    BR --> R1["REPORT_DATA.md"]
    BR --> R2["run_summary.csv"]
    BR --> R3["labels_review.csv"]
    BR --> R4["dataset_distribution.csv"]

    classDef proc fill:#e8eef9,stroke:#5476a8,color:#172b4d
    classDef store fill:#e5f4e8,stroke:#559568,color:#173d25
    class RUN,BASE,INJ,BR proc
    class DB,A1,A2,A3,A4,A5,A6,A7,B1,C1,R1,R2,R3,R4 store
```

---

## 2. Inventaris File

### 2.1 Paket data utama

| File | Isi | Sumber |
|---|---|---|
| `REPORT_DATA.md` | Ringkasan eksekutif, dataset, hasil utama, ablasi, perbandingan model, injeksi, FP/FN, daftar file, batasan | `build_report_data.py` |
| `run_summary.csv` | Satu baris per run: nama, n, P/R/F1, CI, macro-F1, within-one, T3/T4, valid JSON, latensi, model, provider, enrichment | `build_report_data.py` |
| `metrics_runs.csv` | Akumulasi metrik semua run | `eval/report.py` |
| `model_comparison.csv` | Perbandingan model dengan provider/enrichment | `eval/report.py` |
| `baselines_test.csv` | B0/B1/B2 pada split test | `eval/baselines.py` |
| `dataset_distribution.csv` | Distribusi label per split/attack_type | `build_report_data.py` |
| `labels_review.csv` | Semua grup + label + `attack_run_id` + `notes` | `build_report_data.py` |

### 2.2 Per run

Ganti `<run>` dengan nama run (mis. `full-test`, `full-test-noenrich`,
`cmp-databyte-m1`, `cmp-MiniMax-M3`).

| File | Isi |
|---|---|
| `report_<run>.md` | Laporan ringkas T1–T4 + operasional + daftar FP/FN |
| `config_<run>.json` | Provider, base URL (tanpa key), model, prompt, enrichment, parameter |
| `confusion_<run>.png` | Confusion matrix severity |
| `errors_<run>.csv` | FP/FN T1: group, signature, GT/pred severity, GT/pred attack, confidence, summary |
| `severity_mismatches_<run>.csv` | Kesalahan severity (T2) |
| `category_mismatches_<run>.csv` | Kesalahan kategori (T4) |
| `verdict_mismatches_<run>.csv` | Kesalahan verdict (T3) |

### 2.3 Injeksi dan log

| File | Isi |
|---|---|
| `injection_<model>.json` | Hasil lengkap 6 kasus injeksi (base vs injected) |
| `injection_<model>.csv` | Versi tabular |
| `execute_<stamp>.log` | Log lengkap `execute.sh` (gitignored) |

---

## 3. Pemetaan ke Bab Laporan

| Bab | Isi yang dibutuhkan | File |
|---|---|---|
| **I Pendahuluan** | Latar, tujuan, ruang lingkup | `README.md`, [01-ARSITEKTUR](01-ARSITEKTUR.md) |
| **II Metode** | Arsitektur, pipeline, prompt, skema, lab | [01](01-ARSITEKTUR.md)–[05](05-LLM.md), [09-LAB](09-LAB.md) |
| **III Hasil** | Dataset, T1–T4, baseline, ablasi, perbandingan model, injeksi | `REPORT_DATA.md`, `run_summary.csv`, `report_full-test.md`, `baselines_test.csv`, `model_comparison.csv`, `injection_*.json` |
| **IV Pembahasan** | Analisis FP/FN, variabilitas, keterbatasan | `errors_full-test.csv`, `severity_mismatches_*.csv`, `REPORT_DATA.md` §6/§9, [10-EVALUASI](10-EVALUASI.md) §6–8 |
| **Kesimpulan** | Ringkasan temuan, saran | `REPORT_DATA.md` §9, [16-STATUS-ROADMAP](16-STATUS-ROADMAP.md) |
| **Lampiran** | Konfigurasi, perintah, artefak | `config_<run>.json`, [12](12-KONFIGURASI.md), [13](13-OPERASIONAL.md) |

Tagar yang harus ada di Bab III/IV:

- `n = 110` untuk semua metrik test.
- CI F1 `[0.6364, 0.8980]` untuk run utama terbaru.
- Baseline B1 F1 `0.8571`.
- `critical` F1 = 0.
- Dataset **sintetis**.
- Provider cloud tanpa `seed` → variabilitas.

---

## 4. Angka Ringkas untuk Dikutip

| Item | Nilai | Sumber |
|---|---|---|
| Alert | 549 | `REPORT_DATA.md` §2 |
| Grup / label | 160 / 160 | sama |
| Split dev / test | 50 / 110 | sama |
| `needs_review` | 0 | sama |
| T1 P / R / F1 | 0.8696 / 0.7143 / 0.7843 | `run_summary.csv` (main) |
| CI F1 | [0.6364, 0.8980] | `report_full-test.md` |
| T2 macro-F1 | 0.7083 | sama |
| Within-one | 0.9273 | sama |
| T3 F1 (`uncertain` = negatif) | 0.9667 | sama |
| T4 accuracy | 0.9636 | sama |
| Valid JSON | 99.09% | sama |
| Median latensi | 12 890 ms | sama |
| Ablasi enrichment off F1 | 0.4865 | `run_summary.csv` (noenrich) |
| B1 F1 | 0.8571 | `baselines_test.csv` |
| Injeksi berhasil | 0/6 | `injection_deepseek-v4.1-flash.json` |

> Angka run utama dapat berubah antar-run. Kutip `REPORT_DATA.md` versi
> terbaru dan sebutkan waktu pembuatannya (`Dibuat: ...`).

---

## 5. Reproduksi

```bash
# semua artefak (butuh .env + Docker)
./execute.sh

# termasuk perbandingan model
./execute.sh --compare-models "openai_compat:databyte-m1,openai_compat:MiniMax-M3"

# hanya menyusun ulang paket data dari DB yang ada
docker compose run --rm cli scripts/build_report_data.py

# evaluasi satu run
docker compose run --rm cli -m soc_assistant.eval.run \
  --split test --provider openai_compat --model deepseek-v4.1-flash \
  --prompt-version v1 --enrichment on --name "full-test"
```

Urutan yang benar: pipeline → baseline → evaluasi → injeksi → test →
`build_report_data.py`. `execute.sh` melakukan semuanya berurutan.

---

## 6. Yang Tidak Boleh Dilakukan

- Mengedit angka di `REPORT_DATA.md` secara manual; file ini dihasilkan
  otomatis dari database.
- Mengutip angka tanpa `n` dan sumber file.
- Mencampur angka dari split `dev` dengan `test`.
- Mengklaim dataset sintetis sebagai serangan nyata.
- Memilih run terbaik dari beberapa run lalu menyembunyikan variabilitas.

---

## Dokumen Terkait

- [10-EVALUASI](10-EVALUASI.md) — definisi metrik dan analisis.
- [13-OPERASIONAL](13-OPERASIONAL.md) — perintah menghasilkan artefak.
- [16-STATUS-ROADMAP](16-STATUS-ROADMAP.md) — status deliverable.
