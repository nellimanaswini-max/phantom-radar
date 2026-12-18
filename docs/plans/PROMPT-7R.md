# PROMPT-7R Plan — Official R1 alignment (Prompts 1–7)

1. Verified `data/raw/` holds `README.md`, `evaluate.py`, `baseline/baseline.py`, and all 7 data CSV/Parquet files; recorded official baseline dev score (`precision@20 = 0.3965`).
2. Add `RAW_DATA_DIR` setting; update `RULES.md` (E31 official slot filling + E33 Phase A gated learner) and record ADR 0006 replacing provisional ADR 0005.
3. Add schema mappings (`on_hand_eod`, `_inr`, master fields), nullable DB columns via Alembic migration `0002`, and fix `cli/profile.py` for `on_hand_eod`.
4. Implement vectorised DuckDB/PyArrow role-based ingest in `seed_real.py` / `ingest/pipeline.py` (observations Parquet only; masters + calendars by role; skip samples/truth).
5. Add causal D-1 `on_hand_eod` carry-forward, causal closed store-day immunity (`units_sold == 0` whole store), official `predicted_type` mapper, and `official_slot_fill` mode.
6. Implement standalone DB-free `cli/submit.py` writing `submission/R1_predictions.csv` (test) and `reports/R1_predictions_dev.csv` (dev) with `--as-of` truncation support.
7. Align `local_scorer.py` (`hits/20`, `phantom`+`misplaced` positives, `delisted` miss, episode recall) and align `seed_synthetic.py` + CI sample + `Makefile` `verify-real`.
8. Write unit/integration/verify-real tests, mark `DATA_CONTRACT.md` & `SCORER.md` `VERIFIED`, update `README.md`/`problem_statement.md`/`.gitignore`, run all gates & `evaluate.py`.
