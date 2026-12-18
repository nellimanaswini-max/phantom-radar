# PROMPT 6 Plan — Suspicion filter and causality tests

1. Add HMM filter parameters (`filter_daily_hazard`, `filter_initial_prior`, bounds) to `server/engine/config.py`.
2. Implement `server/engine/filter.py` as pure vectorized log-odds HMM (`FilterDayState`, `step_filter_day`, `run_filter_replay`) with JSON serialisation.
3. Ensure sales (`units_sold > 0`) and stock-outs (`on_hand <= 0`) reset state; missing/closed/returns add hazard only; silent positive-stock days add NegBin LLR.
4. Create `server/engine/pipeline.py` combining `demand.py` and `filter.py` into daily capped (`<= 20`) ranked candidates with plain-English reasons.
5. Wire `server/cli/detect_basic.py` to call `engine.pipeline.run_store_pipeline` and persist `candidates` plus serialised `filter_state`.
6. Create `server/tests/causality/test_causality.py` proving causality, incremental==replay, no-record monotonicity, and zero-stock safety.
7. Run `pytest tests/causality -v`, `ruff`, `lint-imports`, `mypy --strict`, full `pytest`, `check_ci.py`, web checks, and `cli.submit`.
