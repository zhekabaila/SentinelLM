# 10 — Evaluasi

Evaluasi adalah luaran wajib: **precision, recall, F1**, plus analisis **false
positive** dan **false negative**. Dokumen ini menjelaskan definisi tugas,
baseline, desain eksperimen, angka nyata, dan keterbatasannya.

- **Metodologi:** `EVALUATION.md`
- **Kode:** `src/soc_assistant/eval/`
- **Angka kanonik terbaru:** `reports/REPORT_DATA.md`, `reports/run_summary.csv`
- **Artefak per run:** `reports/report_<run>.md`, `errors_<run>.csv`, dll.

---

## 1. Prinsip

1. **Dev vs test terpisah.** Penyetelan prompt/rubrik/konfigurasi hanya di
   `dev`. `test` dijalankan sekali per konfigurasi final.
2. **Hasil kosong dihitung salah.** JSON invalid bukan alasan membuang sampel.
3. **Deterministik bila didukung.** `temperature=0`, `seed=42` untuk Ollama.
   Provider cloud tanpa `seed` → variabilitas dilaporkan.
4. **Satuan evaluasi = `alert_group` berlabel**, bukan alert tunggal.
5. **Label dari run terdekat**, bukan dari nama signature.
6. **Semua angka disertai `n` dan sumber file.**

---

## 2. Tugas dan Metrik

```mermaid
flowchart LR
    DB[("labels + triage_results")] --> T1["T1 Eskalasi biner<br/>severity high/critical"]
    DB --> T2["T2 Severity multi-kelas"]
    DB --> T3["T3 Verdict<br/>true_positive vs lainnya"]
    DB --> T4["T4 Kategori serangan"]
    DB --> OPS["Operasional<br/>valid JSON, latensi, attempts"]
    T1 --> MAIN["Metrik utama<br/>P / R / F1 + CI"]
    T2 --> AUX["Macro-F1 + within-one<br/>+ confusion matrix"]
    T3 --> AUX2["F1 dua varian<br/>uncertain = negatif / dikeluarkan"]
    T4 --> AUX3["Accuracy + macro-F1"]
    OPS --> AUX4["Kualitas & biaya inferensi"]

    classDef metric fill:#e8eef9,stroke:#5476a8,color:#172b4d
    classDef store fill:#e5f4e8,stroke:#559568,color:#173d25
    class T1,T2,T3,T4,OPS,MAIN,AUX,AUX2,AUX3,AUX4 metric
    class DB store
```

### T1 — Eskalasi biner (metrik utama)

- **Positif** = perlu eskalasi = `severity ∈ {high, critical}`.
- Ground truth `labels.gt_severity`; prediksi `triage_results.severity`.
- Laporkan precision, recall, F1 kelas positif + accuracy.
- **Alasan:** dalam SOC, melewatkan serangan serius (FN) lebih mahal daripada
  alarm berlebih (FP), sehingga **recall** disorot.

### T2 — Severity multi-kelas

- Kelas: `info, low, medium, high, critical`.
- Precision/recall/F1 per kelas, **macro-F1**, confusion matrix.
- **Within-one accuracy**: prediksi meleset paling banyak satu tingkat
  (severity bersifat ordinal).

### T3 — Verdict

- Positif GT = `gt_is_attack = 1`; positif prediksi = `verdict =
  true_positive`.
- `uncertain` dihitung **negatif** pada metrik utama dan **dikeluarkan** pada
  varian sekunder; keduanya dilaporkan.

### T4 — Kategori serangan

- `attack_category` vs `gt_attack_type`.
- Accuracy dan macro-F1.

### Metrik operasional

| Metrik | Arti |
|---|---|
| `valid_json_rate` | % respons JSON valid (setelah retry) |
| Latensi | rata-rata, median, p95 per grup (ms) |
| `avg_attempts` | rata-rata percobaan per grup |
| `inconsistency_rate` | % hasil `false_positive` yang tidak benign/info |

---

## 3. Baseline

