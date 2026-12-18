"""API router for append-only verdicts, atomic phantom closure, fix cards, and reorders."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.domain.models import ReorderSuggestion, StockAdjustment, Verdict
from app.domain.scope import Scope
from app.schemas.api import (
    FixCardResponseSchema,
    RecoverySummarySchema,
    ReorderListResponseSchema,
    ReorderSuggestionSchema,
    StockAdjustmentSchema,
    VerdictCreateRequestSchema,
    VerdictCreateResponseSchema,
    VerdictsListResponseSchema,
    VerdictSummarySchema,
    VerdictUndoRequestSchema,
    VerdictUndoResponseSchema,
)
from app.schemas.common import (
    DEFAULT_PAGE_LIMIT,
    MAX_PAGE_LIMIT,
    MAX_PAGE_OFFSET,
    ErrorResponse,
)
from app.security.policy import get_session_factory_from_app, require_scope
from app.services.closure_service import (
    ClosureApiService,
    EntityNotFoundError,
    UndoWindowExpiredError,
    VerdictConflictError,
)

router = APIRouter(
    prefix="/v1",
    tags=["verdicts"],
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


def _get_service(request: Request) -> ClosureApiService:
    return ClosureApiService(get_session_factory_from_app(request))


def _map_verdict(v: Verdict) -> VerdictSummarySchema:
    return VerdictSummarySchema(
        verdict_id=v.verdict_id,
        verdict_date=v.verdict_date,
        store_id=v.store_id,
        sku_id=v.sku_id,
        user_id=v.user_id,
        user_role=str(v.user_role),
        reason_code=str(v.reason_code),
        idempotency_key=v.idempotency_key,
        notes=v.notes,
        source=str(v.source),
        created_at=v.created_at,
    )


def _map_adjustment(adj: StockAdjustment | None) -> StockAdjustmentSchema | None:
    if adj is None:
        return None
    return StockAdjustmentSchema(
        adjustment_id=adj.adjustment_id,
        verdict_id=adj.verdict_id,
        adjustment_date=adj.adjustment_date,
        store_id=adj.store_id,
        sku_id=adj.sku_id,
        previous_on_hand=adj.previous_on_hand,
        new_on_hand=adj.new_on_hand,
        is_reverted=adj.is_reverted,
        source=str(adj.source),
        created_at=adj.created_at,
    )


def _map_reorder(reord: ReorderSuggestion | None) -> ReorderSuggestionSchema | None:
    if reord is None:
        return None
    return ReorderSuggestionSchema(
        suggestion_id=reord.suggestion_id,
        verdict_id=reord.verdict_id,
        suggestion_date=reord.suggestion_date,
        store_id=reord.store_id,
        sku_id=reord.sku_id,
        expected_daily_demand=reord.expected_daily_demand,
        lead_time_days=reord.lead_time_days,
        suggested_qty=reord.suggested_qty,
        assumption_note=f"ASSUMPTION: lead_time_days={reord.lead_time_days} (editable in config).",
        source=str(reord.source),
        created_at=reord.created_at,
    )


@router.post(
    "/stores/{store_id}/verdicts",
    response_model=VerdictCreateResponseSchema,
    status_code=status.HTTP_201_CREATED,
)
async def create_verdict(
    store_id: str,
    payload: VerdictCreateRequestSchema,
    scope: Annotated[
        Scope,
        Depends(require_scope("POST", "/v1/stores/{store_id}/verdicts")),
    ],
    service: Annotated[ClosureApiService, Depends(_get_service)],
) -> VerdictCreateResponseSchema:
    """Append verdict; atomically adjust stock and queue state reset when phantom confirmed."""
    try:
        outcome = service.submit_verdict(
            scope,
            store_id=store_id,
            sku_id=payload.sku_id,
            verdict_date=payload.verdict_date,
            reason_code=payload.reason_code,
            idempotency_key=payload.idempotency_key,
            previous_on_hand=payload.previous_on_hand,
            new_on_hand=payload.new_on_hand,
            expected_daily_demand=payload.expected_daily_demand,
            lead_time_days=payload.lead_time_days,
            notes=payload.notes,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return VerdictCreateResponseSchema(
        idempotent_replay=outcome.idempotent_replay,
        verdict=_map_verdict(outcome.verdict),
        stock_adjustment=_map_adjustment(outcome.stock_adjustment),
        reorder_suggestion=_map_reorder(outcome.reorder_suggestion),
        state_reset_queued=bool(
            outcome.filter_state is not None
            and outcome.filter_state.state_payload.get("reset_queued", False)
        ),
    )


@router.get("/stores/{store_id}/verdicts", response_model=VerdictsListResponseSchema)
async def list_verdicts(
    store_id: str,
    scope: Annotated[
        Scope,
        Depends(require_scope("GET", "/v1/stores/{store_id}/verdicts")),
    ],
    service: Annotated[ClosureApiService, Depends(_get_service)],
    sku_id: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> VerdictsListResponseSchema:
    """List immutable verdicts recorded for `store_id` within `scope`."""
    rows, total = service.list_verdicts(
        scope, store_id=store_id, sku_id=sku_id, limit=limit, offset=offset
    )
    return VerdictsListResponseSchema(
        store_id=store_id,
        verdicts=[_map_verdict(v) for v in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/stores/{store_id}/verdicts/{verdict_id}/undo",
    response_model=VerdictUndoResponseSchema,
)
async def undo_verdict(
    store_id: str,
    verdict_id: str,
    scope: Annotated[
        Scope,
        Depends(require_scope("POST", "/v1/stores/{store_id}/verdicts/{verdict_id}/undo")),
    ],
    service: Annotated[ClosureApiService, Depends(_get_service)],
    payload: VerdictUndoRequestSchema | None = None,
) -> VerdictUndoResponseSchema:
    """Reverse stock adjustment & filter reset within undo window without mutating verdict."""
    del payload
    try:
        res = service.undo_verdict(scope, store_id=store_id, verdict_id=verdict_id)
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except UndoWindowExpiredError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except VerdictConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return VerdictUndoResponseSchema(
        verdict_id=res.verdict_id,
        reverted_adjustment=_map_adjustment(res.reverted_adjustment),
        filter_state_restored=res.restored_filter_state is not None,
    )


@router.get(
    "/stores/{store_id}/verdicts/{verdict_id}/fix-card",
    response_model=FixCardResponseSchema,
)
async def get_fix_card(
    store_id: str,
    verdict_id: str,
    scope: Annotated[
        Scope,
        Depends(require_scope("GET", "/v1/stores/{store_id}/verdicts/{verdict_id}/fix-card")),
    ],
    service: Annotated[ClosureApiService, Depends(_get_service)],
) -> FixCardResponseSchema:
    """Return fix card (adjustment, reorder suggestion, and gated post-fix recovery)."""
    try:
        card = service.get_fix_card(scope, store_id=store_id, verdict_id=verdict_id)
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    rec = card.recovery_summary
    return FixCardResponseSchema(
        verdict=_map_verdict(card.verdict),
        stock_adjustment=_map_adjustment(card.stock_adjustment),
        reorder_suggestion=_map_reorder(card.reorder_suggestion),
        recovery_summary=RecoverySummarySchema(
            confirmed_fix_count=rec.confirmed_fix_count,
            min_required_fixes=rec.min_required_fixes,
            is_gated=rec.is_gated,
            mean_recovery_ratio=rec.mean_recovery_ratio,
            ci_low=rec.ci_low,
            ci_high=rec.ci_high,
            total_observed_units=rec.total_observed_units,
            total_expected_units=rec.total_expected_units,
            statement=rec.statement,
            is_estimate=rec.is_estimate,
        ),
    )


@router.get("/stores/{store_id}/reorders", response_model=ReorderListResponseSchema)
async def list_reorders(
    store_id: str,
    scope: Annotated[
        Scope,
        Depends(require_scope("GET", "/v1/stores/{store_id}/reorders")),
    ],
    service: Annotated[ClosureApiService, Depends(_get_service)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> ReorderListResponseSchema:
    """List paginated reorder suggestions for `store_id`."""
    rows, total = service.list_reorders(scope, store_id=store_id, limit=limit, offset=offset)
    mapped = [_map_reorder(r) for r in rows]
    return ReorderListResponseSchema(
        store_id=store_id,
        suggestions=[m for m in mapped if m is not None],
        total=total,
        limit=limit,
        offset=offset,
    )
