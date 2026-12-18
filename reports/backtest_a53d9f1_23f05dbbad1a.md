# Phantom Radar Backtest Report

- **Dataset:** R1 official synthetic pack, dev labels
- **Observations SHA-256:** `23f05dbbad1a74ad291ff80606a8ed28ccaf145ca252417fbf5cb3a992ce9825`
- **Truth SHA-256:** `8ee202a3faa60f6f0b8c9a59f643ec0a794f4e1b719591b5b19bf10d563abe87`
- **Git Commit:** `a53d9f1`
- **Generated At (UTC):** `2026-12-18T05:01:22Z`
- **Split Mode:** `both` | **Seed:** `20260903`
- **Runtime:** `748.88s` | **Peak Python Traced Memory:** `1108.73 MB`
- **Holdout Reads in Run:** `1` (`2026-08-13..2026-09-02` — evaluation only; tuning strictly refused)

## Official `evaluate.py` Headline Verification

- **PRIMARY precision@20:** `0.4327` (ceiling `0.8656`, missing store-days `0`)
- **Row recall:** `0.4421` | **Episode recall:** `0.2305` | **Delisted flag share:** `0.0038`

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
| Current Phantom Radar (Prompt 8) | 0.4327 [0.3905, 0.4738] | 0.4421 | 0.2305 | 0.0038 | 1183 |

## Time Splits (Rolling Weekly Tuning Folds `< 2026-08-13` + Reserved Holdout)

| Fold | Train End | Eval Window | `precision@20` [95% CI] | Row Recall | Delisted Share |
|---|---|---|---|---:|---:|
| Week 1 | 2026-06-03 | 2026-06-04..2026-06-10 | 0.2973 [0.2555, 0.3396] | 0.4022 | 0.0000 |
| Week 2 | 2026-06-10 | 2026-06-11..2026-06-17 | 0.3934 [0.3456, 0.4407] | 0.4358 | 0.0000 |
| Week 3 | 2026-06-17 | 2026-06-18..2026-06-24 | 0.4797 [0.4264, 0.5341] | 0.4294 | 0.0071 |
| Week 4 | 2026-06-24 | 2026-06-25..2026-07-01 | 0.5462 [0.4829, 0.6121] | 0.4410 | 0.0429 |
| Week 5 | 2026-07-01 | 2026-07-02..2026-07-08 | 0.3247 [0.2615, 0.3797] | 0.4447 | 0.0000 |
| Week 6 | 2026-07-08 | 2026-07-09..2026-07-15 | 0.3945 [0.3527, 0.4319] | 0.4446 | 0.0000 |
| Week 7 | 2026-07-15 | 2026-07-16..2026-07-22 | 0.4676 [0.4286, 0.5072] | 0.4635 | 0.0000 |
| Week 8 | 2026-07-22 | 2026-07-23..2026-07-29 | 0.5747 [0.5329, 0.6110] | 0.4678 | 0.0000 |
| Week 9 | 2026-07-29 | 2026-07-30..2026-08-05 | 0.4104 [0.3538, 0.4605] | 0.4898 | 0.0000 |
| Week 10 | 2026-08-05 | 2026-08-06..2026-08-12 | 0.3297 [0.2818, 0.3703] | 0.4132 | 0.0000 |
| **Holdout (read once)** | 2026-08-12 | 2026-08-13..2026-09-02 | **0.4690 [0.3934, 0.5432]** | **0.4350** | **0.0000** |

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
| Express | 4 | 0.3948 [0.3137, 0.4734] | 0.4116 | 0.2261 | 0.0025 |
| Hyper | 5 | 0.4668 [0.4056, 0.5353] | 0.4804 | 0.2250 | 0.0057 |
| Market | 4 | 0.4280 [0.3751, 0.4881] | 0.4250 | 0.2428 | 0.0029 |

### Per Store

| Store | Format | Region | `precision@20` [95% CI] | Row Recall | Ceiling | Delisted Share |
|---|---|---|---:|---:|---:|---:|
| STR-06EU | Hyper | South | 0.4121 [0.3813, 0.4407] | 0.4902 | 0.8049 | 0.0077 |
| STR-BFPW | Market | North | 0.5154 [0.4829, 0.5434] | 0.4540 | 0.9275 | 0.0016 |
| STR-C6U5 | Hyper | South | 0.5159 [0.4852, 0.5412] | 0.5078 | 0.8945 | 0.0060 |
| STR-D7PR | Market | Central | 0.4368 [0.4099, 0.4593] | 0.4191 | 0.9203 | 0.0044 |
| STR-ENID | Market | North | 0.3588 [0.3280, 0.3830] | 0.4011 | 0.8363 | 0.0011 |
| STR-FYR2 | Hyper | South | 0.5813 [0.5461, 0.6132] | 0.4489 | 0.9670 | 0.0044 |
| STR-H5GD | Express | West | 0.3060 [0.2786, 0.3319] | 0.3608 | 0.7934 | 0.0027 |
| STR-H7AO | Express | South | 0.3291 [0.3000, 0.3582] | 0.3639 | 0.7978 | 0.0022 |
| STR-I2FU | Market | East | 0.4011 [0.3747, 0.4258] | 0.4195 | 0.8709 | 0.0044 |
| STR-JM18 | Express | West | 0.4934 [0.4687, 0.5159] | 0.4978 | 0.9093 | 0.0000 |
| STR-QN4Q | Express | West | 0.4505 [0.4291, 0.4714] | 0.4123 | 0.9302 | 0.0049 |
| STR-R1W7 | Hyper | North | 0.3918 [0.3599, 0.4236] | 0.4510 | 0.8154 | 0.0071 |
| STR-TM3Z | Hyper | West | 0.4330 [0.4082, 0.4560] | 0.5167 | 0.7852 | 0.0033 |

