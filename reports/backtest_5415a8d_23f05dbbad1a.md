# Phantom Radar Backtest Report

- **Dataset:** R1 official synthetic pack, dev labels
- **Observations SHA-256:** `23f05dbbad1a74ad291ff80606a8ed28ccaf145ca252417fbf5cb3a992ce9825`
- **Truth SHA-256:** `8ee202a3faa60f6f0b8c9a59f643ec0a794f4e1b719591b5b19bf10d563abe87`
- **Git Commit:** `5415a8d`
- **Generated At (UTC):** `2026-12-18T06:19:15Z`
- **Split Mode:** `both` | **Seed:** `20260903`
- **Runtime:** `1400.54s` | **Peak Python Traced Memory:** `1212.04 MB`
- **Holdout Reads in Run:** `1` (`2026-08-13..2026-09-02` — evaluation only; tuning strictly refused)

## Official `evaluate.py` Headline Verification

- **PRIMARY precision@20:** `0.4344` (ceiling `0.8656`, missing store-days `0`)
- **Row recall:** `0.4438` | **Episode recall:** `0.2322` | **Delisted flag share:** `0.0029`

## Baselines Comparison (Identical As-Of Data & Scorer, 95% Cluster Bootstrap CI)

| Model / Rule | `precision@20` [95% CI] | Row Recall | Episode Recall | Delisted Share | Store-Days |
|---|---:|---:|---:|---:|---:|
| Official baseline.py (N=7) | 0.3965 [0.3527, 0.4399] | 0.4051 | 0.1991 | 0.0520 | 1183 |
| Official baseline.py (N=3) | 0.3988 [0.3570, 0.4437] | 0.4075 | 0.2085 | 0.0551 | 1183 |
| Official baseline.py (N=5) | 0.3982 [0.3560, 0.4429] | 0.4068 | 0.2040 | 0.0542 | 1183 |
| Official baseline.py (N=10) | 0.3883 [0.3475, 0.4301] | 0.3967 | 0.1953 | 0.0482 | 1183 |
| Official baseline.py (N=14) | 0.3617 [0.3271, 0.3997] | 0.3695 | 0.1768 | 0.0433 | 1183 |
| Heuristic: Longest silence (on_hand > 0) | 0.3328 [0.3007, 0.3664] | 0.3401 | 0.1593 | 0.0377 | 1183 |
| Heuristic: rate x silence (N >= 1) | 0.3954 [0.3539, 0.4401] | 0.4040 | 0.2096 | 0.0553 | 1183 |
| Current Phantom Radar (Prompt 8) | 0.4344 [0.3925, 0.4749] | 0.4438 | 0.2322 | 0.0029 | 1183 |

## Time Splits (Rolling Weekly Tuning Folds `< 2026-08-13` + Reserved Holdout)

| Fold | Train End | Eval Window | `precision@20` [95% CI] | Row Recall | Delisted Share |
|---|---|---|---|---:|---:|
| Week 1 | 2026-06-03 | 2026-06-04..2026-06-10 | 0.2978 [0.2549, 0.3396] | 0.4030 | 0.0000 |
| Week 2 | 2026-06-10 | 2026-06-11..2026-06-17 | 0.3890 [0.3423, 0.4330] | 0.4309 | 0.0000 |
| Week 3 | 2026-06-17 | 2026-06-18..2026-06-24 | 0.4780 [0.4236, 0.5330] | 0.4279 | 0.0071 |
| Week 4 | 2026-06-24 | 2026-06-25..2026-07-01 | 0.5533 [0.4862, 0.6220] | 0.4468 | 0.0308 |
| Week 5 | 2026-07-01 | 2026-07-02..2026-07-08 | 0.3247 [0.2632, 0.3786] | 0.4447 | 0.0000 |
| Week 6 | 2026-07-08 | 2026-07-09..2026-07-15 | 0.3984 [0.3549, 0.4374] | 0.4489 | 0.0000 |
| Week 7 | 2026-07-15 | 2026-07-16..2026-07-22 | 0.4709 [0.4302, 0.5121] | 0.4668 | 0.0000 |
| Week 8 | 2026-07-22 | 2026-07-23..2026-07-29 | 0.5775 [0.5341, 0.6154] | 0.4700 | 0.0000 |
| Week 9 | 2026-07-29 | 2026-07-30..2026-08-05 | 0.4126 [0.3549, 0.4626] | 0.4925 | 0.0000 |
| Week 10 | 2026-08-05 | 2026-08-06..2026-08-12 | 0.3308 [0.2829, 0.3714] | 0.4146 | 0.0000 |
| **Holdout (read once)** | 2026-08-12 | 2026-08-13..2026-09-02 | **0.4712 [0.3947, 0.5456]** | **0.4370** | **0.0000** |

