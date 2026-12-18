# PROMPT-9 Plan: Leakage-Free Official Backtest Harness

1. Implement `server/engine/evaluation/runner.py` calling `data/raw/evaluate.py` unmodified via subprocess and parsing stdout + JSON.
2. Implement time-fold (rolling weekly) and 5-fold format-stratified store-grouped splits with strict holdout (`2026-08-13..2026-09-02`) tuning refusal.
3. Implement `server/engine/evaluation/backtest.py` with official `baseline.py` (N=3,5,7,10,14), longest silence, rate x silence, and current engine under identical rules.
4. Compute breakdowns (store, format, label type, weekday, month week-1 vs rest, volume, frozen-stock days) and per-layer ablations.
5. Add two-stage cluster bootstrap 95% CIs (stores, then store-days) around every headline metric.
6. Add `repeat_policy: official | product` (`recheck_days`) to `EngineConfig` / pipeline and generate `docs/LIST_BEHAVIOUR.md`.
7. Create `server/cli/backtest.py`, wire `make backtest`, write `reports/backtest_<commit>_<hash>.md/.json`, and update `docs/EVIDENCE.md`.
8. Add CI tests (`server/tests/unit/test_backtest.py`), `tests_real` parity check, and verify all CI + local gates pass.
