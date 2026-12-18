# PROMPT 7D Plan — Fix Closure & Recovery Tracking (Pillars P4 and P5)

1. Inspect `VerdictORM`, `StockAdjustmentORM`, `ReorderSuggestionORM`, `RecoveryTrackingORM`, `StoreHealthWeeklyORM`, `FilterStateORM`, and `StoreScopedRepository`.
2. Add closure, recovery, undo-window, and store-health parameters to `EngineConfig`.
3. Create `server/engine/closure.py` (pure): reorder calculation (`expected_demand * lead_time`), filter-state reset & undo restoration, recovery measurement with Wilson/binomial or normal CI gated by minimum confirmed fixes, and weekly store-health estimator (`phantom_rate` with CI, trend, cause mix, blind-spot count, weekly digest).
4. Extend `StoreScopedRepository` (`base.py`, `sqlite.py`) with scoped write/undo/upsert helpers (`save_stock_adjustment`, `revert_stock_adjustment`, `upsert_filter_state`, `save_reorder_suggestion`, `upsert_recovery_tracking`, `upsert_store_health_weekly`, `get_verdict`) and update `test_scope_isolation.py`.
5. Create `server/app/services/closure_service.py`: atomic fix closure (stock adjustment, filter reset + undo snapshot, reorder suggestion), verdict undo within `undo_window_hours`, post-fix recovery update + minimum-fix gate, and weekly digest builder.
6. Add `server/tests/integration/test_closure.py` covering synthetic recovery simulation, minimum-fix threshold gating, non-phantom invariance, and undo window reversal.
7. Update `docs/ENGINE.md`, run `pytest tests/integration/test_closure.py` and full local CI checks.
