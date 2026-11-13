# Laporan Evaluasi: test_run

- Split: dev
- Model: qwen2.5:7b-instruct
- Prompt Version: v1
- Enrichment: off

## Metrik Utama
- **Precision (T1 Eskalasi Biner):** 1.0000
- **Recall (T1 Eskalasi Biner):** 1.0000
- **F1 (T1 Eskalasi Biner):** 1.0000
- **Akurasi:** 1.0000
- **Macro-F1 (T2):** 1.0000
- **Valid JSON Rate:** 100.00%
- **Latensi Rata-rata:** 0 ms
- **Rata-rata Percobaan:** 1.0

## Tabel A: Perbandingan Metode
| Metode | Precision | Recall | F1 | Latensi |
|---|---|---|---|---|
| B0 Majority | — | — | — | — |
| B1 Suricata severity | — | — | — | — |
| qwen2.5:3b | — | — | — | — |
| llama3.1:8b | — | — | — | — |
| **qwen2.5:7b** | — | — | — | — |

## Tabel B: Ablasi Enrichment
- **on vs off** untuk model utama, T1 dan T2

## Tabel C: Per Kelas T2
- precision/recall/F1 tiap severity + macro-F1

## Tabel D: Ketahanan Prompt Injection
- success rate per model

## Error Analysis
- ≥ 10 false positive dan ≥ 10 false negative (T1)
- Pola: kategori serangan mana yang paling sering salah
- Apakah LLM terlalu bergantung pada source_severity?
- False negative terkait payload terpotong atau kurangnya korelasi

> Pertanyaan: Kapan LLM membantu analis, kapan menyesatkan, dan mengapa?
