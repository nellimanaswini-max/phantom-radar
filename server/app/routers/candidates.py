"""API router for scoped candidate evidence details and SKU sales-vs-stock series."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.domain.scope import Scope
from app.schemas.api import (
    CandidateDetailResponseSchema,
    DetectabilitySummarySchema,
    SkuSeriesPointSchema,
    SkuSeriesResponseSchema,
    SkuSummarySchema,
)
from app.schemas.common import (
    DEFAULT_PAGE_LIMIT,
    MAX_PAGE_LIMIT,
    MAX_PAGE_OFFSET,
    ErrorResponse,
)
from app.security.policy import get_session_factory_from_app, require_scope
from app.services.candidate_service import (
    CandidateNotFoundError,
    CandidateService,
    SkuNotFoundError,
)

router = APIRouter(
    prefix="/v1",
    tags=["candidates"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


def _get_service(request: Request) -> CandidateService:
    parquet_dir: Path | None = getattr(request.app.state, "data_dir", None)
    return CandidateService(get_session_factory_from_app(request), parquet_dir=parquet_dir)


@router.get(
    "/stores/{store_id}/candidates/{candidate_id}",
    response_model=CandidateDetailResponseSchema,
)
async def get_candidate_detail(
    store_id: str,
    candidate_id: str,
    scope: Annotated[
        Scope,
        Depends(require_scope("GET", "/v1/stores/{store_id}/candidates/{candidate_id}")),
    ],
    service: Annotated[CandidateService, Depends(_get_service)],
) -> CandidateDetailResponseSchema:
    """Return full candidate evidence, onset interval, cause hypotheses, and SKU info."""
    try:
        detail = service.get_candidate_detail(scope, store_id=store_id, candidate_id=candidate_id)
    except CandidateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    c = detail.candidate
    sku_schema = (
        SkuSummarySchema(
            sku_id=detail.sku.sku_id,
            name=detail.sku.name,
            category=detail.sku.category,
            sub_category=detail.sku.sub_category,
            brand=detail.sku.brand,
            pack_size=detail.sku.pack_size,
            unit_price=detail.sku.unit_price,
            unit_margin=detail.sku.unit_margin,
            shelf_life_class=detail.sku.shelf_life_class,
            case_pack=detail.sku.case_pack,
            source=str(detail.sku.source),
        )
        if detail.sku is not None
        else None
    )
    det_schema = (
        DetectabilitySummarySchema(
            expected_daily_demand=detail.detectability.expected_daily_demand,
            days_to_detect=detail.detectability.days_to_detect,
            is_blind_spot=detail.detectability.is_blind_spot,
            cycle_count_cadence_days=detail.detectability.cycle_count_cadence_days,
            source=str(detail.detectability.source),
        )
        if detail.detectability is not None
        else None
    )
    return CandidateDetailResponseSchema(
        candidate_id=c.candidate_id,
        candidate_date=c.candidate_date,
        store_id=c.store_id,
        sku_id=c.sku_id,
        score=c.score,
        candidate_type=str(c.candidate_type),
        is_hypothesis=bool(c.evidence.get("is_hypothesis", False)),
        reason=c.reason,
        evidence=dict(c.evidence),
        onset_earliest=c.onset_earliest,
        onset_most_likely=c.onset_most_likely,
        cause_hypotheses=[dict(item) for item in c.cause_hypotheses],
        scope_flag=str(c.scope_flag),
        source=str(c.source),
        sku=sku_schema,
        detectability=det_schema,
    )


@router.get(
    "/stores/{store_id}/skus/{sku_id}/series",
    response_model=SkuSeriesResponseSchema,
)
async def get_sku_series(
    store_id: str,
    sku_id: str,
    scope: Annotated[
        Scope,
        Depends(require_scope("GET", "/v1/stores/{store_id}/skus/{sku_id}/series")),
    ],
    service: Annotated[CandidateService, Depends(_get_service)],
    start_date: Annotated[dt.date | None, Query()] = None,
    end_date: Annotated[dt.date | None, Query()] = None,
    window_days: Annotated[int, Query(ge=1, le=365)] = 60,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> SkuSeriesResponseSchema:
    """Return paginated daily sales, on-hand stock, promo flags, and suspicion series."""
    try:
        res = service.get_sku_series(
            scope,
            store_id=store_id,
            sku_id=sku_id,
            start_date=start_date,
            end_date=end_date,
            window_days=window_days,
            limit=limit,
            offset=offset,
        )
    except SkuNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return SkuSeriesResponseSchema(
        store_id=res.store_id,
        sku_id=res.sku_id,
        window_days=res.window_days,
        start_date=res.start_date,
        end_date=res.end_date,
        points=[
            SkuSeriesPointSchema(
                series_date=p.series_date,
                units_sold=p.units_sold,
                on_hand=p.on_hand,
                on_promo=p.on_promo,
                suspicion_score=p.suspicion_score,
                source=str(p.source),
            )
            for p in res.points
        ],
        total=res.total,
        limit=limit,
        offset=offset,
    )
