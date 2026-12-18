# Phantom Radar — Official R1 Data Contract

> **Status:** `VERIFIED` — Profiled directly from the official R1 pack (`RAW_DATA_DIR=./data/raw`) via `make profile`; see [reports/data_profile.md](../reports/data_profile.md) for SHA-256 fingerprints and column stats.

---

## 1. Provided Files & Role Mapping (`data/raw/` / `data/raw/data/`)

| File | Rows | Role | How Used |
|---|---:|---|---|
| `daily_sales_inventory.parquet` | 7,970,112 | **Observations** | **Only** file ingested as daily store-SKU observations (`2025-04-01`..`2026-09-30`, 548 days, 25 stores, 800 SKUs, 14,544 stocked pairs). |
| `store_master.csv` | 25 | **Store master** | Loaded into `stores` (`store_format`, `size_sqft`, `city`, `state`, `city_tier`, `region`, `opening_date`, `label_split`). |
| `sku_master.csv` | 800 | **SKU catalog** | Loaded into `skus` (`sku_name`, `category`, `sub_category`, `brand`, `pack_size`, `unit_price_inr`, `unit_cost_inr`, `unit_margin_inr`, `shelf_life_class`, `case_pack`). |
| `promotion_calendar.csv` | 1,789 | **Promo metadata** | Archived and written to `promotions_real.parquet` (`on_promo` in main Parquet is already pre-joined). |
| `holiday_calendar.csv` | 27 | **Holiday calendar** | Archived and written to `holidays_real.parquet` (national/regional Indian festivals). |
| `dev_labels.csv` / `dev_truth.csv` | 2,905 / 24,639 | **Dev evaluation ONLY** | Public labels for 13 `dev_labelled` stores (`2026-06-04`..`2026-09-02`). **Never** ingested as observations; used strictly by `evaluate.py` / `local_scorer.py`. |
| `daily_sales_inventory_sample_2stores.csv` | 110,400 | **Skipped** | 2-store subset of main Parquet; **never** ingested alongside main Parquet (would duplicate rows). |
| `sample_submission.csv` | 14,000 | **Format sample** | Reference CSV shape only; **never** ingested. |
| `evaluate.py` & `baseline/baseline.py` | — | **Official tools** | Run unmodified for scoring & reference benchmarking. |

---

## 2. Canonical Schemas

### 2.1 Daily Observations (`daily_sales_inventory.parquet` → `observations_real.parquet`)

Grain: full panel — one row per `(date, store_id, sku_id)` across 14,544 active pairs × 548 days (`0` duplicate keys, `0` negative values).

| Source Column | Canonical Field | Type | Unit | Nullable | Rules |
|---|---|---|---|---|---|
| `date` | `date` | `TIMESTAMP_NS` → `DATE` | ISO date | No | Only `date <= D - 1` readable for day `D`. |
| `store_id` | `store_id` | `VARCHAR` | Identifier | No | Joins `store_master.csv` (`STR-XXXX`). |
| `sku_id` | `sku_id` | `VARCHAR` | Identifier | No | Joins `sku_master.csv` (`SKU-XXXXXX`). |
| `units_sold` | `units_sold` | `SMALLINT` → `DOUBLE` | Units | No | Non-negative in R1; negative returns in generic ingest stay non-evidence. |
| `on_hand_eod` | `on_hand` | `INTEGER` → `DOUBLE` | Units | **Yes** (4,987 nulls) | End-of-day system stock; causally forward-filled on feed outages (`< D`). |
| `on_promo` | `on_promo` | `TINYINT` → `BOOLEAN` | Flag | No | `1` when active promo covers `(store, sku, date)`. |

### 2.2 Master Metadata (`stores` and `skus` DB Tables)

- `stores`: `store_id`, `name` (`store_name`), `store_format` (`format`: `Hyper`/`Market`/`Express`), `size_sqft`, `city`, `state`, `city_tier` (1/2/3), `region`, `opening_date`, `label_split` (`dev_labelled`/`test_hidden`).
- `skus`: `sku_id`, `name` (`sku_name`), `category`, `sub_category`, `brand`, `pack_size`, `unit_price` (`unit_price_inr`), `unit_cost` (`unit_cost_inr`), `unit_margin` (`unit_margin_inr`), `shelf_life_class`, `case_pack`.

---

## 3. Mandatory Semantics (`<= D - 1` Only)

1. **Missing `on_hand_eod` (Feed outages):** 4,987 nulls (including 6 whole-store outage days) carry the last valid `on_hand_eod` value forward causally from `< D`.
2. **Closed store-days:** Full panel includes 19 store-days where every SKU in the store sold `0` units; detected causally (`>= 10` recorded SKUs all having `units_sold == 0`) and treated as non-evidence (hazard-only transition, no silent-day increment).
3. **Stock-out immunity:** `on_hand <= 0` (2.2052% of rows) resets filter suspicion and never counts as phantom evidence.
4. **Missing rows & returns:** Unrecorded rows (sparse fixtures) and negative sales remain non-evidence (`no record != zero`).
5. **Unlabelled periods:** History before `2026-06-04` and all `test_hidden` store-days are unlabelled (never treated as negative truth).
