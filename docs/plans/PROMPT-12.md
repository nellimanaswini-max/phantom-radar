# PROMPT 12 Plan — Versioned, Scoped API

1. Inspect existing routers, services, repositories, security policy, and tests.
2. Define shared strict Pydantic schemas (`StrictRequest`, allow-list responses, `ErrorResponse`) and pagination caps (`<= 200`).
3. Extend repositories/services for atomic single-transaction phantom verdict closure (`Verdict` + `StockAdjustment` + `FilterState` reset + `ReorderSuggestion` + `AuditEntry`), SKU detail/series, impact recalc, model-lab summaries, insights, and admin operations.
4. Implement versioned `/v1` routers (`auth`, `stores`/`daily_list`, `candidates`, `verdicts`, `impact`, `model_lab`, `insights`, `admin`, `health`/`readyz`) with zero business logic or SQL in routers.
5. Register every route in `ROUTE_POLICIES` (deny-by-default) and export `docs/openapi.json` with a CI freshness check (`Makefile`, `ci.yml`, `CI.md`).
6. Write `server/tests/integration/test_api_*.py` testing no session, wrong role, wrong store, malformed body, oversize body, and unknown fields on every endpoint, plus functional invariants.
7. Run `pytest server/tests/integration -v` and full local CI checks until green.