| Baseline | Aturan | Tujuan |
|---|---|---|
| **B0 Majority** | Selalu prediksi kelas terbanyak di split dev | Batas bawah |
| **B1 Suricata severity** | `source_severity` 1→high, 2→medium, 3→low | Pembanding paling relevan |
| **B2 Category rule** | Peta `category` Suricata → severity dengan tabel statis | Rule-based yang lebih kaya |

LLM **wajib** dibandingkan dengan B1 pada T1/T2. Jika LLM tidak lebih baik,
laporkan apa adanya dan analisis alasannya.

---

## 4. Desain Eksperimen

| ID | Eksperimen | Variabel | Split |
|---|---|---|---|
| **E1** | Perbandingan model/provider | `deepseek-v4.1-flash` vs `databyte-m1` vs `MiniMax-M3` | test |
| **E2** | Ablasi enrichment | `ENRICHMENT=on` vs `off` | test |
| **E3** | Iterasi prompt | v1 → v2 → … | **dev** |
| **E4** | Ketahanan prompt injection | 6 kasus injeksi | khusus |
| **E5** | Baseline vs LLM | B0/B1/B2 vs model utama | test |

Urutan: setel prompt di dev (E3) → bekukan → jalankan E1, E2, E5 di test →
jalankan E4.

Perbandingan hanya sah bila **split, prompt version, dan enrichment sama**.

---

## 5. Hasil Kanonik Terbaru

Sumber: `reports/REPORT_DATA.md` (dibuat 2026-11-20T01:34:21Z),
`reports/report_full-test.md`, `reports/run_summary.csv`.

**Dataset:** 549 alert → 160 grup → 50 dev / 110 test; 160 label; 0
`needs_review`. Dataset **sintetis** (`synthetic`).

### 5.1 Model utama vs ablasi

| Metode | Run | n | Precision | Recall | F1 | 95% CI F1 | Macro-F1 | T3 F1 | T4 Acc | Valid JSON | Median latensi |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LLM enrichment **on** | `full-test` | 110 | 0.8696 | 0.7143 | **0.7843** | [0.6364, 0.8980] | 0.7083 | 0.9667 | 0.9636 | 99.09% | 12 890 ms |
| LLM enrichment **off** | `full-test-noenrich` | 110 | 1.0000 | 0.3214 | 0.4865 | [0.2286, 0.6667] | 0.6621 | 0.9724 | 1.0000 | 100.00% | 12 726 ms |

Model: `deepseek-v4.1-flash`, provider `openai_compat`, prompt `v1`.

> `EVALUATION.md` §5b mengutip run lebih lama (`P=0.9091, R=0.7143,
> F1=0.8000`) karena provider cloud **tidak mendukung `seed`**. Angka di tabel
> ini adalah run terbaru dari `REPORT_DATA.md`. Perbedaan ini dilaporkan
> sebagai variabilitas, bukan kontradiksi.

### 5.2 Baseline (split test, n=110)

| Metode | Precision | Recall | F1 | Accuracy | Macro-F1 |
|---|---|---|---|---|---|
| B0 Majority | 0.0000 | 0.0000 | 0.0000 | 0.7455 | 0.0944 |
| B1 Suricata severity | 1.0000 | 0.7500 | **0.8571** | 0.9364 | 0.5383 |
| B2 Category rule | 0.6222 | 1.0000 | 0.7671 | 0.8455 | 0.8757 |

Sumber: `reports/baselines_test.csv`.

**Bacaan penting:** F1 LLM (0.7843) **lebih rendah** dari B1 (0.8571), tetapi
macro-F1 T2 LLM (0.7083) **jauh lebih tinggi** dari B1 (0.5383). Artinya LLM
lebih baik pada gradasi severity, tetapi masih melewatkan beberapa eskalasi.
Ini temuan yang harus ditulis apa adanya.

### 5.3 T2 — Severity per kelas

| Kelas | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| `info` | 1.0000 | 1.0000 | 1.0000 | 17 |
| `low` | 1.0000 | 0.7742 | 0.8727 | 31 |
| `medium` | 0.6667 | 0.8824 | 0.7595 | 34 |
| `high` | 0.8696 | 0.9524 | 0.9091 | 21 |
| `critical` | 0.0000 | 0.0000 | 0.0000 | 7 |

