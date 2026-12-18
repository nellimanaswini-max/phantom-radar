# Annual Rupees Recovered — Phantom Radar Impact Arithmetic

- **Dataset:** `R1 official synthetic pack, dev labels` *(synthetic R1 dataset)*
- **SHA-256 (observations):** `23f05dbbad1a74ad291ff80606a8ed28ccaf145ca252417fbf5cb3a992ce9825`
- **Headline Chain Projection (25 stores, ASSUMPTION):** **INR 896,268/year net** (gross recovered INR 1,717,518 minus INR 821,250 check labour; Monte-Carlo p5..p95: **INR -26,391 .. INR 1,135,694**)
- **Measured 13 Dev Stores Only:** **INR 466,059/year net** (gross INR 893,109 minus INR 427,050 check labour; Monte-Carlo p5..p95: **INR -5,268 .. INR 593,150**)

## 1. Exact Arithmetic Formulas

```text
total_checks          = checks_per_store_per_year * n_stores
hit_flags             = total_checks * precision@20
episodes_caught       = min(positive_starts_per_yr * n_stores * similarity_scale,
                            hit_flags / flags_per_caught_episode)
recoverable_days      = max(0, days_without_detection - days_to_first_flag)

recovered_margin_inr  = episodes_caught * recoverable_days * usual_daily_units
                        * unit_margin_inr * (1 - substitution_rate) * recovery_rate
verification_cost_inr = total_checks * (minutes_per_check / 60) * wage_per_hour_inr
net_recovered_inr     = recovered_margin_inr - verification_cost_inr
```

Every check in `total_checks` pays verification labour cost — including false positives and delisted decoys (`false_or_decoy_checks`).

## 2. Worked Example (Real R1 Pack Measurements)

Using out-of-sample 5-fold store-CV `precision@20 = 0.5064` (`DATA`) across **13 dev stores** and scaled to **25 stores** (`ASSUMPTION: similar stores = 1.00x`):

1. **Checks run per year (25 stores):** `7,300` x `25` = **`182,500` checks** (`92,420` hit flags + `90,080` false/decoy checks).
2. **Distinct episodes caught / year (25 stores):** `min(21,050, 92,420 / 14.43)` = **`6,406.8` episodes** (30.4% of `21,050` annualised starts).
3. **Recoverable days saved per caught episode:** `20.51` - `5.62` = **`14.89` days**.
4. **Expected daily margin at stake per episode:** `2.1001` units/day x `INR 16.33`/unit = **`INR 34.29`/day**.
5. **Gross recovered margin (25 stores):** `6,406.78` x `14.89` x `2.1001` x `16.33` x `(1 - 0.25)` x `0.70` = **`INR 1,717,517.86`**.
6. **Verification labour cost (all checks counted):** `182,500` x `(1.50 / 60)` x `INR 180.00` = **`INR 821,250.00`**.
7. **Annual net recovered margin (25 stores):** `INR 1,717,517.86` - `INR 821,250.00` = **`INR 896,267.86`** (`2.09x` gross/cost).

## 3. Input Table (Every Number Tagged `DATA` or `ASSUMPTION`)

| Input | Tag | Value | Unit | Band (Monte-Carlo) | Source / Rationale |
|---|---|---:|---|---|---|
| Positive episode starts / store / year | `DATA` | 842 | episodes / store / year | Fixed (`DATA`) | dev_labels.csv (2729 phantom+misplaced starts / 13 dev stores * 365 / 91 days) |
| Usual pre-episode daily units of caught flagged SKUs | `DATA` | 2.1 | units / day | Fixed (`DATA`) | daily_sales_inventory.parquet (28d positive-stock mean prior to episode) |
| Covariance-clean unit margin (INR / unit) | `DATA` | 16.33 | INR / unit | Fixed (`DATA`) | sku_master.csv rate-weighted E[rate*margin]/E[rate] (unweighted caught mean INR 33.81; 800-SKU catalog mean INR 35.30) |
| Mean episode duration without detection | `DATA` | 20.51 | days | Fixed (`DATA`) | dev_labels.csv (caught phantom+misplaced episode duration start..last) |
| Mean days to first flag with Phantom Radar | `DATA` | 5.62 | days | Fixed (`DATA`) | Backtest / dev predictions matched against dev_labels.csv |
| Model precision@20 | `DATA` | 0.5064 | fraction (0..1) | Fixed (`DATA`) | Out-of-sample 5-fold store-grouped CV (held-out stores >= 2026-07-26) |
| Mean hit flags per distinct caught episode | `DATA` | 14.43 | flags / episode | Fixed (`DATA`) | Dev evaluation (under non-reactive official repeat policy) |
| Public dev labelled store count | `DATA` | 13 | stores | Fixed (`DATA`) | store_master.csv (label_split = dev_labelled) |
| Total chain stores | `DATA` | 25 | stores | Fixed (`DATA`) | store_master.csv (13 dev + 12 hidden-label test stores) |
| Physical shelf checks / store / year | `ASSUMPTION` | 7,300 | checks / store / year | [5200, 7300] | Operational check cadence (up to 20 slots/day * active check days) |
| Associate time per shelf verification check | `ASSUMPTION` | 1.5 | minutes / check | [1, 3] | Operational floor-walk assumption (walk, scan, verify stock) |
| Store associate loaded hourly wage | `ASSUMPTION` | 180 | INR / hour | [120, 260] | Assumed urban Indian retail floor wage rate |
| Customer substitution rate | `ASSUMPTION` | 0.25 | fraction (0..1) | [0.1, 0.45] | Share of shoppers who buy another SKU when shelf is empty |
| Verified shelf recovery rate | `ASSUMPTION` | 0.7 | fraction (0..1) | [0.5, 0.9] | Share of verified positive shelves corrected / reordered promptly |
| Unseen-store similarity factor (13 -> 25 scaling) | `ASSUMPTION` | 1 | multiplier | [0.8, 1.15] | Explicit assumption that the 12 test stores behave like the 13 dev stores |

