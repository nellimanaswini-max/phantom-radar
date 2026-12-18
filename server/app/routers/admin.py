"""Admin-only API router for users, invites, approvals, uploads, configs, audit, detect."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.domain.models import AccessRequestStatus, IngestRun
from app.schemas.api import (
    AdminAccessRequestItemSchema,
    AdminAccessRequestsResponseSchema,
    AdminAuditEntrySchema,
    AdminAuditResponseSchema,
    AdminAuditVerifyResponseSchema,
    AdminConfigCreateRequestSchema,
    AdminConfigVersionSchema,
    AdminConfigVersionsResponseSchema,
    AdminDataHealthResponseSchema,
    AdminDetectNowRequestSchema,
    AdminDetectNowResponseSchema,
    AdminIngestRunSchema,
    AdminIngestRunsResponseSchema,
    AdminInvitesResponseSchema,
    AdminInviteSummarySchema,
    AdminQuarantineResponseSchema,
    AdminQuarantineRowSchema,
    AdminUploadRequestSchema,
    AdminUploadResponseSchema,
    AdminUserSchema,
    AdminUsersResponseSchema,
    AdminUserStatusRequestSchema,
)
from app.schemas.common import (
    DEFAULT_PAGE_LIMIT,
    MAX_PAGE_LIMIT,
    MAX_PAGE_OFFSET,
    ErrorResponse,
)
from app.security.policy import AuthContext, get_session_factory_from_app, require_policy
from app.services.admin_service import AdminActionError, AdminNotFoundError, AdminService
from app.services.ingest import QualityGateError, UploadSafetyError

router = APIRouter(
    prefix="/v1/admin",
    tags=["admin"],
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


def _get_service(request: Request) -> AdminService:
    data_dir: Path | None = getattr(request.app.state, "data_dir", None)
    reports_dir: Path | None = getattr(request.app.state, "reports_dir", None)
    samples_dir: Path | None = getattr(request.app.state, "samples_dir", None)
    return AdminService(
        get_session_factory_from_app(request),
        data_dir=data_dir,
        reports_dir=reports_dir,
        samples_dir=samples_dir,
    )


def _map_ingest_run(run: IngestRun) -> AdminIngestRunSchema:
    return AdminIngestRunSchema(
        run_id=run.run_id,
        adapter_name=run.adapter_name,
        file_sha256=run.file_sha256,
        rows_in=run.rows_in,
        rows_out=run.rows_out,
        rows_quarantined=run.rows_quarantined,
        status=run.status,
        report_path=run.report_path,
        source=str(run.source),
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


@router.get("/users", response_model=AdminUsersResponseSchema)
async def list_admin_users(
    ctx: Annotated[AuthContext, Depends(require_policy("GET", "/v1/admin/users"))],
    service: Annotated[AdminService, Depends(_get_service)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> AdminUsersResponseSchema:
    """List user accounts and scopes (password hashes never returned)."""
    del ctx
    items, total = service.list_users(limit=limit, offset=offset)
    return AdminUsersResponseSchema(
        users=[
            AdminUserSchema(
                user_id=user.user_id,
                username=user.username,
                role=str(user.role),
                is_active=user.is_active,
                store_ids=list(stores),
                source=str(user.source),
                created_at=user.created_at,
            )
            for user, stores in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/users/{user_id}/status", response_model=AdminUserSchema)
async def update_admin_user_status(
    user_id: str,
    payload: AdminUserStatusRequestSchema,
    ctx: Annotated[
        AuthContext,
        Depends(require_policy("POST", "/v1/admin/users/{user_id}/status")),
    ],
    service: Annotated[AdminService, Depends(_get_service)],
) -> AdminUserSchema:
    """Activate or deactivate a user account."""
    try:
        user, stores = service.set_user_active(
            actor_user_id=ctx.user.user_id,
            target_user_id=user_id,
            is_active=payload.is_active,
        )
    except AdminNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AdminActionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return AdminUserSchema(
        user_id=user.user_id,
        username=user.username,
        role=str(user.role),
        is_active=user.is_active,
        store_ids=list(stores),
        source=str(user.source),
        created_at=user.created_at,
    )


@router.get("/invites", response_model=AdminInvitesResponseSchema)
async def list_admin_invites(
    ctx: Annotated[AuthContext, Depends(require_policy("GET", "/v1/admin/invites"))],
    service: Annotated[AdminService, Depends(_get_service)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> AdminInvitesResponseSchema:
    """List single-use invite metadata (never exposes invite codes or hashes)."""
    del ctx
    items, total = service.list_invites(limit=limit, offset=offset)
    return AdminInvitesResponseSchema(
        invites=[
            AdminInviteSummarySchema(
                invite_id=inv.invite_id,
                role=str(inv.role),
                store_ids=list(inv.store_ids),
                expires_at=inv.expires_at,
                is_used=inv.used_at is not None,
                used_at=inv.used_at,
                created_by=inv.created_by,
                source=str(inv.source),
                created_at=inv.created_at,
            )
            for inv in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/access-requests", response_model=AdminAccessRequestsResponseSchema)
async def list_admin_access_requests(
    ctx: Annotated[AuthContext, Depends(require_policy("GET", "/v1/admin/access-requests"))],
    service: Annotated[AdminService, Depends(_get_service)],
    status_filter: Annotated[AccessRequestStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> AdminAccessRequestsResponseSchema:
    """List access requests pending or resolved by admins."""
    del ctx
    items, total = service.list_access_requests(status=status_filter, limit=limit, offset=offset)
    return AdminAccessRequestsResponseSchema(
        requests=[
            AdminAccessRequestItemSchema(
                request_id=r.request_id,
                username=r.username,
                note=r.note,
                status=str(r.status),
                assigned_role=str(r.assigned_role) if r.assigned_role is not None else None,
                assigned_store_ids=list(r.assigned_store_ids),
                reviewed_by=r.reviewed_by,
                reviewed_at=r.reviewed_at,
                source=str(r.source),
                created_at=r.created_at,
            )
            for r in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/uploads",
    response_model=AdminUploadResponseSchema,
    status_code=status.HTTP_201_CREATED,
)
async def upload_and_ingest(
    payload: AdminUploadRequestSchema,
    ctx: Annotated[AuthContext, Depends(require_policy("POST", "/v1/admin/uploads"))],
    service: Annotated[AdminService, Depends(_get_service)],
) -> AdminUploadResponseSchema:
    """Safely sniff, quarantine, and ingest a CSV/TSV/Parquet payload."""
    try:
        outcome = service.ingest_upload(
            actor_user_id=ctx.user.user_id,
            filename=payload.filename,
            content_base64=payload.content_base64,
            source=payload.source,
            admin_override=payload.admin_override,
        )
    except (AdminActionError, UploadSafetyError, QualityGateError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return AdminUploadResponseSchema(
        run_id=outcome.run_id,
        status=outcome.status,
        file_sha256=outcome.file_sha256,
        rows_in=outcome.rows_in,
        rows_out=outcome.rows_out,
        rows_quarantined=outcome.rows_quarantined,
        quarantine_rate=outcome.quarantine_rate,
        missing_day_rate=outcome.missing_day_rate,
        message=outcome.message,
    )


@router.get("/ingest-runs", response_model=AdminIngestRunsResponseSchema)
async def list_ingest_runs(
    ctx: Annotated[AuthContext, Depends(require_policy("GET", "/v1/admin/ingest-runs"))],
    service: Annotated[AdminService, Depends(_get_service)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> AdminIngestRunsResponseSchema:
    """List paginated ingest run records."""
    del ctx
    runs, total = service.list_ingest_runs(limit=limit, offset=offset)
    return AdminIngestRunsResponseSchema(
        runs=[_map_ingest_run(r) for r in runs],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/ingest-runs/{run_id}/quarantine",
    response_model=AdminQuarantineResponseSchema,
)
async def list_quarantine_rows(
    run_id: str,
    ctx: Annotated[
        AuthContext,
        Depends(require_policy("GET", "/v1/admin/ingest-runs/{run_id}/quarantine")),
    ],
    service: Annotated[AdminService, Depends(_get_service)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> AdminQuarantineResponseSchema:
    """List paginated quarantined rows for an ingest run."""
    del ctx
    try:
        rows, total = service.list_quarantine_rows(run_id=run_id, limit=limit, offset=offset)
    except AdminNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return AdminQuarantineResponseSchema(
        run_id=run_id,
        rows=[
            AdminQuarantineRowSchema(
                quarantine_id=q.quarantine_id,
                run_id=q.run_id,
                row_number=q.row_number,
                reason=q.reason,
                raw_payload=dict(q.raw_payload),
                source=str(q.source),
                created_at=q.created_at,
            )
            for q in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/configs", response_model=AdminConfigVersionsResponseSchema)
async def list_config_versions(
    ctx: Annotated[AuthContext, Depends(require_policy("GET", "/v1/admin/configs"))],
    service: Annotated[AdminService, Depends(_get_service)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> AdminConfigVersionsResponseSchema:
    """List paginated immutable configuration versions."""
    del ctx
    configs, total = service.list_config_versions(limit=limit, offset=offset)
    return AdminConfigVersionsResponseSchema(
        configs=[
            AdminConfigVersionSchema(
                config_id=c.config_id,
                version=c.version,
                payload=dict(c.payload),
                created_by=c.created_by,
                source=str(c.source),
                created_at=c.created_at,
            )
            for c in configs
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/configs",
    response_model=AdminConfigVersionSchema,
    status_code=status.HTTP_201_CREATED,
)
async def create_config_version(
    payload: AdminConfigCreateRequestSchema,
    ctx: Annotated[AuthContext, Depends(require_policy("POST", "/v1/admin/configs"))],
    service: Annotated[AdminService, Depends(_get_service)],
) -> AdminConfigVersionSchema:
    """Create a new immutable configuration version snapshot."""
    saved = service.create_config_version(
        actor_user_id=ctx.user.user_id,
        payload=dict(payload.payload),
    )
    return AdminConfigVersionSchema(
        config_id=saved.config_id,
        version=saved.version,
        payload=dict(saved.payload),
        created_by=saved.created_by,
        source=str(saved.source),
        created_at=saved.created_at,
    )


@router.get("/audit", response_model=AdminAuditResponseSchema)
async def list_audit_entries(
    ctx: Annotated[AuthContext, Depends(require_policy("GET", "/v1/admin/audit"))],
    service: Annotated[AdminService, Depends(_get_service)],
    action: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
) -> AdminAuditResponseSchema:
    """List paginated append-only hash-chained audit entries."""
    del ctx
    entries, total = service.list_audit_entries(limit=limit, offset=offset, action=action)
    return AdminAuditResponseSchema(
        entries=[
            AdminAuditEntrySchema(
                audit_id=e.audit_id,
                seq=e.seq,
                actor_user_id=e.actor_user_id,
                action=e.action,
                target_type=e.target_type,
                target_id=e.target_id,
                details=dict(e.details),
                prev_hash=e.prev_hash,
                entry_hash=e.entry_hash,
                source=str(e.source),
                created_at=e.created_at,
            )
            for e in entries
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/audit/verify", response_model=AdminAuditVerifyResponseSchema)
async def verify_audit(
    ctx: Annotated[AuthContext, Depends(require_policy("GET", "/v1/admin/audit/verify"))],
    service: Annotated[AdminService, Depends(_get_service)],
) -> AdminAuditVerifyResponseSchema:
    """Verify full SHA-256 hash chain integrity of the audit log."""
    del ctx
    res = service.verify_audit()
    return AdminAuditVerifyResponseSchema(
        is_valid=res.is_valid,
        entries_checked=res.entries_checked,
        broken_seq=res.broken_seq,
        reason=res.reason,
    )


@router.get("/data-health", response_model=AdminDataHealthResponseSchema)
async def get_data_health(
    ctx: Annotated[AuthContext, Depends(require_policy("GET", "/v1/admin/data-health"))],
    service: Annotated[AdminService, Depends(_get_service)],
) -> AdminDataHealthResponseSchema:
    """Return operational row counts, audit integrity, and latest ingest summary."""
    del ctx
    health = service.get_data_health()
    c = health.counts
    return AdminDataHealthResponseSchema(
        stores_count=c["stores"],
        skus_count=c["skus"],
        candidates_count=c["candidates"],
        verdicts_count=c["verdicts"],
        ingest_runs_count=c["ingest_runs"],
        systemic_issues_count=c["systemic_issues"],
        detectability_count=c["detectability"],
        chart_series_count=c["chart_series"],
        audit_chain_valid=health.audit_verification.is_valid,
        audit_entries_checked=health.audit_verification.entries_checked,
        latest_ingest_run=(
            _map_ingest_run(health.latest_ingest_run)
            if health.latest_ingest_run is not None
            else None
        ),
    )


@router.post("/run-detect-now", response_model=AdminDetectNowResponseSchema)
async def run_detect_now(
    payload: AdminDetectNowRequestSchema,
    ctx: Annotated[AuthContext, Depends(require_policy("POST", "/v1/admin/run-detect-now"))],
    service: Annotated[AdminService, Depends(_get_service)],
) -> AdminDetectNowResponseSchema:
    """Trigger detection pipeline refresh against sample or Parquet history."""
    try:
        source_kind, count = service.run_detect_now(
            actor_user_id=ctx.user.user_id,
            use_sample=payload.use_sample,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return AdminDetectNowResponseSchema(
        source=str(source_kind),
        candidates_written=count,
        message=f"Detection completed ({source_kind}): wrote {count} candidates.",
    )
