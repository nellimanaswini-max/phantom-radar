# Plan — Prompt 5: Expected demand

1. Read existing `server/engine/baseline.py` and `server/cli/detect_basic.py` (`T0`).
2. Create `server/engine/config.py` with `EngineConfig` holding all hyperparameters and defaults (`T4`).
3. Implement `server/engine/demand.py` (pure NumPy/Python, no I/O, no clocks):
   - Pass 1 (`ChainSignalAccumulator`) computes per-SKU chain totals and per-format weekday totals one store at a time (`T5`).
   - Pass 2 (`estimate_store_demand`) refits every `N = config.refit_interval_days` using past data `< t` only, excluding stock-outs (`on_hand <= 0`) and suspicious silent stretches (`>= suspicious_stretch_days`) (`T2`).
   - Computes shrunk SKU-store rate, store-format weekday factors, promo lift (`>= 1.0`), slow trend, negative-binomial dispersion, and cold-start `abstain` (`T1`, `T3`).
4. Refactor `server/engine/baseline.py` and `server/cli/detect_basic.py` to use `EngineConfig` and `demand.py` (`T7`).
5. Write Hypothesis property tests in `server/tests/property/test_demand.py` and run all tests, lint, typecheck, and `cli.submit` (`T6`, `T7`).
