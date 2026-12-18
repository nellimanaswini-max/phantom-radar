# PROMPT 7C Plan — Detectability and Blind Spots (Pillar P3)

1. Inspect `detectability` ORM/domain/repository contracts and HMM filter update math (`filter.py`).
2. Add `detectability_*` parameters to `EngineConfig` (`server/engine/config.py`).
3. Create `server/engine/detectability.py` (pure): days-to-detect via exact HMM log-odds simulation, blind-spot flag above configured limit, suggested cycle-count cadence, and 14-day coverage statement.
4. Add `replace_detectability_for_source` to `SystemMetadataRepository` (`base.py`, `sqlite.py`).
5. Wire persistence into `server/cli/detect_basic.py` and coverage reporting into `server/cli/backtest.py` (markdown + JSON).
6. Add property & persistence tests in `server/tests/property/test_detectability.py` and extend `test_backtest.py`.
7. Update `docs/ENGINE.md`, run `pytest server/tests/property/test_detectability.py` and full local `ci` checks.
