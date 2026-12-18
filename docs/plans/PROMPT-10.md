# Plan: PROMPT 10 — Rupee-Impact Calculator

1. Inspect `docs/LIST_BEHAVIOUR.md`, `reports/backtest_*.md`, `reports/learned_ranker_validation.json`, and `data/raw/data/` schemas/stats.
2. Create pure deterministic `server/engine/impact.py` with `DATA` and `ASSUMPTION`-tagged inputs (`positive_episode_starts_per_store_year`, `usual_daily_units`, `unit_margin_inr`, `unflagged_episode_days`, `days_to_first_flag`, `precision_at_20`, `checks_per_store_per_year`, `minutes_per_check`, `wage_per_hour_inr`, `substitution_rate`, `recovery_rate`, `total_stores`).
3. Implement exact arithmetic: `recovered = episodes_caught * recoverable_days * daily_units * margin * (1 - substitution) * recovery`, `cost = checks * (minutes/60) * wage`, `net = recovered - cost` (counting every check including false/delisted).
4. Add fixed-seed Monte-Carlo simulation strictly over assumption bands (never over `DATA` inputs) and one-at-a-time sensitivity analysis, plus explicit 13-to-25 store scaling disclosure.
5. Add `server/cli/impact.py` (`make impact`) to compute dev pack metrics directly via DuckDB/pandas and write `docs/IMPACT.md` + `reports/impact.json` + update `docs/EVIDENCE.md`.
6. Write property tests in `server/tests/property/test_impact.py`, add real-pack check in `server/tests_real/test_r1_real.py`, and run the full local CI + `verify-real` gates.