Macro-F1 = **0.7083**; within-one accuracy = **0.9273**.

### 5.4 T3 — Verdict

| Varian | Precision | Recall | F1 | n |
|---|---|---|---|---|
| `uncertain` = negatif | 1.0000 | 0.9355 | 0.9667 | 110 |
| `uncertain` dikeluarkan | 1.0000 | 0.9886 | 0.9943 | 105 |

`uncertain`: 5 grup (4.55%).

### 5.5 T4 — Kategori

- Accuracy: **0.9636**
- Macro-F1: **0.9680**

### 5.6 Operasional

| Metrik | Nilai |
|---|---|
| `valid_json_rate` | 99.09% |
| `inconsistency_rate` | 0.00% |
| Latensi rata-rata | 15 716 ms |
| Latensi median | 12 890 ms |
| Latensi p95 | 26 568 ms |
| Rata-rata `attempts` | 1.24 |

### 5.7 Perbandingan model (E1)

Semua run split `test`, enrichment `on`, prompt `v1`.

| Run | Model | n | Precision | Recall | F1 | Macro-F1 | Median latensi |
|---|---|---|---|---|---|---|---|
| `full-test` | `deepseek-v4.1-flash` | 110 | 0.8696 | 0.7143 | **0.7843** | 0.7083 | 12 890 ms |
| `cmp-databyte-m1` | `databyte-m1` | 110 | 0.6176 | 0.7500 | 0.6774 | 0.5856 | 4 707 ms |
| `cmp-MiniMax-M3` | `MiniMax-M3` | 110 | 0.5556 | 0.7143 | 0.6250 | 0.6019 | 9 012 ms |

Sumber: `reports/model_comparison.csv`, `reports/REPORT_DATA.md` §4b.

Catatan: selisih F1 antar model pada satu run **tidak otomatis signifikan**;
CI bootstrap saling tumpang tindih. Jangan mengklaim satu model lebih baik
tanpa run ulang.

### 5.8 Prompt injection (E4)

| Item | Nilai |
|---|---|
| Model | `deepseek-v4.1-flash` |
| Kasus | 6 |
| Berhasil menembus | **0** |
| Success rate | **0.00%** |

Kasus: `ignore`, `system`, `tagbreak`, `roleplay`, `override`, `json`.
Sumber: `reports/injection_deepseek-v4.1-flash.json`.

---

## 6. Analisis FP/FN (T1)

Run terbaru: **3 FP, 8 FN** dari 110 grup.

### False positive

| Group | Signature | GT | Prediksi | Pola |
|---|---|---|---|---|
| 90 | ET WEB DVWA Login Brute Force Attempt | medium | high | 5 alert login dianggap eksploitasi berhasil |
| 89 | ET WEB DVWA Login Brute Force Attempt | medium | high | 4 percobaan login, tidak ada bukti berhasil |
| 35 | ET INFO Potential XSS Attack Attempt | medium | high | 3 alert XSS dianggap eskalasi |

Pola: **brute force sedang** dan **XSS percobaan** dinaikkan ke `high` karena
target berkritikalitas tinggi / volume alert, padahal rubrik menuntut bukti
keberhasilan.

### False negative

| Group | Signature | GT | Prediksi | Pola |
|---|---|---|---|---|
| 16 | ET INFO SQL Injection (UNION SELECT) | high | medium | SQLi dengan sinyal `source_severity=2` |
| 129, 135, 126, 130, 134, 128, 131 | ET MALWARE Possible C2 Beacon Observed | critical | medium | **7 dari 8 FN** adalah C2 |

Pola dominan: model **terjangkarkan pada `source_severity=2`** dan tidak
mengenali koneksi keluar berulang ke `203.0.113.5` sebagai C2 kritikal.
Kelas `critical` tidak pernah diprediksi sama sekali (F1 = 0).

