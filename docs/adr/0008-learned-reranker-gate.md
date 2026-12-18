# ADR 0008: Gated Learned Re-Ranker on Public Dev Labels (Prompt 9B)

- **Status:** Accepted (`ranker = "learned"` adopted; subject to manual organiser confirmation M31)
- **Date:** 2026-12-18
- **Supersedes:** None (extends ADR 0006 and ADR 0007 behind `EngineConfig.ranker`)

## Context

Prompt 8 closed the delisted-decoy and posterior-saturation gaps via deterministic rules (`0.4327` dev `precision@20` overall, `0.4466` on the held-out store CV evaluation block), well below the dev ceiling (`~0.867`). Prompt 9B investigates whether a small, deterministic, leakage-safe GBDT re-ranker trained strictly on public `dev_truth.csv` (`dev_labelled` stores only, `date <= 2026-09-02`) beats the rule ranker on unseen stores under an automatic adoption gate.

## Decision

1. **Candidate Pool Generation (`learned_candidate_pool_size`):**
   - Rank positive-stock SKUs (`on_hand > 0` on `D-1`) using the Prompt 8 rule score and keep the top pool. Because top-200 recall fell below `0.90`, `cli.train` automatically raises the pool size to `400`, capturing **0.9290 (21,511 / 23,156)** of `phantom + misplaced` dev rows.
2. **Model Family & Causal Guarantees (`server/engine/learned.py`):**
   - Use native `lightgbm` (`lgb.Dataset` / `lgb.train`) binary ranker (`class_weight=None`, `is_unbalance=False`, `deterministic=True`, `seed=42`) plus a 3-class `predicted_type` head (`phantom`, `misplaced`, `delisted`), serialised as pure JSON (`models/learned_ranker.json`, git-ignored, zero pickle).
   - Both `cli.train` and `cli.submit` call the exact same `build_day_candidate_features()` function using only `<= D-1` observations and master metadata, excluding `store_id`, `sku_id`, `label_split`, and target-day promos (`use_target_day_promo=False`).
   - Confidence is calibrated on out-of-fold margins via Platt logistic regression and documented as `estimated hit chance (calibrated on dev stores)`.
   - Plain-English reasons continue to come exclusively from `engine/reasons.py` templates.
3. **Store-Grouped Validation & Adoption Gate:**
   - Evaluated via 5-fold format-stratified store CV (trained `< 2026-07-26` on training stores with 14-day inner early stopping; scored `>= 2026-07-26` on held-out stores):
     - Rules (Prompt 8): `0.4466 [0.3949, 0.4975]`
     - Learned (LightGBM + Platt): `0.5064 [0.4523, 0.5649]` (`+0.0598 >= max(0.01, half_ci=0.0563)`)
     - Format deltas: `Express +0.0715`, `Hyper +0.0408`, `Market +0.0718` (zero format regression)
   - Therefore `EngineConfig.ranker` defaults to `"learned"`.
4. **Reproducibility & M31 Caveat:**
   - `make submit` trains cleanly on `dev_truth.csv` (`<= min(as_of - 1 day, 2026-09-02)`) whenever `models/learned_ranker.json` is missing (`~87s` on R1 pack).
   - **M31 Organiser Confirmation:** Before final submission, confirm with R1 organisers that training on public `dev_labels`/`dev_truth` is allowed. If disallowed, set `EngineConfig.ranker = "rules"`.

## Consequences

- Both `"rules"` and `"learned"` ranking paths remain tested, causal, and instantly switchable via `EngineConfig.ranker`.
- CI runs `submit --sample` using an isolated `models/sample_learned_ranker.json` without needing `data/raw/`.
