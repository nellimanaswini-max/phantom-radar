# Phantom Radar API (`/v1`)

Versioned, deny-by-default FastAPI specification exported to [openapi.json](openapi.json).

## 1. Architecture & Security Invariants

- **Thin routers (`server/app/routers/`):** Validate strict Pydantic v2 request models (`extra="forbid"`), enforce `ROUTE_POLICIES` (`server/app/security/policy.py`), delegate to one service (`server/app/services/`), and map to explicit allow-list response schemas (`server/app/schemas/`). Zero SQL and zero business logic in routers; ORM models are never returned.
- **Deny-by-default & Store Scope:** Every registered route must have an explicit entry in `ROUTE_POLICIES`. Store-scoped routes construct `Scope` strictly from server database records (`user_store_access`), never from client-supplied store lists or roles.
- **Authentication & CSRF:** Opaque 256-bit HttpOnly cookie sessions (`pr_session`, SHA-256 hashed server-side) with idle & absolute timeouts, plus custom header (`X-Requested-With` / `X-CSRF-Token`) and `Origin` checks on all state-changing requests.
- **Pagination & Payload Bounds:** Paginated endpoints cap `limit` at `200` (`default=50`) and `offset` at `100,000`. `RequestSizeLimitMiddleware` rejects oversized bodies with HTTP `413`.
- **Unified Error Envelope (`ErrorResponse`):** All errors (`400`, `401`, `403`, `404`, `409`, `413`, `422`, `429`) return `{"detail": "..."}` with optional `"errors": [{"loc", "msg", "type"}]` on validation failures.

## 2. Endpoints Overview

### Health & Readiness (No Payload Data)
- `GET /healthz` — Public liveness probe (`204` empty body).
- `GET /readyz` — Public readiness probe verifying database connectivity (`204` empty body when ready, `503` empty body when unavailable).

### Auth (`/v1/auth`)
- `POST /v1/auth/login` — Public (CSRF). Authenticates Argon2id credentials, rotates session cookie.
- `POST /v1/auth/logout` — Public (CSRF). Revokes server-side session and clears cookie.
- `GET /v1/auth/me` — Authenticated (`ALL_ROLES`). Returns server-derived profile & authorized `store_ids`.
- `POST /v1/auth/signup` — Public (CSRF). Single-use invite code signup; role & store scope come strictly from the invite.
- `POST /v1/auth/access-requests` — Public (CSRF). Submits a pending access request granting zero permissions.
- `POST /v1/auth/password-reset/confirm` — Public (CSRF). Redeems one-time reset token, updates password, revokes all active sessions.
- `POST /v1/auth/invites` — `admin` (CSRF). Issues single-use hashed invite bound to role & stores.
- `POST /v1/auth/access-requests/{request_id}/approve` — `admin` (CSRF). Approves request, creates scoped user, issues one-time reset token.
- `POST /v1/auth/access-requests/{request_id}/deny` — `admin` (CSRF). Denies pending request.
- `POST /v1/auth/password-reset/issue` — `admin` (CSRF). Issues one-time hashed password reset token.

### Stores, Daily List & CSV Export
- `GET /v1/stores` — `ALL_ROLES`. Paginated list of stores inside caller `Scope`.
- `GET /v1/stores/{store_id}/daily-list` — `ALL_ROLES`, store-scoped. Enforces at most `20` rows and deterministic ordering across `objective=benchmark|business`.
- `GET /v1/stores/{store_id}/daily-list/export` — `ALL_ROLES`, store-scoped. Exports `<= 20` rows as formula-injection-neutralized CSV.

### Candidate Detail & SKU Time Series
- `GET /v1/stores/{store_id}/candidates/{candidate_id}` — `ALL_ROLES`, store-scoped. Evidence, onset interval, cause hypotheses, SKU metadata, detectability.
- `GET /v1/stores/{store_id}/skus/{sku_id}/series` — `ALL_ROLES`, store-scoped. Paginated daily sales vs stock, promo flags, and suspicion scores over `window_days`.

### Verdicts & Fix Closure
- `POST /v1/stores/{store_id}/verdicts` — `store_manager | admin` (CSRF), store-scoped. Append-only with `idempotency_key`. In one database transaction: records the verdict and, **only when `reason_code=found_phantom`**, creates `stock_adjustments`, queues `filter_state` reset (`silent_days=0`, `reset_queued=true`), creates `reorder_suggestions`, and appends hash-chained `audit_log` entries.
- `GET /v1/stores/{store_id}/verdicts` — `ALL_ROLES`, store-scoped. Paginated verdict history.
- `POST /v1/stores/{store_id}/verdicts/{verdict_id}/undo` — `store_manager | admin` (CSRF), store-scoped. Reverses closure within undo window without mutating append-only verdicts.
- `GET /v1/stores/{store_id}/verdicts/{verdict_id}/fix-card` — `ALL_ROLES`, store-scoped. Fix card with adjustment, reorder suggestion, and gated recovery summary.
- `GET /v1/stores/{store_id}/reorders` — `ALL_ROLES`, store-scoped. Paginated reorder suggestions.

### Impact & Model Lab
- `GET /v1/impact` — `regional_analyst | hq_planner | admin`. Assumption-tagged rupee-impact report (`DATA` vs `ASSUMPTION`).
- `POST /v1/impact/recalc` — `regional_analyst | hq_planner | admin` (CSRF). Recomputes impact & Monte-Carlo bands with validated assumption overrides.
- `GET /v1/model-lab` — `regional_analyst | hq_planner | admin`. Backtest, ablation, per-format, and calibration summaries.

### Insights
- `GET /v1/insights/systemic-queue` — `regional_analyst | hq_planner | admin` (denied to `store_manager`). Paginated HQ systemic queue.
- `GET /v1/insights/blind-spots` — `ALL_ROLES`, store-scoped (`store_id` query checked against `Scope`). Paginated detectability & blind-spot coverage map.
- `GET /v1/stores/{store_id}/health` — `ALL_ROLES`, store-scoped. Weekly store health estimates (Wilson CI) and digest.
- `GET /v1/insights/digest` — `ALL_ROLES`, store-scoped. Paginated weekly store health digest across authorized stores.

### Admin (`/v1/admin` — `admin` only, CSRF on mutations)
- `GET /v1/admin/users`, `POST /v1/admin/users/{user_id}/status`
- `GET /v1/admin/invites`, `GET /v1/admin/access-requests`
- `POST /v1/admin/uploads`, `GET /v1/admin/ingest-runs`, `GET /v1/admin/ingest-runs/{run_id}/quarantine`
- `GET /v1/admin/configs`, `POST /v1/admin/configs`
- `GET /v1/admin/audit`, `GET /v1/admin/audit/verify`
- `GET /v1/admin/data-health`, `POST /v1/admin/run-detect-now`

## 3. OpenAPI Export & CI Freshness Check

- Export schema: `cd server && uv run python ../scripts/export_openapi.py`
- Verify freshness (`make openapi`): `cd server && uv run python ../scripts/export_openapi.py --check`