## Store-Grouped 5-Fold CV (Format-Stratified, Train-Only Peers)

**Pooled Out-of-Store `precision@20`:** `0.4344 [0.3923, 0.4753]` (row recall `0.4438`, episode recall `0.2312`, delisted `0.0038`)

| Fold | Eval Stores | Format Counts | `precision@20` [95% CI] | Row Recall | Episode Recall | Delisted Share |
|---|---|---|---:|---:|---:|---:|
| Fold 1 | STR-C6U5, STR-D7PR, STR-H5GD | {'Express': 1, 'Hyper': 1, 'Market': 1} | 0.4205 [0.3106, 0.5136] | 0.4340 | 0.2235 | 0.0044 |
| Fold 2 | STR-ENID, STR-FYR2, STR-H7AO | {'Express': 1, 'Hyper': 1, 'Market': 1} | 0.4236 [0.3286, 0.5758] | 0.4108 | 0.2334 | 0.0024 |
| Fold 3 | STR-I2FU, STR-JM18, STR-R1W7 | {'Express': 1, 'Hyper': 1, 'Market': 1} | 0.4311 [0.3877, 0.4888] | 0.4593 | 0.2275 | 0.0035 |
| Fold 4 | STR-QN4Q, STR-TM3Z | {'Express': 1, 'Hyper': 1} | 0.4431 [0.4245, 0.4610] | 0.4590 | 0.2489 | 0.0038 |
| Fold 5 | STR-06EU, STR-BFPW | {'Hyper': 1, 'Market': 1} | 0.4673 [0.4041, 0.5299] | 0.4730 | 0.2254 | 0.0052 |

## Breakdowns (Current Engine)

### Per Store Format

| Format | Stores | `precision@20` [95% CI] | Row Recall | Episode Recall | Delisted Share |
|---|---:|---:|---:|---:|---:|
| Express | 4 | 0.3946 [0.3137, 0.4735] | 0.4114 | 0.2261 | 0.0014 |
| Hyper | 5 | 0.4701 [0.4124, 0.5368] | 0.4838 | 0.2281 | 0.0049 |
| Market | 4 | 0.4294 [0.3750, 0.4899] | 0.4264 | 0.2440 | 0.0019 |

### Per Store

| Store | Format | Region | `precision@20` [95% CI] | Row Recall | Ceiling | Delisted Share |
|---|---|---|---:|---:|---:|---:|
| STR-06EU | Hyper | South | 0.4192 [0.3862, 0.4478] | 0.4987 | 0.8049 | 0.0071 |
| STR-BFPW | Market | North | 0.5181 [0.4841, 0.5467] | 0.4564 | 0.9275 | 0.0022 |
| STR-C6U5 | Hyper | South | 0.5099 [0.4769, 0.5363] | 0.5019 | 0.8945 | 0.0055 |
| STR-D7PR | Market | Central | 0.4390 [0.4126, 0.4626] | 0.4212 | 0.9203 | 0.0027 |
| STR-ENID | Market | North | 0.3577 [0.3280, 0.3835] | 0.3999 | 0.8363 | 0.0000 |
| STR-FYR2 | Hyper | South | 0.5835 [0.5472, 0.6154] | 0.4506 | 0.9670 | 0.0033 |
| STR-H5GD | Express | West | 0.3060 [0.2786, 0.3319] | 0.3608 | 0.7934 | 0.0016 |
| STR-H7AO | Express | South | 0.3291 [0.3000, 0.3582] | 0.3639 | 0.7978 | 0.0005 |
| STR-I2FU | Market | East | 0.4027 [0.3764, 0.4269] | 0.4213 | 0.8709 | 0.0027 |
| STR-JM18 | Express | West | 0.4934 [0.4687, 0.5159] | 0.4978 | 0.9093 | 0.0000 |
| STR-QN4Q | Express | West | 0.4500 [0.4280, 0.4703] | 0.4118 | 0.9302 | 0.0033 |
| STR-R1W7 | Hyper | North | 0.3989 [0.3665, 0.4313] | 0.4592 | 0.8154 | 0.0060 |
| STR-TM3Z | Hyper | West | 0.4390 [0.4159, 0.4615] | 0.5239 | 0.7852 | 0.0027 |

### Per Label Type

