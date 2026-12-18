# Learned Re-Ranker Validation & Gate Report

- **Dataset:** `R1 official synthetic pack, dev labels`
- **Training Time:** `86.93s`
- **Candidate Pool Size:** `400` (recall in pool: `0.9290`, 21511/23156; initial top-200 recall: `0.8184`)
- **Split Design:** 5-fold format-stratified store CV (`train < 2026-07-26` on train stores; evaluate held-out stores on `>= 2026-07-26`)
- **Gate Decision:** `ranker=learned` (`adopted=True`, reason: diff=+0.0598 >= max(0.01, half_ci=0.0563)=0.0563 and worst_format_delta=+0.0000 >= -0.01)

## Held-Out Stores Comparison (Identical Store-Days, 95% Cluster Bootstrap CI)

| Ranker | `precision@20` [95% CI] | Row Recall | Episode Recall | Delisted Share | Type Accuracy |
|---|---:|---:|---:|---:|---:|
| Rules (Prompt 8) | 0.4466 [0.3949, 0.4975] | 0.4448 | 0.2597 | 0.0000 | 0.7874 |
| Learned (LightGBM + Platt) | 0.5064 [0.4523, 0.5649] | 0.5043 | 0.3361 | 0.0005 | 0.7760 |

## Per-Format Held-Out Comparison

| Format | Rules `p@20` | Learned `p@20` | Delta |
|---|---:|---:|---:|
| Express | 0.3955 | 0.4670 | +0.0715 |
| Hyper | 0.4849 | 0.5256 | +0.0408 |
| Market | 0.4500 | 0.5218 | +0.0718 |

## Out-of-Fold Probability Calibration (`estimated hit chance (calibrated on dev stores)`)

| Decile | Rows | Mean Predicted Prob | Empirical Hit Rate |
|---|---:|---:|---:|
| 1 | 19439 | 0.0035 | 0.0043 |
| 2 | 19439 | 0.0054 | 0.0055 |
| 3 | 19439 | 0.0073 | 0.0072 |
| 4 | 19439 | 0.0095 | 0.0088 |
| 5 | 19439 | 0.0122 | 0.0142 |
| 6 | 19439 | 0.0161 | 0.0169 |
| 7 | 19439 | 0.0217 | 0.0228 |
| 8 | 19439 | 0.0315 | 0.0316 |
| 9 | 19439 | 0.0548 | 0.0568 |
| 10 | 19439 | 0.3277 | 0.3217 |