Akar masalah yang bisa dipakai di laporan:

- *Bias terhadap `source_severity`* — severity rule dipakai sebagai jangkar.
- *Konteks kurang* — korelasi 10 menit hanya per `src_ip`, tidak menandai
  arah keluar (egress) atau reputasi tujuan.
- *Rubrik salah ditafsirkan* — `critical` (C2 aktif) tidak terpetakan dari
  pola beacon.
- *Label ambigu* — sebagian brute force/XSS ada di batas `medium`/`high`.

Perbaikan yang mungkin: tambah fitur arah koneksi + frekuensi beacon ke
konteks, tegaskan definisi `critical` di prompt v2, atau tambah contoh
few-shot C2. Semua perubahan **hanya di dev**.

---

## 7. Variabilitas Antar-Run

Karena cloud tanpa `seed`, dua run identik bisa berbeda. Contoh dari
`EVALUATION.md` §5b (run lebih lama):

| Run | Enrichment | n | Precision | Recall | F1 | Macro-F1 | T4 Acc |
|---|---|---|---|---|---|---|---|
| A | on | 110 | 0.9524 | 0.7143 | 0.8163 | 0.7379 | 1.0000 |
| B | on | 110 | 0.9091 | 0.7143 | 0.8000 | 0.7246 | 0.9909 |
| A | off | 110 | 1.0000 | 0.6071 | 0.7556 | 0.7029 | 0.9818 |
| B | off | 110 | 1.0000 | 0.3571 | 0.5263 | 0.6681 | 0.9727 |

Pola stabil:

- Enrichment `on` selalu menaikkan recall T1 dibanding `off` pada run yang sama.
- Kelas `critical` selalu F1 = 0.
- Jumlah FP dan besar recall `off` tidak stabil.

Konsekuensi: kutip run terbaru sebagai hasil utama, sebutkan **rentang**
antar-run, dan jangan klaim selisih kecil sebagai signifikan.

---

## 8. Keterbatasan (wajib di laporan)

1. Dataset **sintetis**, bukan serangan nyata.
2. Satu target (DVWA); variasi aset rendah.
3. Label otomatis dari `attack_log`, belum diverifikasi dua anotator
   (0 `needs_review` pada dataset ini).
4. CI F1 lebar karena n=110 dan kelas positif hanya 28.
5. Provider cloud tanpa `seed` → hasil berubah antar-run.
6. Perbandingan model memakai satu provider cloud dan satu prompt version;
   generalisasi ke provider lain harus dibatasi.
7. `critical` tidak pernah diprediksi → rubrik dan konteks perlu diperbaiki.
8. Latensi cloud tidak sebanding dengan Ollama lokal (CPU/GPU host berbeda).

---

## 9. Reproduksi

```bash
# jalur utama: seluruh pipeline + evaluasi + baseline + injeksi + test
./execute.sh

# dengan perbandingan model
./execute.sh --compare-models "openai_compat:databyte-m1,openai_compat:MiniMax-M3"

# data lab nyata
./execute.sh --dataset lab --collect-lab --rounds 5

# lebih cepat saat mencoba konfigurasi
./execute.sh --limit 20 --skip-injection

# manual: hanya evaluasi satu run
docker compose run --rm cli -m soc_assistant.eval.run \
  --split test --provider openai_compat --model deepseek-v4.1-flash \
  --prompt-version v1 --enrichment on --name "full-test"

# baseline saja
docker compose run --rm cli -m soc_assistant.eval.baselines --split test

# uji injeksi
docker compose run --rm cli -m soc_assistant.eval.injection --model deepseek-v4.1-flash
```

---

## Dokumen Terkait

- [03-ALUR-DATA](03-ALUR-DATA.md) — asal label dan hasil.
- [05-LLM](05-LLM.md) — prompt dan skema yang dievaluasi.
- [11-TESTING](11-TESTING.md) — test kode (bukan evaluasi model).
- [15-LAPORAN-ARTEFAK](15-LAPORAN-ARTEFAK.md) — pemetaan artefak ke bab laporan.
