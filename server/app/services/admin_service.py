"""Admin orchestration service: users, invites, approvals, uploads, configs, audit, detect."""

from __future__ import annotations

import base64
import binascii
import tempfile
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.domain.models import (
    AccessRequest,
    AccessRequestStatus,
    AuditEntry,
    ConfigVersion,
    IngestRun,
    Invite,
    QuarantineRow,
    SourceKind,
    User,
)
from app.repositories.sqlite import (
    SQLAlchemyAuditRepository,
    SQLAlchemyAuthRepository,
    SQLAlchemySystemMetadataRepository,
)
from app.security.audit import AuditVerificationResult, append_audit_event, verify_audit_chain
from app.services.detect_service import run_detect_basic
from app.services.ingest import IngestOutcome, QualityGateError, UploadSafetyError, ingest_file


class AdminNotFoundError(LookupError):
    """Raised when an admin-referenced user or ingest run does not exist."""


class AdminActionError(ValueError):
    """Raised when an admin action payload or state transition is invalid."""


@dataclass(frozen=True)
class DataHealthSummary:
    """Operational counts, latest ingest run, and audit-chain integrity status."""

    counts: dict[str, int]
    audit_verification: AuditVerificationResult
    latest_ingest_run: IngestRun | None


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


class AdminService:
    """Coordinates admin-only governance, ingest, config versioning, audit, and detection."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        data_dir: Path | None = None,
        reports_dir: Path | None = None,
        samples_dir: Path | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._auth_repo = SQLAlchemyAuthRepository(session_factory)
        self._audit_repo = SQLAlchemyAuditRepository(session_factory)
        self._meta_repo = SQLAlchemySystemMetadataRepository(session_factory)
        root = _repo_root()
        self._data_dir = data_dir if data_dir is not None else (root / "data" / "parquet")
        self._reports_dir = reports_dir if reports_dir is not None else (root / "reports")
        self._samples_dir = samples_dir if samples_dir is not None else (root / "data" / "samples")

    def list_users(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[tuple[User, tuple[str, ...]]], int]:
        """List users with their assigned store IDs (password hashes never exposed)."""
        return self._auth_repo.list_users(limit=limit, offset=offset)

    def set_user_active(
        self,
        *,
        actor_user_id: str,
        target_user_id: str,
        is_active: bool,
    ) -> tuple[User, tuple[str, ...]]:
        """Activate or deactivate a user account and record an audit event."""
        if actor_user_id == target_user_id and not is_active:
            raise AdminActionError("Administrators cannot deactivate their own active account.")
        updated = self._auth_repo.set_user_active(target_user_id, is_active=is_active)
        if updated is None:
            raise AdminNotFoundError(f"User '{target_user_id}' not found.")
        stores = tuple(sorted(self._auth_repo.get_user_store_ids(updated.user_id)))
        append_audit_event(
            self._audit_repo,
            actor_user_id=actor_user_id,
            action="admin.user_status_changed",
            target_type="user",
            target_id=updated.user_id,
            details={"is_active": updated.is_active},
            source=updated.source,
        )
        return updated, stores

    def list_invites(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Invite], int]:
        """List invites without revealing hashed or raw invite codes."""
        return self._auth_repo.list_invites(limit=limit, offset=offset)

    def list_access_requests(
        self,
        *,
        status: AccessRequestStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AccessRequest], int]:
        """List access requests optionally filtered by status."""
        return self._auth_repo.list_access_requests(status=status, limit=limit, offset=offset)

    def ingest_upload(
        self,
        *,
        actor_user_id: str,
        filename: str,
        content_base64: str,
        source: SourceKind = SourceKind.REAL,
        admin_override: bool = False,
    ) -> IngestOutcome:
        """Decode upload bytes and execute safe preflight, quarantine, and Parquet ingest."""
        try:
            raw_bytes = base64.b64decode(content_base64.encode("ascii"), validate=True)
        except (ValueError, binascii.Error) as exc:
            raise AdminActionError("Invalid base64-encoded upload content.") from exc

        safe_name = Path(filename).name or "upload.csv"
        if not raw_bytes:
            raise UploadSafetyError("Uploaded file is empty (0 bytes).")

        raw_store_dir = self._data_dir / "raw_uploads"
        ingest_reports_dir = self._reports_dir / "ingest"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_file = Path(tmpdir) / safe_name
            tmp_file.write_bytes(raw_bytes)
            try:
                outcome = ingest_file(
                    tmp_file,
                    metadata_repo=self._meta_repo,
                    audit_repo=self._audit_repo,
                    raw_store_dir=raw_store_dir,
                    parquet_dir=self._data_dir,
                    reports_dir=ingest_reports_dir,
                    source_kind=source,
                    admin_override=admin_override,
                    override_actor_user_id=actor_user_id,
                )
            except (UploadSafetyError, QualityGateError):
                raise

        append_audit_event(
            self._audit_repo,
            actor_user_id=actor_user_id,
            action="admin.upload_ingested",
            target_type="ingest_run",
            target_id=outcome.run_id,
            details={
                "status": outcome.status,
                "file_sha256": outcome.file_sha256,
                "rows_in": outcome.rows_in,
                "rows_out": outcome.rows_out,
                "rows_quarantined": outcome.rows_quarantined,
            },
            source=source,
        )
        return outcome

    def list_ingest_runs(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[IngestRun], int]:
        """List paginated ingest runs newest first."""
        all_runs = self._meta_repo.list_ingest_runs(limit=10_000)
        return all_runs[offset : offset + limit], len(all_runs)

    def list_quarantine_rows(
        self,
        *,
        run_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[QuarantineRow], int]:
        """List paginated quarantined rows for `run_id`."""
        run = self._meta_repo.get_ingest_run(run_id)
        if run is None:
            raise AdminNotFoundError(f"Ingest run '{run_id}' not found.")
        all_rows = self._meta_repo.list_quarantine_rows(run_id)
        return all_rows[offset : offset + limit], len(all_rows)

    def list_config_versions(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ConfigVersion], int]:
        """List paginated config snapshots newest version first."""
        return self._meta_repo.list_config_versions(limit=limit, offset=offset)

    def create_config_version(
        self,
        *,
        actor_user_id: str,
        payload: dict[str, Any],
        source: SourceKind = SourceKind.REAL,
    ) -> ConfigVersion:
        """Append a new immutable versioned configuration snapshot and audit it."""
        latest = self._meta_repo.get_latest_config()
        next_version = 1 if latest is None else latest.version + 1
        now = datetime.now(UTC)
        cfg = ConfigVersion(
            config_id=f"cfg_{uuid.uuid4().hex[:16]}",
            version=next_version,
            payload=dict(payload),
            created_by=actor_user_id,
            source=source,
            created_at=now,
        )
        saved = self._meta_repo.save_config_version(cfg)
        append_audit_event(
            self._audit_repo,
            actor_user_id=actor_user_id,
            action="admin.config_version_created",
            target_type="config_version",
            target_id=saved.config_id,
            details={"version": saved.version, "keys": sorted(payload.keys())},
            source=source,
            now=now,
        )
        return saved

    def list_audit_entries(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        action: str | None = None,
    ) -> tuple[list[AuditEntry], int]:
        """List paginated hash-chained audit entries."""
        return self._audit_repo.list_entries_paginated(
            limit=limit,
            offset=offset,
            action=action,
        )

    def verify_audit(self) -> AuditVerificationResult:
        """Verify full SHA-256 hash-chain integrity of `audit_log`."""
        return verify_audit_chain(self._audit_repo)

    def get_data_health(self) -> DataHealthSummary:
        """Return operational table counts, latest ingest status, and audit integrity."""
        counts = self._meta_repo.count_table_rows()
        runs = self._meta_repo.list_ingest_runs(limit=1)
        verification = verify_audit_chain(self._audit_repo)
        return DataHealthSummary(
            counts=counts,
            audit_verification=verification,
            latest_ingest_run=runs[0] if runs else None,
        )

    def run_detect_now(
        self,
        *,
        actor_user_id: str,
        use_sample: bool = True,
    ) -> tuple[SourceKind, int]:
        """Trigger detection pipeline refresh and record an audit entry."""
        source_kind, candidates = run_detect_basic(
            session_factory=self._session_factory,
            parquet_dir=self._data_dir,
            samples_dir=self._samples_dir,
            use_sample=use_sample,
        )
        append_audit_event(
            self._audit_repo,
            actor_user_id=actor_user_id,
            action="admin.detect_run_triggered",
            target_type="detection_run",
            target_id=f"det_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}",
            details={"use_sample": use_sample, "candidates_written": len(candidates)},
            source=source_kind,
        )
        return source_kind, len(candidates)