## 4. Monte-Carlo Range (Assumptions Only)

- Fixed seed: `20260903` | Simulations: `5000` (triangular draws over `ASSUMPTION` bands; `DATA` inputs held fixed).

| Scope | Point Net (INR/yr) | p5 (INR/yr) | p25 (INR/yr) | p50 Median (INR/yr) | p75 (INR/yr) | p95 (INR/yr) | P(Net > 0) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 13 dev stores (measured) | 466,059 | -5,268 | 184,008 | 308,552 | 427,445 | 593,150 | 94.72% |
| 25 stores (chain-scaled, ASSUMPTION) | 896,268 | -26,391 | 341,201 | 578,236 | 812,059 | 1,135,694 | 94.32% |

## 5. One-at-a-Time Sensitivity Table (25-Store Chain)

| Assumption Parameter | Low..High | Net at Low (INR) | Net at Base (INR) | Net at High (INR) | Net Swing (INR) | Outputs Changed |
|---|---|---:|---:|---:|---:|---|
| Minutes per shelf check (`ASSUMPTION`) | 1 .. 3 minutes | 1,170,018 | 896,268 | 75,018 | 1,095,000 | verification_cost, net |
| Verified shelf recovery rate (`ASSUMPTION`) | 0.5 .. 0.9 fraction | 405,548 | 896,268 | 1,386,987 | 981,439 | recovered_margin, net |
| Customer substitution rate (`ASSUMPTION`) | 0.1 .. 0.45 fraction | 1,239,771 | 896,268 | 438,263 | 801,508 | recovered_margin, net |
| Associate hourly wage (`ASSUMPTION`) | 120 .. 260 INR/hr | 1,170,018 | 896,268 | 531,268 | 638,750 | verification_cost, net |
| 13->25 store similarity factor (`ASSUMPTION`) | 0.8 .. 1.15 multiplier | 731,386 | 896,268 | 1,019,929 | 288,543 | unseen-store recovered_margin, net |
| Checks per store per year (`ASSUMPTION`) | 5200 .. 7300 checks/yr | 638,437 | 896,268 | 896,268 | 257,830 | recovered_margin, verification_cost, net |

## 6. Model Variant Comparison (25-Store Chain)

| Model | `precision@20` | Episodes Caught / yr | Gross Margin (INR) | Cost (INR) | Net (INR) |
|---|---:|---:|---:|---:|---:|
| Official baseline.py (N=7) | 0.3965 | 5,016.2 | 1,344,725 | 821,250 | 523,475 |
| Phantom Radar Rules (Prompt 8) | 0.4466 | 5,650.7 | 1,514,828 | 821,250 | 693,578 |
| Phantom Radar Learned (Prompt 9B) | 0.5064 | 6,406.8 | 1,717,518 | 821,250 | 896,268 |

## 7. Methodology & Honest Caveats

- Dataset: R1 official synthetic pack, dev labels (synthetic data; no hidden test labels read).
- Annualisation: 2729 positive starts in 91 days across 13 stores multiplied by 365 / 91 = 4.0110x.
- Margin covariance protection: unit_margin_inr uses rate-weighted E[rate * margin] / E[rate] rather than unweighted mean(rate) * mean(margin) so high-volume/lower-margin items do not inflate estimated INR loss.
- All verification checks are charged labour cost, including false flags and delisted decoys.
- 25-store chain projection scales linearly from the 13 dev_labelled stores under the stated ASSUMPTION that the 12 hidden-label stores behave similarly.
- Monte-Carlo range (5000 draws, seed=20260903) perturbs ONLY ASSUMPTION inputs across their triangular bands; all DATA inputs remain fixed.
