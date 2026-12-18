# ADR 0006: Official R1 Data, Submission Format, and Slot-Filling Policy

- **Status:** Accepted (supersedes provisional [ADR 0005](0005-provisional-submission-format.md))
- **Date:** 2026-12-17
- **Authority:** `data/raw/evaluate.py` and `data/raw/README.md` (TalentAP Mega Hackathon 2026 — R1 *The Phantom Stock-Out Detector*, Saffron Retail Group).

## Decisions

1. **Submission Output Paths & Schema:**
   - Official test predictions (`2026-09-03` → `2026-09-30`, all 25 stores): `submission/R1_predictions.csv` (committed cleanly, excluded from `.gitignore`).
   - Official dev predictions (`2026-06-04` → `2026-09-02`): `reports/R1_predictions_dev.csv`.
   - Exact columns: `date,store_id,sku_id,rank,confidence,reason,predicted_type`.
   - `predicted_type` values strictly restricted to `{"phantom", "misplaced", "delisted", ""}`:
     - `phantom` → `phantom`
     - `misplaced` → `misplaced`
     - `delisted_or_range` → `delisted`
     - `demand_drop`, `data_gap`, `insufficient_evidence` → `""` (retained internally in DB/UI only).
   - CSV formula neutralisation (`=`, `+`, `-`, `@`, `\t`, `\r`) applies strictly to free-text `reason`, never to `store_id` or `sku_id` keys used in truth joins.
2. **Scoring Alignment (`K = 20`):**
   - `evaluate.py` evaluates `hits / 20` over the full `dates × stores` product of `truth`, treating `phantom` and `misplaced` as hits and `delisted` as a miss.
   - `server/engine/evaluation/local_scorer.py` matches `evaluate.py` identically (`hits / 20` fixed denominator, never `min(20, len(preds))`, full episode/row recall, ceiling, delisted share, and stretch `type_accuracy`).
3. **Slot-Filling Exception (`RULES.md` §E31):**
   - Because empty slots in `< 20` row lists still divide `hits` by 20 (`0` score contribution), the official competition export fills all 20 slots whenever ≥ 20 SKUs have positive `on_hand` on `D-1`, assigning honest low confidence scores and honest template reasons to fallback slots.
   - The interactive product list (`candidates` DB / web UI) continues to filter out below-floor slots so store managers are not shown noisy low-confidence filler.
4. **Data Semantics (`<= D-1` strictly):**
   - Real missing `on_hand_eod` readings (6 whole-store feed outages, 4,987 nulls) carry the last known value forward causally from `< D`.
   - Store-days with zero total units sold across the store's SKUs (`19` store-days in the full panel) are classified causally as closed days (`< D`) and add neither silent days nor phantom evidence.
   - History prior to `2026-06-04` (and `test_hidden` stores) is unlabelled, never treated as negative ground truth.
5. **Single Raw Data Setting (`RAW_DATA_DIR`):**
   - Configured once via `RAW_DATA_DIR` (default `./data/raw`), supporting both flat `data/raw/` and packed `data/raw/data/` trees cleanly.
6. **Gated Learned Ranker Rule (`RULES.md` §E33):**
   - Learned rankers are permitted in Phase A behind the strict time-split validation gate (and causal `< D`, no test-truth leakage).

## Consequences

- `make submit` operates directly from `RAW_DATA_DIR` to `submission/R1_predictions.csv` and `reports/R1_predictions_dev.csv` with zero DB, web server, or network dependencies, and supports earlier `--as-of` dataset cutoffs identically.
- Real-data tests and official `evaluate.py` checks live in `make verify-real`; CI remains independent of `data/raw/` via full-panel `Hyper`/`Market`/`Express` synthetic samples.
