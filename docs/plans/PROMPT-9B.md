# PROMPT-9B Plan: Gated Learned Re-Ranker on Public Dev Labels

1. Inspect `data/raw/README.md`, `holiday_calendar.csv`, `sku_master.csv`, `.gitignore`, and `.importlinter`.
2. Add `lightgbm` (or `scikit-learn` `HistGradientBoostingClassifier`) dependency and pin in `server/pyproject.toml` + `uv.lock`; audit cleanly.
3. Build shared causal (`<= D-1`) candidate selector (top-200 by rules, verify >=90% recall) and feature builder in `server/engine/learned.py` (used identically by training and submission).
4. Train deterministic binary GBDT ranker + 3-class type classifier (`phantom`, `misplaced`, `delisted`) with inner time early stopping and out-of-fold calibration (`Platt` / `isotonic`).
5. Validate via 5-fold store-grouped CV (`train < cutoff` within training stores, score held-out stores later) and check adoption gate (`ranker: rules | learned`).
6. Create `server/cli/train.py` (`make train`), wire `ranker` + clean-clone auto-train into `server/cli/submit.py`, document M31 notice + calibration + `EVIDENCE.md`.
7. Add `server/tests/unit/test_learned_ranker.py` (leakage, as-of equality, no test stores, label-shuffle sanity, determinism, <=20 cap) and `tests_real` gate test.
8. Run `make train`, held-out comparison, `make submit` + `evaluate.py`, and full local CI gates.
