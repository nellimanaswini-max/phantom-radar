"""Repository Protocol definitions enforcing Scope on all store-scoped access."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from typing import Any, Protocol

from app.domain.models import (
    AccessRequest,
    AccessRequestStatus,
    AuditEntry,
    Candidate,
    ChartSeriesPoint,
    ConfigVersion,
    DetectabilityRecord,
    FilterState,
    IngestRun,
    Invite,
    PasswordResetToken,
    QuarantineRow,
    RecoveryTracking,
    ReorderSuggestion,
    SessionRecord,
    Sku,
    StockAdjustment,
    Store,
    StoreHealthWeekly,
    SystemicIssue,
    User,
    Verdict,
)
from app.domain.scope import Role, Scope


class ScopeError(PermissionError):
    """Raised when an operation targets a store outside the caller's Scope."""


class StoreScopedRepository(Protocol):
    """Store-scoped data access interface. Every method requires a `Scope`."""

    def list_stores(self, scope: Scope) -> list[Store]: ...

    def get_store(self, scope: Scope, store_id: str) -> Store | None: ...

    def list_candidates(
        self,
        scope: Scope,
        *,
        candidate_date: date | None = None,
        store_id: str | None = None,
    ) -> list[Candidate]: ...

    def list_candidate_dates(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[date]: ...

    def get_candidate(self, scope: Scope, candidate_id: str) -> Candidate | None: ...

    def list_verdicts(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
        sku_id: str | None = None,
    ) -> list[Verdict]: ...

    def get_verdict(self, scope: Scope, verdict_id: str) -> Verdict | None: ...

    def append_verdict(self, scope: Scope, verdict: Verdict) -> Verdict: ...

    def list_stock_adjustments(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[StockAdjustment]: ...

    def save_stock_adjustment(
        self,
        scope: Scope,
        adjustment: StockAdjustment,
    ) -> StockAdjustment: ...

    def mark_stock_adjustment_reverted(
        self,
        scope: Scope,
        adjustment_id: str,
    ) -> StockAdjustment | None: ...

    def list_detectability(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[DetectabilityRecord]: ...

    def list_reorder_suggestions(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[ReorderSuggestion]: ...

    def save_reorder_suggestion(
        self,
        scope: Scope,
        suggestion: ReorderSuggestion,
    ) -> ReorderSuggestion: ...

    def list_recovery_tracking(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[RecoveryTracking]: ...

    def save_recovery_tracking(
        self,
        scope: Scope,
        record: RecoveryTracking,
    ) -> RecoveryTracking: ...

    def list_store_health_weekly(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[StoreHealthWeekly]: ...

    def save_store_health_weekly(
        self,
        scope: Scope,
        record: StoreHealthWeekly,
    ) -> StoreHealthWeekly: ...

    def list_chart_series(
        self,
        scope: Scope,
        *,
        store_id: str,
        sku_id: str,
    ) -> list[ChartSeriesPoint]: ...

    def list_filter_states(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[FilterState]: ...

    def save_filter_state(
        self,
        scope: Scope,
        state: FilterState,
    ) -> FilterState: ...

    def get_filter_state(
        self,
        scope: Scope,
        *,
        store_id: str,
        sku_id: str,
    ) -> FilterState | None: ...

    def get_verdict_by_idempotency_key(
        self,
        scope: Scope,
        *,
        idempotency_key: str,
    ) -> Verdict | None: ...

    def get_stock_adjustment_for_verdict(
        self,
        scope: Scope,
        *,
        verdict_id: str,
    ) -> StockAdjustment | None: ...

    def get_reorder_suggestion_for_verdict(
        self,
        scope: Scope,
        *,
        verdict_id: str,
    ) -> ReorderSuggestion | None: ...

    def record_verdict_closure_atomic(
        self,
        scope: Scope,
        *,
        verdict: Verdict,
        stock_adjustment: StockAdjustment | None,
        filter_state: FilterState | None,
        reorder_suggestion: ReorderSuggestion | None,
        audit_events: Sequence[tuple[str, str, str, dict[str, Any]]],
        now: datetime,
    ) -> tuple[
        bool,
        Verdict,
        StockAdjustment | None,
        ReorderSuggestion | None,
        FilterState | None,
        tuple[AuditEntry, ...],
    ]: ...


class AuditRepository(Protocol):
    """Append-only hash-chained audit repository (no update or delete)."""

    def append_entry(self, entry: AuditEntry) -> AuditEntry: ...

    def list_entries(self, *, limit: int = 100) -> list[AuditEntry]: ...

    def list_entries_paginated(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        action: str | None = None,
    ) -> tuple[list[AuditEntry], int]: ...

    def get_latest_entry(self) -> AuditEntry | None: ...


class AuthRepository(Protocol):
    """Authentication, session, invite, reset-token, and access-request repository."""

    def get_user_by_id(self, user_id: str) -> User | None: ...

    def get_user_by_username(self, username: str) -> User | None: ...

    def get_user_store_ids(self, user_id: str) -> frozenset[str]: ...

    def create_user(self, user: User, store_ids: tuple[str, ...]) -> User: ...

    def set_user_password_hash(self, user_id: str, *, new_password_hash: str) -> None: ...

    def create_session(self, session: SessionRecord) -> SessionRecord: ...

    def get_session_by_hash(self, session_hash: str) -> SessionRecord | None: ...

    def touch_session_idle(self, session_hash: str, *, idle_expires_at: datetime) -> None: ...

    def revoke_session(self, session_hash: str) -> None: ...

    def revoke_user_sessions(self, user_id: str) -> None: ...

    def create_invite(self, invite: Invite) -> Invite: ...

    def get_invite_by_code_hash(self, code_hash: str) -> Invite | None: ...

    def mark_invite_used(self, invite_id: str, *, used_at: datetime) -> bool: ...

    def create_access_request(self, request: AccessRequest) -> AccessRequest: ...

    def get_access_request(self, request_id: str) -> AccessRequest | None: ...

    def resolve_access_request(
        self,
        request_id: str,
        *,
        status: AccessRequestStatus,
        assigned_role: Role | None,
        assigned_store_ids: tuple[str, ...],
        reviewed_by: str,
        reviewed_at: datetime,
    ) -> AccessRequest | None: ...

    def create_password_reset(self, token: PasswordResetToken) -> PasswordResetToken: ...

    def get_password_reset_by_hash(self, token_hash: str) -> PasswordResetToken | None: ...

    def consume_password_reset(self, reset_id: str, *, used_at: datetime) -> bool: ...

    def list_users(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[tuple[User, tuple[str, ...]]], int]: ...

    def set_user_active(self, user_id: str, *, is_active: bool) -> User | None: ...

    def list_invites(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Invite], int]: ...

    def list_access_requests(
        self,
        *,
        status: AccessRequestStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AccessRequest], int]: ...


class SystemMetadataRepository(Protocol):
    """Non-store-scoped catalog, systemic aggregate, config, and ingest metadata."""

    def list_skus(self) -> list[Sku]: ...

    def get_sku(self, sku_id: str) -> Sku | None: ...

    def get_skus_by_ids(self, sku_ids: Sequence[str]) -> dict[str, Sku]: ...

    def list_systemic_issues(self, *, issue_date: date | None = None) -> list[SystemicIssue]: ...

    def list_systemic_issues_paginated(
        self,
        *,
        issue_date: date | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[SystemicIssue], int]: ...

    def get_latest_config(self) -> ConfigVersion | None: ...

    def list_config_versions(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ConfigVersion], int]: ...

    def list_ingest_runs(self, *, limit: int = 50) -> list[IngestRun]: ...

    def get_ingest_run(self, run_id: str) -> IngestRun | None: ...

    def count_table_rows(self) -> dict[str, int]: ...

    def check_connection(self) -> bool: ...

    def get_completed_ingest_by_sha256(self, file_sha256: str) -> IngestRun | None: ...

    def record_ingest_run(
        self,
        run: IngestRun,
        quarantine_rows: list[QuarantineRow],
    ) -> IngestRun: ...

    def upsert_stores_and_skus(
        self,
        stores: list[Store],
        skus: list[Sku],
    ) -> None: ...

    def save_config_version(self, config: ConfigVersion) -> ConfigVersion: ...

    def list_quarantine_rows(self, run_id: str) -> list[QuarantineRow]: ...

    def list_all_store_ids(self) -> tuple[str, ...]: ...

    def list_store_formats(self) -> dict[str, str]: ...

    def replace_candidates_for_source(
        self,
        source: str,
        candidates: list[Candidate],
    ) -> int: ...

    def replace_filter_states_for_source(
        self,
        source: str,
        states: list[FilterState],
    ) -> int: ...

    def replace_systemic_issues_for_source(
        self,
        source: str,
        issues: list[SystemicIssue],
    ) -> int: ...

    def replace_detectability_for_source(
        self,
        source: str,
        records: list[DetectabilityRecord],
    ) -> int: ...