| Label Type | Truth Rows | Truth Episodes | Flagged Rows | Row Recall | Episode Recall | Flag Share |
|---|---:|---:|---:|---:|---:|---:|
| phantom | 17618 | 2039 | 8303 | 0.4713 | 0.1873 | 0.3509 |
| misplaced | 5538 | 829 | 1974 | 0.3564 | 0.3426 | 0.0834 |
| delisted | 1483 | 37 | 69 | 0.0465 | 0.6757 | 0.0029 |

### Per Weekday & First Week of Month vs Rest

| Slice | `precision@20` [95% CI] | Row Recall | Store-Days |
|---|---:|---:|---:|
| Monday | 0.4453 [0.3961, 0.4947] | 0.4365 | 169 |
| Tuesday | 0.4512 [0.4003, 0.4997] | 0.4497 | 169 |
| Wednesday | 0.4317 [0.3846, 0.4769] | 0.4525 | 169 |
| Thursday | 0.4133 [0.3668, 0.4544] | 0.4438 | 169 |
| Friday | 0.4284 [0.3802, 0.4716] | 0.4471 | 169 |
| Saturday | 0.4385 [0.3923, 0.4799] | 0.4503 | 169 |
| Sunday | 0.4322 [0.3855, 0.4763] | 0.4278 | 169 |
| **First week of month (days 1-7)** | 0.3258 [0.2819, 0.3698] | 0.4359 | 260 |
| **Rest of month (days 8+)** | 0.4650 [0.4224, 0.5097] | 0.4454 | 923 |

### Volume & Frozen-Stock Buckets

| Segment | Flagged Rows | Hits | Flag Hit Rate | Recall / Delisted Share |
|---|---:|---:|---:|---:|
| Low-volume (< 1.0/day) | 18571 | 7868 | 0.4237 | recall 0.4478 |
| High-volume (>= 1.0/day) | 5089 | 2409 | 0.4734 | recall 0.4313 |
| 0-3 days flat stock | 734 | 126 | 0.1717 | delisted 0.0095 |
| 4-7 days flat stock | 2744 | 791 | 0.2883 | delisted 0.0193 |
| 8-14 days flat stock | 6427 | 1973 | 0.3070 | delisted 0.0014 |
| 15+ days flat stock | 13755 | 7387 | 0.5370 | delisted 0.0000 |

## Per-Layer Ablations

| Variant | `precision@20` [95% CI] | Delta vs Full | Row Recall | Episode Recall | Delisted Share |
|---|---:|---:|---:|---:|---:|
| Full Phantom Radar (current) | 0.4344 [0.3925, 0.4749] | +0.0000 | 0.4438 | 0.2322 | 0.0029 |
| - Decoy demotion (decoy_policy=none) | 0.4275 [0.3860, 0.4672] | -0.0069 | 0.4368 | 0.2277 | 0.0335 |
| - Unclipped log-odds tie-break | 0.4346 [0.3936, 0.4749] | +0.0002 | 0.4440 | 0.2319 | 0.0029 |
| - Pre-run 28d local rate (demand.py only) | 0.3650 [0.3265, 0.4029] | -0.0694 | 0.3729 | 0.1907 | 0.0015 |
| - Weekday/promo/trend adjustments | 0.4322 [0.3903, 0.4727] | -0.0021 | 0.4417 | 0.2298 | 0.0040 |
| - Peer-store & chain signals | 0.1071 [0.0920, 0.1227] | -0.3273 | 0.1094 | 0.2308 | 0.0056 |
| + Systemic router ON (share>=0.67, dur>=2d) | 0.4344 [0.3925, 0.4749] | +0.0000 | 0.4438 | 0.2322 | 0.0029 |
| - Systemic router OFF | 0.4327 [0.3905, 0.4738] | -0.0016 | 0.4421 | 0.2305 | 0.0038 |

## List Behaviour (`official` vs `product`)

- `official` repeat overlap: `0.8452`, median streak `3.0` days, `35.41` shelves/store/week
- `product` (`recheck_days=7`) repeat overlap: `0.5494`, median streak `1.0` days, `69.09` shelves/store/week, `precision@20` `0.5507 [0.5152, 0.5860]`

## Detectability & Blind-Spot Coverage (14-Day Window)

- **Coverage statement:** Coverage only (not an empirical detection claim): 7556/10400 (72.7%) SKU-store pairs can mathematically reach the listing floor within 14 silent days; 2844 blind-spot pair(s) require cycle counting.
- **Detectable within 14 days:** `7556/10400` (`0.7265`)
- **Blind-spot SKU-store pairs:** `2844` (`0.2735`)
- **Median days-to-detect (detectable pairs):** `5.0`
