"""API router for stores, ranked daily phantom-stockout lists, and CSV export."""

from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from app.domain.scope import Scope
from app.schemas.api import (
    DailyCandidateItemSchema,
    DailyListResponseSchema,
    StoresResponseSchema,
    StoreSummarySchema,
)
from app.schemas.common import (
    DEFAULT_PAGE_LIMIT,
    MAX_PAGE_LIMIT,
    MAX_PAGE_OFFSET,
    ErrorResponse,
    ObjectiveChoice,
)
from app.security.policy import get_session_factory_from_app, require_scope
from app.services.daily_list_service import DailyListService

router = APIRouter(
    prefix="/v1",
    tags=["daily-list"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


def _get_service(request: Request) -> DailyListService:
    return DailyListService(get_session_factory_from_app(request))


@router.get("/stores", response_model=StoresResponseSchema)
async def list_stores(
    scope: Annotated[Scope, Depends(require_scope("GET", "/v1/stores"))],
    service: Annotated[DailyListService, Depends(_get_service)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> StoresResponseSchema:
    """List stores visible to the authenticated user's database-derived scope."""
    stores, total = service.list_stores_paginated(scope, limit=limit, offset=offset)
    return StoresResponseSchema(
        stores=[
            StoreSummarySchema(
                store_id=s.store_id,
                name=s.name,
                store_format=s.store_format,
                region=s.region,
                source=str(s.source),
            )
            for s in stores
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/stores/{store_id}/daily-list", response_model=DailyListResponseSchema)
async def get_daily_list(
    store_id: str,
    scope: Annotated[Scope, Depends(require_scope("GET", "/v1/stores/{store_id}/daily-list"))],
    service: Annotated[DailyListService, Depends(_get_service)],
    target_date: Annotated[dt.date | None, Query(alias="date")] = None,
    objective: Annotated[ObjectiveChoice, Query()] = "benchmark",
) -> DailyListResponseSchema:
    """Return up to 20 ranked candidates in deterministic order for `store_id` on `date`."""
    result = service.get_daily_list(
        scope,
        store_id=store_id,
        target_date=target_date,
        objective=objective,
    )
    return DailyListResponseSchema(
        store_id=result.store_id,
        date=result.target_date,
        objective=result.objective,
        available_dates=result.available_dates,
        items=[
            DailyCandidateItemSchema(
                candidate_id=item.candidate_id,
                rank=idx,
                sku_id=item.sku_id,
                confidence=item.score,
                type=str(item.candidate_type),
                is_hypothesis=bool(item.evidence.get("is_hypothesis", False)),
                reason=item.reason,
                evidence=dict(item.evidence),
                onset_earliest=item.onset_earliest,
                onset_most_likely=item.onset_most_likely,
                scope_flag=str(item.scope_flag),
                source=str(item.source),
            )
            for idx, item in enumerate(result.items, start=1)
        ],
    )


@router.get("/stores/{store_id}/daily-list/export")
async def export_daily_list_csv(
    store_id: str,
    scope: Annotated[
        Scope, Depends(require_scope("GET", "/v1/stores/{store_id}/daily-list/export"))
    ],
    service: Annotated[DailyListService, Depends(_get_service)],
    target_date: Annotated[dt.date | None, Query(alias="date")] = None,
    objective: Annotated[ObjectiveChoice, Query()] = "benchmark",
) -> Response:
    """Export up to 20 ranked candidates as formula-safe CSV."""
    filename, csv_text = service.export_daily_list_csv(
        scope,
        store_id=store_id,
        target_date=target_date,
        objective=objective,
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
