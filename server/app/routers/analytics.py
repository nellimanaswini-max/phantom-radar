"""API router for assumption-tagged rupee impact and Model Lab validation summaries."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.schemas.api import (
    ImpactRecalcRequestSchema,
    ImpactReportResponseSchema,
    ModelLabResponseSchema,
)
from app.schemas.common import ErrorResponse
from app.security.policy import AuthContext, require_policy
from app.services.impact_service import ImpactService
from app.services.model_lab_service import ModelLabService

router = APIRouter(
    prefix="/v1",
    tags=["analytics"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


def _get_impact_service(request: Request) -> ImpactService:
    reports_dir: Path | None = getattr(request.app.state, "reports_dir", None)
    return ImpactService(reports_dir=reports_dir)


def _get_model_lab_service(request: Request) -> ModelLabService:
    reports_dir: Path | None = getattr(request.app.state, "reports_dir", None)
    return ModelLabService(reports_dir=reports_dir)


@router.get("/impact", response_model=ImpactReportResponseSchema)
async def get_impact(
    ctx: Annotated[AuthContext, Depends(require_policy("GET", "/v1/impact"))],
    service: Annotated[ImpactService, Depends(_get_impact_service)],
) -> ImpactReportResponseSchema:
    """Return assumption-tagged rupee-impact report and Monte-Carlo uncertainty bands."""
    del ctx
    return ImpactReportResponseSchema.model_validate(service.get_impact())


@router.post("/impact/recalc", response_model=ImpactReportResponseSchema)
async def recalc_impact(
    payload: ImpactRecalcRequestSchema,
    ctx: Annotated[AuthContext, Depends(require_policy("POST", "/v1/impact/recalc"))],
    service: Annotated[ImpactService, Depends(_get_impact_service)],
) -> ImpactReportResponseSchema:
    """Recompute rupee-impact arithmetic with validated ASSUMPTION parameter overrides."""
    del ctx
    recomputed = service.recalculate(payload.model_dump())
    return ImpactReportResponseSchema.model_validate(recomputed)


@router.get("/model-lab", response_model=ModelLabResponseSchema)
async def get_model_lab(
    ctx: Annotated[AuthContext, Depends(require_policy("GET", "/v1/model-lab"))],
    service: Annotated[ModelLabService, Depends(_get_model_lab_service)],
) -> ModelLabResponseSchema:
    """Return Model Lab backtest, ablation, per-format, and calibration summaries."""
    del ctx
    return ModelLabResponseSchema.model_validate(service.get_summary())
