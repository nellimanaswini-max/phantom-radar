# List Behaviour & Manager Usability Report

- **Dataset:** `R1 official synthetic pack, dev labels` (`sha256:23f05dbbad1a`)
- **Window:** Dev `2026-06-04..2026-09-02` (13 `dev_labelled` stores, 1,183 store-days)
- **Official vs Product Policy (`RULES.md` §E31 / Prompt 9 T6):**
  - `repeat_policy: official` keeps persistent unfixed shelves listed so `evaluate.py`
    (`hits / 20`, non-reactive truth labels) scores full episode persistence.
  - `repeat_policy: product` (`recheck_days=7`) rotates shelves marked
    clean by a store manager out of the daily top-20 for `recheck_days` days.

## Official vs Product Policy Comparison

| Metric | `official` (export) | `product` (`recheck=7d`) |
|---|---:|---:|
| Mean `precision@20` [95% cluster CI] | 0.4344 [0.3925, 0.4749] | 0.5507 [0.5152, 0.5860] |
| Row recall | 0.4438 | 0.5627 |
| Episode recall | 0.2322 | 0.3013 |
| Flags spent on `delisted` | 0.0029 | 0.0017 |
| Yesterday-to-today overlap share | 0.8452 | 0.5494 |
| Consecutive days listed (med / p75 / p90) | 3.0 / 6.0 / 15.8 | 1.0 / 1.0 / 1.0 |
| Distinct shelves checked / store / week | 35.41 | 69.09 |
| Share of hits repeat vs new episode | 0.9321 vs 0.0648 | 0.9282 vs 0.0663 |
| First-time flag hit rate | 0.1798 (698/3883) | 0.0868 (936/10781) |
| Repeat flag hit rate | 0.4844 (9579/19777) | 0.9417 (12094/12843) |

## Interpretation

- Under `official` mode, persistent phantom shelves stay ranked while unfixed (yielding
  `0.4844` hit rate on repeats and `3.0`
  median consecutive days listed).
- Under `product` mode (`recheck_days=7`), rotating verified-clean shelves
  cuts repeated checks of false alarms and increases unique shelf coverage per week.
