"""API router for HQ systemic queue, blind-spot maps, and weekly store health digests."""

from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.domain.scope import Scope
from app.schemas.api import (
    BlindSpotItemSchema,
    BlindSpotMapResponseSchema,
    StoreHealthDigestResponseSchema,
    StoreHealthItemSchema,
    StoreHealthResponseSchema,
    SystemicIssueSchema,
    SystemicQueueResponseSchema,
)
from app.schemas.common import (
    DEFAULT_PAGE_LIMIT,
    MAX_PAGE_LIMIT,
    MAX_PAGE_OFFSET,
    ErrorResponse,
)
from app.security.policy import (
    AuthContext,
    get_session_factory_from_app,
    require_policy,
    require_scope,
)
from app.services.closure_service import ClosureApiService
from app.services.insights_service import InsightsService

router = APIRouter(
    prefix="/v1",
    tags=["insights"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


def _get_insights_service(request: Request) -> InsightsService:
    return InsightsService(get_session_factory_from_app(request))


def _get_closure_service(request: Request) -> ClosureApiService:
    return ClosureApiService(get_session_factory_from_app(request))


@router.get("/insights/systemic-queue", response_model=SystemicQueueResponseSchema)
async def get_systemic_queue(
    ctx: Annotated[
        AuthContext,
        Depends(require_policy("GET", "/v1/insights/systemic-queue")),
    ],
    service: Annotated[InsightsService, Depends(_get_insights_service)],
    issue_date: Annotated[dt.date | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> SystemicQueueResponseSchema:
    """Return paginated chain-wide HQ systemic issues (denied to store managers)."""
    del ctx
    issues, total = service.list_systemic_queue(issue_date=issue_date, limit=limit, offset=offset)
    return SystemicQueueResponseSchema(
        issues=[
            SystemicIssueSchema(
                issue_id=iss.issue_id,
                issue_date=iss.issue_date,
                sku_id=iss.sku_id,
                affected_store_ids=list(iss.affected_store_ids),
                affected_store_count=iss.affected_store_count,
                onset_date=iss.onset_date,
                estimated_lost_units=iss.estimated_lost_units,
                summary=iss.summary,
                source=str(iss.source),
                created_at=iss.created_at,
            )
            for iss in issues
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/insights/blind-spots", response_model=BlindSpotMapResponseSchema)
async def get_blind_spots(
    scope: Annotated[Scope, Depends(require_scope("GET", "/v1/insights/blind-spots"))],
    service: Annotated[InsightsService, Depends(_get_insights_service)],
    store_id: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    only_blind_spots: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> BlindSpotMapResponseSchema:
    """Return scoped SKU-store detectability and blind-spot coverage map."""
    rows, total, blind_count = service.list_blind_spots(
        scope,
        store_id=store_id,
        only_blind_spots=only_blind_spots,
        limit=limit,
        offset=offset,
    )
    return BlindSpotMapResponseSchema(
        items=[
            BlindSpotItemSchema(
                record_id=r.record_id,
                store_id=r.store_id,
                sku_id=r.sku_id,
                expected_daily_demand=r.expected_daily_demand,
                days_to_detect=r.days_to_detect,
                is_blind_spot=r.is_blind_spot,
                cycle_count_cadence_days=r.cycle_count_cadence_days,
                source=str(r.source),
                updated_at=r.updated_at,
            )
            for r in rows
        ],
        blind_spot_count=blind_count,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/stores/{store_id}/health", response_model=StoreHealthResponseSchema)
async def get_store_health(
    store_id: str,
    scope: Annotated[Scope, Depends(require_scope("GET", "/v1/stores/{store_id}/health"))],
    service: Annotated[ClosureApiService, Depends(_get_closure_service)],
) -> StoreHealthResponseSchema:
    """Return weekly phantom-rate estimates (with Wilson CI) and plain-English digest."""
    records, digest = service.get_store_health(scope, store_id=store_id)
    return StoreHealthResponseSchema(
        store_id=store_id,
        records=[
            StoreHealthItemSchema(
                health_id=r.health_id,
                week_start=r.week_start,
                store_id=r.store_id,
                phantom_rate_estimate=r.phantom_rate_estimate,
                phantom_rate_ci_low=r.phantom_rate_ci_low,
                phantom_rate_ci_high=r.phantom_rate_ci_high,
                trend_delta=r.trend_delta,
                cause_mix=dict(r.cause_mix),
                blind_spot_count=r.blind_spot_count,
                is_estimate=True,
                source=str(r.source),
                created_at=r.created_at,
            )
            for r in records
        ],
        digest=digest,
        is_estimate=True,
    )


@router.get("/insights/digest", response_model=StoreHealthDigestResponseSchema)
async def get_store_health_digest(
    scope: Annotated[Scope, Depends(require_scope("GET", "/v1/insights/digest"))],
    service: Annotated[ClosureApiService, Depends(_get_closure_service)],
    store_id: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> StoreHealthDigestResponseSchema:
    """Return paginated weekly store-health estimates and plain-English digest within Scope."""
    records, digest, total = service.get_scoped_digest(
        scope, store_id=store_id, limit=limit, offset=offset
    )
    return StoreHealthDigestResponseSchema(
        records=[
            StoreHealthItemSchema(
                health_id=r.health_id,
                week_start=r.week_start,
                store_id=r.store_id,
                phantom_rate_estimate=r.phantom_rate_estimate,
                phantom_rate_ci_low=r.phantom_rate_ci_low,
                phantom_rate_ci_high=r.phantom_rate_ci_high,
                trend_delta=r.trend_delta,
                cause_mix=dict(r.cause_mix),
                blind_spot_count=r.blind_spot_count,
                is_estimate=True,
                source=str(r.source),
                created_at=r.created_at,
            )
            for r in records
        ],
        digest=digest,
        is_estimate=True,
        total=total,
        limit=limit,
        offset=offset,
    )
