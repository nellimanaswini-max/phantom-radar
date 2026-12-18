# Phantom Radar — Official R1 Scorer Contract (`evaluate.py`)

> **Status:** `VERIFIED` — Confirmed directly from [data/raw/evaluate.py](../data/raw/evaluate.py) and [data/raw/README.md](../data/raw/README.md). Replaced provisional ADR 0005 with [ADR 0006](adr/0006-r1-official-contract-and-slot-filling.md).

---

## 1. Official Invocation

```bash
python data/raw/evaluate.py --submission reports/R1_predictions_dev.csv --truth data/raw/data/dev_truth.csv --out reports/r1_dev_score.json
```

`data/raw/evaluate.py` is never modified.

---

## 2. Verified Submission CSV Contract

- **Test output (`make submit`):** `submission/R1_predictions.csv` covering `2026-09-03` → `2026-09-30` across all 25 stores.
- **Dev check output (`make submit`):** `reports/R1_predictions_dev.csv` covering `2026-06-04` → `2026-09-02`.
- **As-of support:** If main data ends earlier, emits every window date `D` for which `D - 1` exists.
- **Exact columns:** `date,store_id,sku_id,rank,confidence,reason,predicted_type`
  - `date`: strict `YYYY-MM-DD`
  - `store_id`, `sku_id`: non-blank exact catalog IDs (never modified by CSV formula escaping)
  - `rank`: integer `1..20`, unique within each `(date, store_id)`
  - `confidence`: float in `[0.0, 1.0]`
  - `reason`: single-line plain-English explanation (CSV-formula-neutralised if leading prefix matches `= + - @`)
  - `predicted_type` (optional stretch column): strictly one of `phantom`, `misplaced`, `delisted`, or blank `""`.
- **No duplicate `(date, store_id, sku_id)` rows**; at most `20` rows per `(date, store_id)`.

---

## 3. Scoring Rules & Exact Parity (`local_scorer.py`)

- **Scored universe:** Full Cartesian product of all unique `(date, store_id)` pairs in the truth file (`1,183` store-days for dev: `91` dates × `13` `dev_labelled` stores). Out-of-scope dates/stores are ignored.
- **Hits & decoys:**
  - `POSITIVE_TYPES = ("phantom", "misplaced")` → counted as hits.
  - `DECOY_TYPES = ("delisted",)` → counted as misses (`share_of_flags_on_delisted_decoys` reported).
- **Primary score (`precision@20`):** Mean of `hits / 20` across all scored store-days (fixed `K = 20` denominator; `< 20` rows or missing store-days still divide by 20, so slot-filling to 20 whenever `>= 20` positive-stock SKUs exist on `D - 1` is active for official exports per ADR 0006).
- **Reported metrics:** `ceiling_precision_at_20`, `row_recall`, `episode_recall`, `share_of_flags_on_delisted_decoys`, `type_accuracy`, `n_store_days_missing`.

---

## 4. Official Baseline Benchmark on `dev_truth.csv` (Verified)

Command run on `data/raw/baseline/baseline.py` + `data/raw/evaluate.py`:

```text
Scored store-days          : 1183 (91 dates x 13 stores)
PRIMARY  precision@20       : 0.3965   (0..1, higher is better)
  best possible (ceiling)  : 0.8656
Row recall                 : 0.4051  (9381 of 23156 positive rows)
Episode recall             : 0.1991  (of 2868 positive episodes)
Flags spent on delisted    : 0.0520
```