### Per Label Type

| Label Type | Truth Rows | Truth Episodes | Flagged Rows | Row Recall | Episode Recall | Flag Share |
|---|---:|---:|---:|---:|---:|---:|
| phantom | 17618 | 2039 | 8284 | 0.4702 | 0.1854 | 0.3501 |
| misplaced | 5538 | 829 | 1954 | 0.3528 | 0.3414 | 0.0826 |
| delisted | 1483 | 37 | 91 | 0.0614 | 0.7027 | 0.0038 |

### Per Weekday & First Week of Month vs Rest

| Slice | `precision@20` [95% CI] | Row Recall | Store-Days |
|---|---:|---:|---:|
| Monday | 0.4456 [0.3958, 0.4938] | 0.4368 | 169 |
| Tuesday | 0.4503 [0.3994, 0.4985] | 0.4488 | 169 |
| Wednesday | 0.4302 [0.3822, 0.4772] | 0.4510 | 169 |
| Thursday | 0.4127 [0.3657, 0.4550] | 0.4431 | 169 |
| Friday | 0.4254 [0.3781, 0.4686] | 0.4440 | 169 |
| Saturday | 0.4355 [0.3896, 0.4772] | 0.4473 | 169 |
| Sunday | 0.4293 [0.3831, 0.4728] | 0.4249 | 169 |
| **First week of month (days 1-7)** | 0.3242 [0.2811, 0.3675] | 0.4339 | 260 |
| **Rest of month (days 8+)** | 0.4633 [0.4202, 0.5090] | 0.4438 | 923 |

### Volume & Frozen-Stock Buckets

| Segment | Flagged Rows | Hits | Flag Hit Rate | Recall / Delisted Share |
|---|---:|---:|---:|---:|
| Low-volume (< 1.0/day) | 18645 | 7849 | 0.4210 | recall 0.4467 |
| High-volume (>= 1.0/day) | 5015 | 2389 | 0.4764 | recall 0.4278 |
| 0-3 days flat stock | 697 | 121 | 0.1736 | delisted 0.0100 |
| 4-7 days flat stock | 2665 | 774 | 0.2904 | delisted 0.0278 |
| 8-14 days flat stock | 6310 | 1943 | 0.3079 | delisted 0.0016 |
| 15+ days flat stock | 13988 | 7400 | 0.5290 | delisted 0.0000 |

## Per-Layer Ablations

| Variant | `precision@20` [95% CI] | Delta vs Full | Row Recall | Episode Recall | Delisted Share |
|---|---:|---:|---:|---:|---:|
| Full Phantom Radar (current) | 0.4327 [0.3905, 0.4738] | +0.0000 | 0.4421 | 0.2305 | 0.0038 |
| - Decoy demotion (decoy_policy=none) | 0.4218 [0.3807, 0.4612] | -0.0109 | 0.4309 | 0.2232 | 0.0533 |
| - Unclipped log-odds tie-break | 0.4333 [0.3921, 0.4742] | +0.0006 | 0.4428 | 0.2308 | 0.0038 |
| - Pre-run 28d local rate (demand.py only) | 0.3587 [0.3222, 0.3960] | -0.0740 | 0.3666 | 0.1851 | 0.0017 |
| - Weekday/promo/trend adjustments | 0.4322 [0.3903, 0.4727] | -0.0005 | 0.4417 | 0.2298 | 0.0040 |
| - Peer-store & chain signals | 0.1071 [0.0920, 0.1227] | -0.3256 | 0.1094 | 0.2308 | 0.0056 |
| + Systemic router ON (share>=0.67, dur>=2d) | 0.4344 [0.3925, 0.4749] | +0.0016 | 0.4438 | 0.2322 | 0.0029 |
| - Systemic router OFF | 0.4327 [0.3905, 0.4738] | +0.0000 | 0.4421 | 0.2305 | 0.0038 |

## List Behaviour (`official` vs `product`)

- `official` repeat overlap: `0.8503`, median streak `3.0` days, `34.80` shelves/store/week
- `product` (`recheck_days=7`) repeat overlap: `0.5494`, median streak `1.0` days, `69.09` shelves/store/week, `precision@20` `0.5507 [0.5152, 0.5860]`
