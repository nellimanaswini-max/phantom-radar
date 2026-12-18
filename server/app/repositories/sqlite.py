"""SQLAlchemy 2 repository adapters (compatible with SQLite and PostgreSQL)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import Engine, create_engine, delete, func, insert, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.domain.audit import GENESIS_PREV_HASH, compute_audit_hash
from app.domain.models import (
    AccessRequest,
    AccessRequestStatus,
    AuditEntry,
    Candidate,
    CandidateScopeFlag,
    CandidateType,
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
    SourceKind,
    StockAdjustment,
    Store,
    StoreHealthWeekly,
    SystemicIssue,
    User,
    Verdict,
    VerdictReasonCode,
)
from app.domain.scope import Role, Scope
from app.repositories.base import ScopeError
from app.repositories.orm import (
    AccessRequestORM,
    AuditLogORM,
    CandidateORM,
    ChartSeriesORM,
    ConfigVersionORM,
    DetectabilityORM,
    FilterStateORM,
    IngestRunORM,
    InviteORM,
    PasswordResetTokenORM,
    QuarantineRowORM,
    RecoveryTrackingORM,
    ReorderSuggestionORM,
    SessionORM,
    SkuORM,
    StockAdjustmentORM,
    StoreHealthWeeklyORM,
    StoreORM,
    SystemicIssueORM,
    UserORM,
    UserStoreAccessORM,
    VerdictORM,
)


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine for SQLite or PostgreSQL."""
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, future=True, connect_args=connect_args)


def create_session_factory(database_url: str) -> sessionmaker[Session]:
    """Create a SQLAlchemy sessionmaker bound to `database_url`."""
    engine = create_db_engine(database_url)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _as_utc(dt: datetime) -> datetime:
    """Ensure datetimes read from SQLite carry explicit UTC timezone info."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _as_utc_opt(dt: datetime | None) -> datetime | None:
    """Ensure optional datetimes read from SQLite carry explicit UTC timezone info."""
    return _as_utc(dt) if dt is not None else None


def _allowed_store_ids(scope: Scope, store_id: str | None = None) -> tuple[str, ...]:
    """Resolve effective store IDs allowed under `scope`, returning empty tuple if none."""
    if scope.is_empty():
        return ()
    if store_id is None:
        return tuple(sorted(scope.allowed_store_ids))
    return (store_id,) if scope.allows_store(store_id) else ()


def _to_store(row: StoreORM) -> Store:
    return Store(
        store_id=row.store_id,
        name=row.name,
        store_format=row.store_format,
        region=row.region,
        timezone=row.timezone,
        source=SourceKind(row.source),
        created_at=_as_utc(row.created_at),
        size_sqft=row.size_sqft,
        city=row.city,
        state=row.state,
        city_tier=row.city_tier,
        opening_date=row.opening_date,
        label_split=row.label_split,
    )


def _to_candidate(row: CandidateORM) -> Candidate:
    return Candidate(
        candidate_id=row.candidate_id,
        candidate_date=row.candidate_date,
        store_id=row.store_id,
        sku_id=row.sku_id,
        score=row.score,
        candidate_type=CandidateType(row.candidate_type),
        reason=row.reason,
        evidence=dict(row.evidence_json),
        onset_earliest=row.onset_earliest,
        onset_most_likely=row.onset_most_likely,
        cause_hypotheses=[dict(item) for item in row.cause_hypotheses_json],
        scope_flag=CandidateScopeFlag(row.scope_flag),
        source=SourceKind(row.source),
        created_at=_as_utc(row.created_at),
    )


def _to_verdict(row: VerdictORM) -> Verdict:
    return Verdict(
        verdict_id=row.verdict_id,
        verdict_date=row.verdict_date,
        store_id=row.store_id,
        sku_id=row.sku_id,
        user_id=row.user_id,
        user_role=Role(row.user_role),
        reason_code=VerdictReasonCode(row.reason_code),
        idempotency_key=row.idempotency_key,
        notes=row.notes,
        source=SourceKind(row.source),
        created_at=_as_utc(row.created_at),
    )


def _to_stock_adjustment(row: StockAdjustmentORM) -> StockAdjustment:
    return StockAdjustment(
        adjustment_id=row.adjustment_id,
        verdict_id=row.verdict_id,
        adjustment_date=row.adjustment_date,
        store_id=row.store_id,
        sku_id=row.sku_id,
        previous_on_hand=row.previous_on_hand,
        new_on_hand=row.new_on_hand,
        is_reverted=row.is_reverted,
        source=SourceKind(row.source),
        created_at=_as_utc(row.created_at),
    )


def _to_reorder_suggestion(row: ReorderSuggestionORM) -> ReorderSuggestion:
    return ReorderSuggestion(
        suggestion_id=row.suggestion_id,
        verdict_id=row.verdict_id,
        suggestion_date=row.suggestion_date,
        store_id=row.store_id,
        sku_id=row.sku_id,
        expected_daily_demand=row.expected_daily_demand,
        lead_time_days=row.lead_time_days,
        suggested_qty=row.suggested_qty,
        source=SourceKind(row.source),
        created_at=_as_utc(row.created_at),
    )


def _to_filter_state(row: FilterStateORM) -> FilterState:
    return FilterState(
        store_id=row.store_id,
        sku_id=row.sku_id,
        last_date=row.last_date,
        posterior_phantom=row.posterior_phantom,
        expected_demand=row.expected_demand,
        silent_days=row.silent_days,
        state_payload=dict(row.state_payload_json),
        source=SourceKind(row.source),
        updated_at=_as_utc(row.updated_at),
    )


def _to_sku(row: SkuORM) -> Sku:
    return Sku(
        sku_id=row.sku_id,
        name=row.name,
        category=row.category,
        unit_price=row.unit_price,
        unit_margin=row.unit_margin,
        source=SourceKind(row.source),
        created_at=_as_utc(row.created_at),
        sub_category=row.sub_category,
        brand=row.brand,
        pack_size=row.pack_size,
        unit_cost=row.unit_cost,
        shelf_life_class=row.shelf_life_class,
        case_pack=row.case_pack,
    )


class SQLAlchemyStoreRepository:
    """Store-scoped repository enforcing `Scope` on every store query and write."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def list_stores(self, scope: Scope) -> list[Store]:
        """Return only stores present in `scope.allowed_store_ids`."""
        allowed = _allowed_store_ids(scope)
        if not allowed:
            return []
        with self._session_factory() as db:
            stmt = (
                select(StoreORM).where(StoreORM.store_id.in_(allowed)).order_by(StoreORM.store_id)
            )
            return [_to_store(row) for row in db.scalars(stmt).all()]

    def get_store(self, scope: Scope, store_id: str) -> Store | None:
        """Return a single store only if `store_id` is inside `scope`."""
        allowed = _allowed_store_ids(scope, store_id)
        if not allowed:
            return None
        with self._session_factory() as db:
            stmt = select(StoreORM).where(StoreORM.store_id.in_(allowed))
            row = db.scalars(stmt).first()
            return _to_store(row) if row is not None else None

    def list_candidates(
        self,
        scope: Scope,
        *,
        candidate_date: date | None = None,
        store_id: str | None = None,
    ) -> list[Candidate]:
        """List ranked candidates filtered strictly by `scope`."""
        allowed = _allowed_store_ids(scope, store_id)
        if not allowed:
            return []
        with self._session_factory() as db:
            stmt = select(CandidateORM).where(CandidateORM.store_id.in_(allowed))
            if candidate_date is not None:
                stmt = stmt.where(CandidateORM.candidate_date == candidate_date)
            stmt = stmt.order_by(CandidateORM.score.desc(), CandidateORM.sku_id.asc())
            return [_to_candidate(row) for row in db.scalars(stmt).all()]

    def list_candidate_dates(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[date]:
        """List distinct candidate dates available within `scope` (newest first)."""
        allowed = _allowed_store_ids(scope, store_id)
        if not allowed:
            return []
        with self._session_factory() as db:
            stmt = (
                select(CandidateORM.candidate_date)
                .where(CandidateORM.store_id.in_(allowed))
                .distinct()
                .order_by(CandidateORM.candidate_date.desc())
            )
            return list(db.scalars(stmt).all())

    def get_candidate(self, scope: Scope, candidate_id: str) -> Candidate | None:
        """Return a candidate only if its `store_id` is within `scope`."""
        allowed = _allowed_store_ids(scope)
        if not allowed:
            return None
        with self._session_factory() as db:
            stmt = select(CandidateORM).where(
                CandidateORM.candidate_id == candidate_id,
                CandidateORM.store_id.in_(allowed),
            )
            row = db.scalars(stmt).first()
            return _to_candidate(row) if row is not None else None

    def list_verdicts(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
        sku_id: str | None = None,
    ) -> list[Verdict]:
        """List verdicts filtered strictly by `scope`."""
        allowed = _allowed_store_ids(scope, store_id)
        if not allowed:
            return []
        with self._session_factory() as db:
            stmt = select(VerdictORM).where(VerdictORM.store_id.in_(allowed))
            if sku_id is not None:
                stmt = stmt.where(VerdictORM.sku_id == sku_id)
            stmt = stmt.order_by(VerdictORM.created_at.desc())
            return [_to_verdict(row) for row in db.scalars(stmt).all()]

    def get_verdict(self, scope: Scope, verdict_id: str) -> Verdict | None:
        """Return a single verdict only if its store is within `scope`."""
        allowed = _allowed_store_ids(scope)
        if not allowed:
            return None
        with self._session_factory() as db:
            stmt = select(VerdictORM).where(
                VerdictORM.verdict_id == verdict_id,
                VerdictORM.store_id.in_(allowed),
            )
            row = db.scalars(stmt).first()
            return _to_verdict(row) if row is not None else None

    def append_verdict(self, scope: Scope, verdict: Verdict) -> Verdict:
        """Append a new immutable verdict if `verdict.store_id` is inside `scope`."""
        if not scope.allows_store(verdict.store_id):
            raise ScopeError("Cannot append verdict for a store outside Scope.")
        with self._session_factory() as db:
            row = VerdictORM(
                verdict_id=verdict.verdict_id,
                verdict_date=verdict.verdict_date,
                store_id=verdict.store_id,
                sku_id=verdict.sku_id,
                user_id=verdict.user_id,
                user_role=str(verdict.user_role),
                reason_code=str(verdict.reason_code),
                idempotency_key=verdict.idempotency_key,
                notes=verdict.notes,
                source=str(verdict.source),
                created_at=verdict.created_at,
            )
            db.add(row)
            db.commit()
            return verdict

    def list_stock_adjustments(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[StockAdjustment]:
        """List stock adjustments filtered strictly by `scope`."""
        allowed = _allowed_store_ids(scope, store_id)
        if not allowed:
            return []
        with self._session_factory() as db:
            stmt = (
                select(StockAdjustmentORM)
                .where(StockAdjustmentORM.store_id.in_(allowed))
                .order_by(StockAdjustmentORM.created_at.desc())
            )
            return [
                StockAdjustment(
                    adjustment_id=r.adjustment_id,
                    verdict_id=r.verdict_id,
                    adjustment_date=r.adjustment_date,
                    store_id=r.store_id,
                    sku_id=r.sku_id,
                    previous_on_hand=r.previous_on_hand,
                    new_on_hand=r.new_on_hand,
                    is_reverted=r.is_reverted,
                    source=SourceKind(r.source),
                    created_at=_as_utc(r.created_at),
                )
                for r in db.scalars(stmt).all()
            ]

    def save_stock_adjustment(
        self,
        scope: Scope,
        adjustment: StockAdjustment,
    ) -> StockAdjustment:
        """Persist a stock adjustment row if `adjustment.store_id` is inside `scope`."""
        if not scope.allows_store(adjustment.store_id):
            raise ScopeError("Cannot save stock adjustment outside Scope.")
        with self._session_factory() as db:
            row = StockAdjustmentORM(
                adjustment_id=adjustment.adjustment_id,
                verdict_id=adjustment.verdict_id,
                adjustment_date=adjustment.adjustment_date,
                store_id=adjustment.store_id,
                sku_id=adjustment.sku_id,
                previous_on_hand=adjustment.previous_on_hand,
                new_on_hand=adjustment.new_on_hand,
                is_reverted=adjustment.is_reverted,
                source=str(adjustment.source),
                created_at=adjustment.created_at,
            )
            db.add(row)
            db.commit()
            return adjustment

    def mark_stock_adjustment_reverted(
        self,
        scope: Scope,
        adjustment_id: str,
    ) -> StockAdjustment | None:
        """Mark an adjustment reverted inside `scope` (for verdict undo window)."""
        allowed = _allowed_store_ids(scope)
        if not allowed:
            return None
        with self._session_factory() as db:
            stmt = select(StockAdjustmentORM).where(
                StockAdjustmentORM.adjustment_id == adjustment_id,
                StockAdjustmentORM.store_id.in_(allowed),
            )
            row = db.scalars(stmt).first()
            if row is None:
                return None
            row.is_reverted = True
            db.commit()
            db.refresh(row)
            return StockAdjustment(
                adjustment_id=row.adjustment_id,
                verdict_id=row.verdict_id,
                adjustment_date=row.adjustment_date,
                store_id=row.store_id,
                sku_id=row.sku_id,
                previous_on_hand=row.previous_on_hand,
                new_on_hand=row.new_on_hand,
                is_reverted=row.is_reverted,
                source=SourceKind(row.source),
                created_at=_as_utc(row.created_at),
            )

    def list_detectability(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[DetectabilityRecord]:
        """List SKU-store detectability records filtered strictly by `scope`."""
        allowed = _allowed_store_ids(scope, store_id)
        if not allowed:
            return []
        with self._session_factory() as db:
            stmt = (
                select(DetectabilityORM)
                .where(DetectabilityORM.store_id.in_(allowed))
                .order_by(DetectabilityORM.store_id, DetectabilityORM.sku_id)
            )
            return [
                DetectabilityRecord(
                    record_id=r.record_id,
                    store_id=r.store_id,
                    sku_id=r.sku_id,
                    expected_daily_demand=r.expected_daily_demand,
                    days_to_detect=r.days_to_detect,
                    is_blind_spot=r.is_blind_spot,
                    cycle_count_cadence_days=r.cycle_count_cadence_days,
                    source=SourceKind(r.source),
                    updated_at=_as_utc(r.updated_at),
                )
                for r in db.scalars(stmt).all()
            ]

    def list_reorder_suggestions(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[ReorderSuggestion]:
        """List reorder suggestions filtered strictly by `scope`."""
        allowed = _allowed_store_ids(scope, store_id)
        if not allowed:
            return []
        with self._session_factory() as db:
            stmt = (
                select(ReorderSuggestionORM)
                .where(ReorderSuggestionORM.store_id.in_(allowed))
                .order_by(ReorderSuggestionORM.created_at.desc())
            )
            return [
                ReorderSuggestion(
                    suggestion_id=r.suggestion_id,
                    verdict_id=r.verdict_id,
                    suggestion_date=r.suggestion_date,
                    store_id=r.store_id,
                    sku_id=r.sku_id,
                    expected_daily_demand=r.expected_daily_demand,
                    lead_time_days=r.lead_time_days,
                    suggested_qty=r.suggested_qty,
                    source=SourceKind(r.source),
                    created_at=_as_utc(r.created_at),
                )
                for r in db.scalars(stmt).all()
            ]

    def save_reorder_suggestion(
        self,
        scope: Scope,
        suggestion: ReorderSuggestion,
    ) -> ReorderSuggestion:
        """Persist a reorder suggestion if `suggestion.store_id` is inside `scope`."""
        if not scope.allows_store(suggestion.store_id):
            raise ScopeError("Cannot save reorder suggestion outside Scope.")
        with self._session_factory() as db:
            row = ReorderSuggestionORM(
                suggestion_id=suggestion.suggestion_id,
                verdict_id=suggestion.verdict_id,
                suggestion_date=suggestion.suggestion_date,
                store_id=suggestion.store_id,
                sku_id=suggestion.sku_id,
                expected_daily_demand=suggestion.expected_daily_demand,
                lead_time_days=suggestion.lead_time_days,
                suggested_qty=suggestion.suggested_qty,
                source=str(suggestion.source),
                created_at=suggestion.created_at,
            )
            db.add(row)
            db.commit()
            return suggestion

    def list_recovery_tracking(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[RecoveryTracking]:
        """List post-fix recovery tracking filtered strictly by `scope`."""
        allowed = _allowed_store_ids(scope, store_id)
        if not allowed:
            return []
        with self._session_factory() as db:
            stmt = (
                select(RecoveryTrackingORM)
                .where(RecoveryTrackingORM.store_id.in_(allowed))
                .order_by(RecoveryTrackingORM.fix_date.desc())
            )
            return [
                RecoveryTracking(
                    tracking_id=r.tracking_id,
                    verdict_id=r.verdict_id,
                    store_id=r.store_id,
                    sku_id=r.sku_id,
                    fix_date=r.fix_date,
                    window_days=r.window_days,
                    observed_units=r.observed_units,
                    expected_units=r.expected_units,
                    recovery_ratio=r.recovery_ratio,
                    source=SourceKind(r.source),
                    updated_at=_as_utc(r.updated_at),
                )
                for r in db.scalars(stmt).all()
            ]

    def save_recovery_tracking(
        self,
        scope: Scope,
        record: RecoveryTracking,
    ) -> RecoveryTracking:
        """Persist or refresh recovery tracking if `record.store_id` is inside `scope`."""
        if not scope.allows_store(record.store_id):
            raise ScopeError("Cannot save recovery tracking outside Scope.")
        with self._session_factory() as db:
            existing = db.get(RecoveryTrackingORM, record.tracking_id)
            if existing is None:
                db.add(
                    RecoveryTrackingORM(
                        tracking_id=record.tracking_id,
                        verdict_id=record.verdict_id,
                        store_id=record.store_id,
                        sku_id=record.sku_id,
                        fix_date=record.fix_date,
                        window_days=record.window_days,
                        observed_units=record.observed_units,
                        expected_units=record.expected_units,
                        recovery_ratio=record.recovery_ratio,
                        source=str(record.source),
                        updated_at=record.updated_at,
                    )
                )
            else:
                existing.window_days = record.window_days
                existing.observed_units = record.observed_units
                existing.expected_units = record.expected_units
                existing.recovery_ratio = record.recovery_ratio
                existing.updated_at = record.updated_at
            db.commit()
            return record

    def list_store_health_weekly(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[StoreHealthWeekly]:
        """List weekly store health summaries filtered strictly by `scope`."""
        allowed = _allowed_store_ids(scope, store_id)
        if not allowed:
            return []
        with self._session_factory() as db:
            stmt = (
                select(StoreHealthWeeklyORM)
                .where(StoreHealthWeeklyORM.store_id.in_(allowed))
                .order_by(StoreHealthWeeklyORM.week_start.desc())
            )
            return [
                StoreHealthWeekly(
                    health_id=r.health_id,
                    week_start=r.week_start,
                    store_id=r.store_id,
                    phantom_rate_estimate=r.phantom_rate_estimate,
                    phantom_rate_ci_low=r.phantom_rate_ci_low,
                    phantom_rate_ci_high=r.phantom_rate_ci_high,
                    trend_delta=r.trend_delta,
                    cause_mix=dict(r.cause_mix_json),
                    blind_spot_count=r.blind_spot_count,
                    source=SourceKind(r.source),
                    created_at=_as_utc(r.created_at),
                )
                for r in db.scalars(stmt).all()
            ]

    def save_store_health_weekly(
        self,
        scope: Scope,
        record: StoreHealthWeekly,
    ) -> StoreHealthWeekly:
        """Persist weekly store health record if `record.store_id` is inside `scope`."""
        if not scope.allows_store(record.store_id):
            raise ScopeError("Cannot save store health outside Scope.")
        with self._session_factory() as db:
            stmt = select(StoreHealthWeeklyORM).where(
                StoreHealthWeeklyORM.week_start == record.week_start,
                StoreHealthWeeklyORM.store_id == record.store_id,
            )
            existing = db.scalars(stmt).first()
            if existing is None:
                db.add(
                    StoreHealthWeeklyORM(
                        health_id=record.health_id,
                        week_start=record.week_start,
                        store_id=record.store_id,
                        phantom_rate_estimate=record.phantom_rate_estimate,
                        phantom_rate_ci_low=record.phantom_rate_ci_low,
                        phantom_rate_ci_high=record.phantom_rate_ci_high,
                        trend_delta=record.trend_delta,
                        cause_mix_json=dict(record.cause_mix),
                        blind_spot_count=record.blind_spot_count,
                        source=str(record.source),
                        created_at=record.created_at,
                    )
                )
            else:
                existing.phantom_rate_estimate = record.phantom_rate_estimate
                existing.phantom_rate_ci_low = record.phantom_rate_ci_low
                existing.phantom_rate_ci_high = record.phantom_rate_ci_high
                existing.trend_delta = record.trend_delta
                existing.cause_mix_json = dict(record.cause_mix)
                existing.blind_spot_count = record.blind_spot_count
            db.commit()
            return record

    def list_chart_series(
        self,
        scope: Scope,
        *,
        store_id: str,
        sku_id: str,
    ) -> list[ChartSeriesPoint]:
        """List daily sales-vs-stock chart series only if `store_id` is in `scope`."""
        allowed = _allowed_store_ids(scope, store_id)
        if not allowed:
            return []
        with self._session_factory() as db:
            stmt = (
                select(ChartSeriesORM)
                .where(
                    ChartSeriesORM.store_id.in_(allowed),
                    ChartSeriesORM.sku_id == sku_id,
                )
                .order_by(ChartSeriesORM.series_date.asc())
            )
            return [
                ChartSeriesPoint(
                    point_id=r.point_id,
                    series_date=r.series_date,
                    store_id=r.store_id,
                    sku_id=r.sku_id,
                    units_sold=r.units_sold,
                    on_hand=r.on_hand,
                    on_promo=r.on_promo,
                    suspicion_score=r.suspicion_score,
                    source=SourceKind(r.source),
                )
                for r in db.scalars(stmt).all()
            ]

    def list_filter_states(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
    ) -> list[FilterState]:
        """List incremental filter states filtered strictly by `scope`."""
        allowed = _allowed_store_ids(scope, store_id)
        if not allowed:
            return []
        with self._session_factory() as db:
            stmt = (
                select(FilterStateORM)
                .where(FilterStateORM.store_id.in_(allowed))
                .order_by(FilterStateORM.store_id, FilterStateORM.sku_id)
            )
            return [
                FilterState(
                    store_id=r.store_id,
                    sku_id=r.sku_id,
                    last_date=r.last_date,
                    posterior_phantom=r.posterior_phantom,
                    expected_demand=r.expected_demand,
                    silent_days=r.silent_days,
                    state_payload=dict(r.state_payload_json),
                    source=SourceKind(r.source),
                    updated_at=_as_utc(r.updated_at),
                )
                for r in db.scalars(stmt).all()
            ]

    def save_filter_state(
        self,
        scope: Scope,
        state: FilterState,
    ) -> FilterState:
        """Persist a single store-SKU filter state row if `state.store_id` is inside `scope`."""
        if not scope.allows_store(state.store_id):
            raise ScopeError("Cannot save filter state outside Scope.")
        with self._session_factory() as db:
            existing = db.get(FilterStateORM, (state.store_id, state.sku_id))
            if existing is None:
                db.add(
                    FilterStateORM(
                        store_id=state.store_id,
                        sku_id=state.sku_id,
                        last_date=state.last_date,
                        posterior_phantom=state.posterior_phantom,
                        expected_demand=state.expected_demand,
                        silent_days=state.silent_days,
                        state_payload_json=dict(state.state_payload),
                        source=str(state.source),
                        updated_at=state.updated_at,
                    )
                )
            else:
                existing.last_date = state.last_date
                existing.posterior_phantom = state.posterior_phantom
                existing.expected_demand = state.expected_demand
                existing.silent_days = state.silent_days
                existing.state_payload_json = dict(state.state_payload)
                existing.updated_at = state.updated_at
            db.commit()
            return state

    def get_filter_state(
        self,
        scope: Scope,
        *,
        store_id: str,
        sku_id: str,
    ) -> FilterState | None:
        """Return saved filter state for `(store_id, sku_id)` only if inside `scope`."""
        if not scope.allows_store(store_id):
            return None
        with self._session_factory() as db:
            row = db.get(FilterStateORM, (store_id, sku_id))
            return _to_filter_state(row) if row is not None else None

    def get_verdict_by_idempotency_key(
        self,
        scope: Scope,
        *,
        idempotency_key: str,
    ) -> Verdict | None:
        """Return existing verdict for `idempotency_key` only if its store is in `scope`."""
        allowed = _allowed_store_ids(scope)
        if not allowed:
            return None
        with self._session_factory() as db:
            stmt = select(VerdictORM).where(
                VerdictORM.idempotency_key == idempotency_key,
                VerdictORM.store_id.in_(allowed),
            )
            row = db.scalars(stmt).first()
            return _to_verdict(row) if row is not None else None

    def get_stock_adjustment_for_verdict(
        self,
        scope: Scope,
        *,
        verdict_id: str,
    ) -> StockAdjustment | None:
        """Return stock adjustment linked to `verdict_id` strictly within `scope`."""
        allowed = _allowed_store_ids(scope)
        if not allowed:
            return None
        with self._session_factory() as db:
            stmt = select(StockAdjustmentORM).where(
                StockAdjustmentORM.verdict_id == verdict_id,
                StockAdjustmentORM.store_id.in_(allowed),
            )
            row = db.scalars(stmt).first()
            return _to_stock_adjustment(row) if row is not None else None

    def get_reorder_suggestion_for_verdict(
        self,
        scope: Scope,
        *,
        verdict_id: str,
    ) -> ReorderSuggestion | None:
        """Return reorder suggestion linked to `verdict_id` strictly within `scope`."""
        allowed = _allowed_store_ids(scope)
        if not allowed:
            return None
        with self._session_factory() as db:
            stmt = select(ReorderSuggestionORM).where(
                ReorderSuggestionORM.verdict_id == verdict_id,
                ReorderSuggestionORM.store_id.in_(allowed),
            )
            row = db.scalars(stmt).first()
            return _to_reorder_suggestion(row) if row is not None else None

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
    ]:
        """Write verdict, optional closure artifacts, and audit chain in one transaction."""
        if not scope.allows_store(verdict.store_id):
            raise ScopeError("Cannot record verdict for a store outside Scope.")

        def _load_existing(
            db: Session,
        ) -> (
            tuple[
                bool,
                Verdict,
                StockAdjustment | None,
                ReorderSuggestion | None,
                FilterState | None,
                tuple[AuditEntry, ...],
            ]
            | None
        ):
            existing = db.scalars(
                select(VerdictORM).where(VerdictORM.idempotency_key == verdict.idempotency_key)
            ).first()
            if existing is None:
                return None
            if not scope.allows_store(existing.store_id) or existing.store_id != verdict.store_id:
                raise ScopeError("Idempotency key belongs to another store or outside Scope.")
            adj_row = db.scalars(
                select(StockAdjustmentORM).where(
                    StockAdjustmentORM.verdict_id == existing.verdict_id
                )
            ).first()
            reord_row = db.scalars(
                select(ReorderSuggestionORM).where(
                    ReorderSuggestionORM.verdict_id == existing.verdict_id
                )
            ).first()
            fs_row = db.get(FilterStateORM, (existing.store_id, existing.sku_id))
            return (
                True,
                _to_verdict(existing),
                _to_stock_adjustment(adj_row) if adj_row is not None else None,
                _to_reorder_suggestion(reord_row) if reord_row is not None else None,
                _to_filter_state(fs_row) if fs_row is not None else None,
                (),
            )

        with self._session_factory() as db:
            replay = _load_existing(db)
            if replay is not None:
                return replay

            db.add(
                VerdictORM(
                    verdict_id=verdict.verdict_id,
                    verdict_date=verdict.verdict_date,
                    store_id=verdict.store_id,
                    sku_id=verdict.sku_id,
                    user_id=verdict.user_id,
                    user_role=str(verdict.user_role),
                    reason_code=str(verdict.reason_code),
                    idempotency_key=verdict.idempotency_key,
                    notes=verdict.notes,
                    source=str(verdict.source),
                    created_at=verdict.created_at,
                )
            )
            if stock_adjustment is not None:
                if not scope.allows_store(stock_adjustment.store_id):
                    raise ScopeError("Cannot save stock adjustment outside Scope.")
                db.add(
                    StockAdjustmentORM(
                        adjustment_id=stock_adjustment.adjustment_id,
                        verdict_id=stock_adjustment.verdict_id,
                        adjustment_date=stock_adjustment.adjustment_date,
                        store_id=stock_adjustment.store_id,
                        sku_id=stock_adjustment.sku_id,
                        previous_on_hand=stock_adjustment.previous_on_hand,
                        new_on_hand=stock_adjustment.new_on_hand,
                        is_reverted=stock_adjustment.is_reverted,
                        source=str(stock_adjustment.source),
                        created_at=stock_adjustment.created_at,
                    )
                )
            if filter_state is not None:
                if not scope.allows_store(filter_state.store_id):
                    raise ScopeError("Cannot save filter state outside Scope.")
                existing_fs = db.get(FilterStateORM, (filter_state.store_id, filter_state.sku_id))
                if existing_fs is None:
                    db.add(
                        FilterStateORM(
                            store_id=filter_state.store_id,
                            sku_id=filter_state.sku_id,
                            last_date=filter_state.last_date,
                            posterior_phantom=filter_state.posterior_phantom,
                            expected_demand=filter_state.expected_demand,
                            silent_days=filter_state.silent_days,
                            state_payload_json=dict(filter_state.state_payload),
                            source=str(filter_state.source),
                            updated_at=filter_state.updated_at,
                        )
                    )
                else:
                    existing_fs.last_date = filter_state.last_date
                    existing_fs.posterior_phantom = filter_state.posterior_phantom
                    existing_fs.expected_demand = filter_state.expected_demand
                    existing_fs.silent_days = filter_state.silent_days
                    existing_fs.state_payload_json = dict(filter_state.state_payload)
                    existing_fs.updated_at = filter_state.updated_at
            if reorder_suggestion is not None:
                if not scope.allows_store(reorder_suggestion.store_id):
                    raise ScopeError("Cannot save reorder suggestion outside Scope.")
                db.add(
                    ReorderSuggestionORM(
                        suggestion_id=reorder_suggestion.suggestion_id,
                        verdict_id=reorder_suggestion.verdict_id,
                        suggestion_date=reorder_suggestion.suggestion_date,
                        store_id=reorder_suggestion.store_id,
                        sku_id=reorder_suggestion.sku_id,
                        expected_daily_demand=reorder_suggestion.expected_daily_demand,
                        lead_time_days=reorder_suggestion.lead_time_days,
                        suggested_qty=reorder_suggestion.suggested_qty,
                        source=str(reorder_suggestion.source),
                        created_at=reorder_suggestion.created_at,
                    )
                )

            latest_audit = db.scalars(
                select(AuditLogORM).order_by(AuditLogORM.seq.desc()).limit(1)
            ).first()
            next_seq = 1 if latest_audit is None else latest_audit.seq + 1
            prev_hash = GENESIS_PREV_HASH if latest_audit is None else latest_audit.entry_hash
            ts_norm = now if now.tzinfo is not None else now.replace(tzinfo=UTC)
            created_audits: list[AuditEntry] = []
            for action, target_type, target_id, details in audit_events:
                entry_hash = compute_audit_hash(
                    seq=next_seq,
                    prev_hash=prev_hash,
                    action=action,
                    target_type=target_type,
                    target_id=target_id,
                    details=details,
                    created_at=ts_norm,
                )
                entry = AuditEntry(
                    audit_id=f"aud_{uuid.uuid4().hex[:16]}",
                    seq=next_seq,
                    actor_user_id=scope.user_id,
                    action=action,
                    target_type=target_type,
                    target_id=target_id,
                    details=dict(details),
                    prev_hash=prev_hash,
                    entry_hash=entry_hash,
                    source=verdict.source,
                    created_at=ts_norm,
                )
                db.add(
                    AuditLogORM(
                        audit_id=entry.audit_id,
                        seq=entry.seq,
                        actor_user_id=entry.actor_user_id,
                        action=entry.action,
                        target_type=entry.target_type,
                        target_id=entry.target_id,
                        details_json=dict(entry.details),
                        prev_hash=entry.prev_hash,
                        entry_hash=entry.entry_hash,
                        source=str(entry.source),
                        created_at=entry.created_at,
                    )
                )
                created_audits.append(entry)
                next_seq += 1
                prev_hash = entry_hash

            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                replay_after = _load_existing(db)
                if replay_after is not None:
                    return replay_after
                raise

            return (
                False,
                verdict,
                stock_adjustment,
                reorder_suggestion,
                filter_state,
                tuple(created_audits),
            )


class SQLAlchemyAuditRepository:
    """Append-only hash-chained audit repository (no update or delete path)."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def append_entry(self, entry: AuditEntry) -> AuditEntry:
        """Append a single immutable audit log entry."""
        with self._session_factory() as db:
            row = AuditLogORM(
                audit_id=entry.audit_id,
                seq=entry.seq,
                actor_user_id=entry.actor_user_id,
                action=entry.action,
                target_type=entry.target_type,
                target_id=entry.target_id,
                details_json=dict(entry.details),
                prev_hash=entry.prev_hash,
                entry_hash=entry.entry_hash,
                source=str(entry.source),
                created_at=entry.created_at,
            )
            db.add(row)
            db.commit()
            return entry

    def list_entries(self, *, limit: int = 100) -> list[AuditEntry]:
        """List audit log entries ordered by sequence ascending."""
        with self._session_factory() as db:
            stmt = select(AuditLogORM).order_by(AuditLogORM.seq.asc()).limit(limit)
            return [
                AuditEntry(
                    audit_id=r.audit_id,
                    seq=r.seq,
                    actor_user_id=r.actor_user_id,
                    action=r.action,
                    target_type=r.target_type,
                    target_id=r.target_id,
                    details=dict(r.details_json),
                    prev_hash=r.prev_hash,
                    entry_hash=r.entry_hash,
                    source=SourceKind(r.source),
                    created_at=_as_utc(r.created_at),
                )
                for r in db.scalars(stmt).all()
            ]

    def get_latest_entry(self) -> AuditEntry | None:
        """Return the highest-sequence audit entry, or None if empty."""
        with self._session_factory() as db:
            stmt = select(AuditLogORM).order_by(AuditLogORM.seq.desc()).limit(1)
            row = db.scalars(stmt).first()
            if row is None:
                return None
            return AuditEntry(
                audit_id=row.audit_id,
                seq=row.seq,
                actor_user_id=row.actor_user_id,
                action=row.action,
                target_type=row.target_type,
                target_id=row.target_id,
                details=dict(row.details_json),
                prev_hash=row.prev_hash,
                entry_hash=row.entry_hash,
                source=SourceKind(row.source),
                created_at=_as_utc(row.created_at),
            )

    def list_entries_paginated(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        action: str | None = None,
    ) -> tuple[list[AuditEntry], int]:
        """List audit entries (newest seq first) with total count for admin viewer."""
        with self._session_factory() as db:
            base_stmt = select(AuditLogORM)
            count_stmt = select(func.count()).select_from(AuditLogORM)
            if action is not None:
                base_stmt = base_stmt.where(AuditLogORM.action == action)
                count_stmt = count_stmt.where(AuditLogORM.action == action)
            total = int(db.scalar(count_stmt) or 0)
            stmt = base_stmt.order_by(AuditLogORM.seq.desc()).offset(offset).limit(limit)
            rows = [
                AuditEntry(
                    audit_id=r.audit_id,
                    seq=r.seq,
                    actor_user_id=r.actor_user_id,
                    action=r.action,
                    target_type=r.target_type,
                    target_id=r.target_id,
                    details=dict(r.details_json),
                    prev_hash=r.prev_hash,
                    entry_hash=r.entry_hash,
                    source=SourceKind(r.source),
                    created_at=_as_utc(r.created_at),
                )
                for r in db.scalars(stmt).all()
            ]
            return rows, total


class SQLAlchemyAuthRepository:
    """Authentication, session, invite, and access-request repository."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get_user_by_id(self, user_id: str) -> User | None:
        """Fetch user by id."""
        with self._session_factory() as db:
            row = db.get(UserORM, user_id)
            return self._to_user(row) if row is not None else None

    def get_user_by_username(self, username: str) -> User | None:
        """Fetch user by username."""
        with self._session_factory() as db:
            row = db.scalars(select(UserORM).where(UserORM.username == username)).first()
            return self._to_user(row) if row is not None else None

    def get_user_store_ids(self, user_id: str) -> frozenset[str]:
        """Fetch permitted store ids assigned to `user_id`."""
        with self._session_factory() as db:
            stmt = select(UserStoreAccessORM.store_id).where(UserStoreAccessORM.user_id == user_id)
            return frozenset(db.scalars(stmt).all())

    def create_user(self, user: User, store_ids: tuple[str, ...]) -> User:
        """Persist a new user and their assigned store access rows."""
        with self._session_factory() as db:
            db.add(
                UserORM(
                    user_id=user.user_id,
                    username=user.username,
                    password_hash=user.password_hash,
                    role=str(user.role),
                    is_active=user.is_active,
                    source=str(user.source),
                    created_at=user.created_at,
                )
            )
            for sid in store_ids:
                db.add(
                    UserStoreAccessORM(
                        user_id=user.user_id,
                        store_id=sid,
                        source=str(user.source),
                        granted_at=user.created_at,
                    )
                )
            db.commit()
            return user

    def create_session(self, session: SessionRecord) -> SessionRecord:
        """Persist a hashed session record."""
        with self._session_factory() as db:
            db.add(
                SessionORM(
                    session_hash=session.session_hash,
                    user_id=session.user_id,
                    expires_at=session.expires_at,
                    idle_expires_at=session.idle_expires_at,
                    revoked_at=session.revoked_at,
                    metadata_json=dict(session.metadata),
                    source=str(session.source),
                    created_at=session.created_at,
                )
            )
            db.commit()
            return session

    def get_session_by_hash(self, session_hash: str) -> SessionRecord | None:
        """Look up a session by its SHA-256 hash."""
        with self._session_factory() as db:
            row = db.get(SessionORM, session_hash)
            if row is None:
                return None
            return SessionRecord(
                session_hash=row.session_hash,
                user_id=row.user_id,
                expires_at=_as_utc(row.expires_at),
                idle_expires_at=_as_utc(row.idle_expires_at),
                revoked_at=_as_utc_opt(row.revoked_at),
                source=SourceKind(row.source),
                created_at=_as_utc(row.created_at),
                metadata=dict(row.metadata_json),
            )

    def touch_session_idle(self, session_hash: str, *, idle_expires_at: datetime) -> None:
        """Advance sliding idle expiration for an active session."""
        with self._session_factory() as db:
            db.execute(
                update(SessionORM)
                .where(
                    SessionORM.session_hash == session_hash,
                    SessionORM.revoked_at.is_(None),
                )
                .values(idle_expires_at=idle_expires_at)
            )
            db.commit()

    def revoke_session(self, session_hash: str) -> None:
        """Revoke an existing session by hash."""
        with self._session_factory() as db:
            db.execute(
                update(SessionORM)
                .where(SessionORM.session_hash == session_hash)
                .values(revoked_at=datetime.now(UTC))
            )
            db.commit()

    def revoke_user_sessions(self, user_id: str) -> None:
        """Revoke all active sessions for `user_id`."""
        with self._session_factory() as db:
            db.execute(
                update(SessionORM)
                .where(SessionORM.user_id == user_id, SessionORM.revoked_at.is_(None))
                .values(revoked_at=datetime.now(UTC))
            )
            db.commit()

    def create_invite(self, invite: Invite) -> Invite:
        """Persist a single-use invite (code stored hashed)."""
        with self._session_factory() as db:
            db.add(
                InviteORM(
                    invite_id=invite.invite_id,
                    code_hash=invite.code_hash,
                    role=str(invite.role),
                    store_scope_json=list(invite.store_ids),
                    expires_at=invite.expires_at,
                    is_used=invite.used_at is not None,
                    used_at=invite.used_at,
                    created_by=invite.created_by,
                    source=str(invite.source),
                    created_at=invite.created_at,
                )
            )
            db.commit()
            return invite

    def get_invite_by_code_hash(self, code_hash: str) -> Invite | None:
        """Look up an invite by hashed invite code."""
        with self._session_factory() as db:
            row = db.scalars(select(InviteORM).where(InviteORM.code_hash == code_hash)).first()
            if row is None:
                return None
            return Invite(
                invite_id=row.invite_id,
                code_hash=row.code_hash,
                role=Role(row.role),
                store_ids=tuple(row.store_scope_json),
                expires_at=_as_utc(row.expires_at),
                used_at=_as_utc_opt(row.used_at),
                created_by=row.created_by,
                source=SourceKind(row.source),
                created_at=_as_utc(row.created_at),
            )

    def mark_invite_used(self, invite_id: str, *, used_at: datetime) -> bool:
        """Atomically mark a single-use invite as consumed; returns False if already used."""
        with self._session_factory() as db:
            res = db.execute(
                update(InviteORM)
                .where(InviteORM.invite_id == invite_id, InviteORM.is_used.is_(False))
                .values(is_used=True, used_at=used_at)
            )
            db.commit()
            return bool(getattr(res, "rowcount", 0) == 1)

    def create_access_request(self, request: AccessRequest) -> AccessRequest:
        """Persist an uninvited access request in pending state."""
        with self._session_factory() as db:
            db.add(
                AccessRequestORM(
                    request_id=request.request_id,
                    username=request.username,
                    note=request.note,
                    status=str(request.status),
                    assigned_role=(
                        str(request.assigned_role) if request.assigned_role is not None else None
                    ),
                    assigned_store_scope_json=list(request.assigned_store_ids),
                    reviewed_by=request.reviewed_by,
                    reviewed_at=request.reviewed_at,
                    source=str(request.source),
                    created_at=request.created_at,
                )
            )
            db.commit()
            return request

    def get_access_request(self, request_id: str) -> AccessRequest | None:
        """Fetch an access request by ID."""
        with self._session_factory() as db:
            row = db.get(AccessRequestORM, request_id)
            if row is None:
                return None
            return AccessRequest(
                request_id=row.request_id,
                username=row.username,
                note=row.note,
                status=AccessRequestStatus(row.status),
                assigned_role=Role(row.assigned_role) if row.assigned_role is not None else None,
                assigned_store_ids=tuple(row.assigned_store_scope_json),
                reviewed_by=row.reviewed_by,
                reviewed_at=_as_utc_opt(row.reviewed_at),
                source=SourceKind(row.source),
                created_at=_as_utc(row.created_at),
            )

    def resolve_access_request(
        self,
        request_id: str,
        *,
        status: AccessRequestStatus,
        assigned_role: Role | None,
        assigned_store_ids: tuple[str, ...],
        reviewed_by: str,
        reviewed_at: datetime,
    ) -> AccessRequest | None:
        """Resolve a pending access request to approved/denied."""
        with self._session_factory() as db:
            row = db.get(AccessRequestORM, request_id)
            if row is None or row.status != AccessRequestStatus.PENDING:
                return None
            row.status = str(status)
            row.assigned_role = str(assigned_role) if assigned_role is not None else None
            row.assigned_store_scope_json = list(assigned_store_ids)
            row.reviewed_by = reviewed_by
            row.reviewed_at = reviewed_at
            db.commit()
            db.refresh(row)
            return AccessRequest(
                request_id=row.request_id,
                username=row.username,
                note=row.note,
                status=AccessRequestStatus(row.status),
                assigned_role=Role(row.assigned_role) if row.assigned_role is not None else None,
                assigned_store_ids=tuple(row.assigned_store_scope_json),
                reviewed_by=row.reviewed_by,
                reviewed_at=_as_utc_opt(row.reviewed_at),
                source=SourceKind(row.source),
                created_at=_as_utc(row.created_at),
            )

    def create_password_reset(self, token: PasswordResetToken) -> PasswordResetToken:
        """Persist a hashed single-use password reset token."""
        with self._session_factory() as db:
            db.add(
                PasswordResetTokenORM(
                    reset_id=token.reset_id,
                    user_id=token.user_id,
                    token_hash=token.token_hash,
                    expires_at=token.expires_at,
                    used_at=token.used_at,
                    issued_by=token.issued_by,
                    source=str(token.source),
                    created_at=token.created_at,
                )
            )
            db.commit()
            return token

    def get_password_reset_by_hash(self, token_hash: str) -> PasswordResetToken | None:
        """Fetch a password reset token by its SHA-256 hash."""
        with self._session_factory() as db:
            row = db.scalars(
                select(PasswordResetTokenORM).where(PasswordResetTokenORM.token_hash == token_hash)
            ).first()
            if row is None:
                return None
            return PasswordResetToken(
                reset_id=row.reset_id,
                user_id=row.user_id,
                token_hash=row.token_hash,
                expires_at=_as_utc(row.expires_at),
                used_at=_as_utc_opt(row.used_at),
                issued_by=row.issued_by,
                source=SourceKind(row.source),
                created_at=_as_utc(row.created_at),
            )

    def consume_password_reset(
        self,
        reset_id: str,
        *,
        used_at: datetime,
    ) -> bool:
        """Atomically consume a single-use password reset token."""
        with self._session_factory() as db:
            res = db.execute(
                update(PasswordResetTokenORM)
                .where(
                    PasswordResetTokenORM.reset_id == reset_id,
                    PasswordResetTokenORM.used_at.is_(None),
                )
                .values(used_at=used_at)
            )
            db.commit()
            return bool(getattr(res, "rowcount", 0) == 1)

    def set_user_password_hash(self, user_id: str, *, new_password_hash: str) -> None:
        """Replace a user's stored Argon2id password hash."""
        with self._session_factory() as db:
            db.execute(
                update(UserORM)
                .where(UserORM.user_id == user_id)
                .values(password_hash=new_password_hash)
            )
            db.commit()

    def list_users(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[tuple[User, tuple[str, ...]]], int]:
        """List registered users paired with their sorted store scope IDs."""
        with self._session_factory() as db:
            total = int(db.scalar(select(func.count()).select_from(UserORM)) or 0)
            rows = db.scalars(
                select(UserORM)
                .order_by(UserORM.created_at.desc(), UserORM.user_id.asc())
                .offset(offset)
                .limit(limit)
            ).all()
            user_ids = [r.user_id for r in rows]
            store_map: dict[str, list[str]] = {uid: [] for uid in user_ids}
            if user_ids:
                access_rows = db.execute(
                    select(UserStoreAccessORM.user_id, UserStoreAccessORM.store_id).where(
                        UserStoreAccessORM.user_id.in_(user_ids)
                    )
                ).all()
                for uid, sid in access_rows:
                    store_map[str(uid)].append(str(sid))
            items = [(self._to_user(r), tuple(sorted(store_map.get(r.user_id, [])))) for r in rows]
            return items, total

    def set_user_active(self, user_id: str, *, is_active: bool) -> User | None:
        """Activate or deactivate a user account; revokes active sessions on deactivation."""
        with self._session_factory() as db:
            row = db.get(UserORM, user_id)
            if row is None:
                return None
            row.is_active = bool(is_active)
            if not is_active:
                db.execute(
                    update(SessionORM)
                    .where(SessionORM.user_id == user_id, SessionORM.revoked_at.is_(None))
                    .values(revoked_at=datetime.now(UTC))
                )
            db.commit()
            db.refresh(row)
            return self._to_user(row)

    def list_invites(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Invite], int]:
        """List invites (hashed codes only) ordered newest first."""
        with self._session_factory() as db:
            total = int(db.scalar(select(func.count()).select_from(InviteORM)) or 0)
            rows = db.scalars(
                select(InviteORM)
                .order_by(InviteORM.created_at.desc(), InviteORM.invite_id.asc())
                .offset(offset)
                .limit(limit)
            ).all()
            items = [
                Invite(
                    invite_id=r.invite_id,
                    code_hash=r.code_hash,
                    role=Role(r.role),
                    store_ids=tuple(r.store_scope_json),
                    expires_at=_as_utc(r.expires_at),
                    used_at=_as_utc_opt(r.used_at),
                    created_by=r.created_by,
                    source=SourceKind(r.source),
                    created_at=_as_utc(r.created_at),
                )
                for r in rows
            ]
            return items, total

    def list_access_requests(
        self,
        *,
        status: AccessRequestStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AccessRequest], int]:
        """List access requests optionally filtered by status."""
        with self._session_factory() as db:
            base_stmt = select(AccessRequestORM)
            count_stmt = select(func.count()).select_from(AccessRequestORM)
            if status is not None:
                base_stmt = base_stmt.where(AccessRequestORM.status == str(status))
                count_stmt = count_stmt.where(AccessRequestORM.status == str(status))
            total = int(db.scalar(count_stmt) or 0)
            rows = db.scalars(
                base_stmt.order_by(
                    AccessRequestORM.created_at.desc(), AccessRequestORM.request_id.asc()
                )
                .offset(offset)
                .limit(limit)
            ).all()
            items = [
                AccessRequest(
                    request_id=r.request_id,
                    username=r.username,
                    note=r.note,
                    status=AccessRequestStatus(r.status),
                    assigned_role=(Role(r.assigned_role) if r.assigned_role is not None else None),
                    assigned_store_ids=tuple(r.assigned_store_scope_json),
                    reviewed_by=r.reviewed_by,
                    reviewed_at=_as_utc_opt(r.reviewed_at),
                    source=SourceKind(r.source),
                    created_at=_as_utc(r.created_at),
                )
                for r in rows
            ]
            return items, total

    @staticmethod
    def _to_user(row: UserORM) -> User:
        return User(
            user_id=row.user_id,
            username=row.username,
            password_hash=row.password_hash,
            role=Role(row.role),
            is_active=row.is_active,
            source=SourceKind(row.source),
            created_at=_as_utc(row.created_at),
        )


class SQLAlchemySystemMetadataRepository:
    """Non-store-scoped catalog, systemic aggregate, config, and ingest metadata."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def list_skus(self) -> list[Sku]:
        """Return SKU catalog records."""
        with self._session_factory() as db:
            rows = db.scalars(select(SkuORM).order_by(SkuORM.sku_id)).all()
            return [_to_sku(r) for r in rows]

    def get_sku(self, sku_id: str) -> Sku | None:
        """Return a single SKU by identifier, or None."""
        with self._session_factory() as db:
            row = db.get(SkuORM, sku_id)
            return _to_sku(row) if row is not None else None

    def get_skus_by_ids(self, sku_ids: Sequence[str]) -> dict[str, Sku]:
        """Return a lookup dict of SKUs matching `sku_ids`."""
        unique = tuple(dict.fromkeys(sku_ids))
        if not unique:
            return {}
        with self._session_factory() as db:
            rows = db.scalars(select(SkuORM).where(SkuORM.sku_id.in_(unique))).all()
            return {r.sku_id: _to_sku(r) for r in rows}

    def list_systemic_issues(self, *, issue_date: date | None = None) -> list[SystemicIssue]:
        """Return chain-wide systemic HQ issues."""
        issues, _ = self.list_systemic_issues_paginated(
            issue_date=issue_date, limit=10_000, offset=0
        )
        return issues

    def list_systemic_issues_paginated(
        self,
        *,
        issue_date: date | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[SystemicIssue], int]:
        """Return paginated chain-wide systemic HQ issues."""
        with self._session_factory() as db:
            base_stmt = select(SystemicIssueORM)
            count_stmt = select(func.count()).select_from(SystemicIssueORM)
            if issue_date is not None:
                base_stmt = base_stmt.where(SystemicIssueORM.issue_date == issue_date)
                count_stmt = count_stmt.where(SystemicIssueORM.issue_date == issue_date)
            total = int(db.scalar(count_stmt) or 0)
            stmt = (
                base_stmt.order_by(
                    SystemicIssueORM.issue_date.desc(),
                    SystemicIssueORM.estimated_lost_units.desc(),
                    SystemicIssueORM.sku_id.asc(),
                )
                .offset(offset)
                .limit(limit)
            )
            items = [
                SystemicIssue(
                    issue_id=r.issue_id,
                    issue_date=r.issue_date,
                    sku_id=r.sku_id,
                    affected_store_ids=tuple(r.affected_store_ids_json),
                    affected_store_count=r.affected_store_count,
                    onset_date=r.onset_date,
                    estimated_lost_units=r.estimated_lost_units,
                    summary=r.summary,
                    source=SourceKind(r.source),
                    created_at=_as_utc(r.created_at),
                )
                for r in db.scalars(stmt).all()
            ]
            return items, total

    def get_latest_config(self) -> ConfigVersion | None:
        """Return the latest versioned config snapshot, if any."""
        with self._session_factory() as db:
            row = db.scalars(
                select(ConfigVersionORM).order_by(ConfigVersionORM.version.desc()).limit(1)
            ).first()
            if row is None:
                return None
            return ConfigVersion(
                config_id=row.config_id,
                version=row.version,
                payload=dict(row.payload_json),
                created_by=row.created_by,
                source=SourceKind(row.source),
                created_at=_as_utc(row.created_at),
            )

    def list_config_versions(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ConfigVersion], int]:
        """Return paginated config versions ordered newest version first."""
        with self._session_factory() as db:
            total = int(db.scalar(select(func.count()).select_from(ConfigVersionORM)) or 0)
            rows = db.scalars(
                select(ConfigVersionORM)
                .order_by(ConfigVersionORM.version.desc())
                .offset(offset)
                .limit(limit)
            ).all()
            items = [
                ConfigVersion(
                    config_id=r.config_id,
                    version=r.version,
                    payload=dict(r.payload_json),
                    created_by=r.created_by,
                    source=SourceKind(r.source),
                    created_at=_as_utc(r.created_at),
                )
                for r in rows
            ]
            return items, total

    def list_ingest_runs(self, *, limit: int = 50) -> list[IngestRun]:
        """Return recent ingest run summaries."""
        with self._session_factory() as db:
            stmt = select(IngestRunORM).order_by(IngestRunORM.started_at.desc()).limit(limit)
            return [self._to_ingest_run(r) for r in db.scalars(stmt).all()]

    def get_ingest_run(self, run_id: str) -> IngestRun | None:
        """Return one ingest run by ID, or None."""
        with self._session_factory() as db:
            row = db.get(IngestRunORM, run_id)
            return self._to_ingest_run(row) if row is not None else None

    def count_table_rows(self) -> dict[str, int]:
        """Return aggregate row counts for admin data-health monitoring."""
        with self._session_factory() as db:
            return {
                "stores": int(db.scalar(select(func.count()).select_from(StoreORM)) or 0),
                "skus": int(db.scalar(select(func.count()).select_from(SkuORM)) or 0),
                "candidates": int(db.scalar(select(func.count()).select_from(CandidateORM)) or 0),
                "verdicts": int(db.scalar(select(func.count()).select_from(VerdictORM)) or 0),
                "ingest_runs": int(db.scalar(select(func.count()).select_from(IngestRunORM)) or 0),
                "systemic_issues": int(
                    db.scalar(select(func.count()).select_from(SystemicIssueORM)) or 0
                ),
                "detectability": int(
                    db.scalar(select(func.count()).select_from(DetectabilityORM)) or 0
                ),
                "chart_series": int(
                    db.scalar(select(func.count()).select_from(ChartSeriesORM)) or 0
                ),
            }

    def check_connection(self) -> bool:
        """Verify database readiness by executing a minimal `SELECT 1`."""
        with self._session_factory() as db:
            db.execute(text("SELECT 1"))
            return True

    def get_completed_ingest_by_sha256(self, file_sha256: str) -> IngestRun | None:
        """Return an existing completed ingest run matching `file_sha256`, if any."""
        with self._session_factory() as db:
            stmt = (
                select(IngestRunORM)
                .where(
                    IngestRunORM.file_sha256 == file_sha256,
                    IngestRunORM.status.in_(("completed", "completed_override")),
                )
                .order_by(IngestRunORM.started_at.desc())
                .limit(1)
            )
            row = db.scalars(stmt).first()
            return self._to_ingest_run(row) if row is not None else None

    def record_ingest_run(
        self,
        run: IngestRun,
        quarantine_rows: list[QuarantineRow],
    ) -> IngestRun:
        """Persist an ingest run and its quarantined rows in one transaction."""
        with self._session_factory() as db:
            db.add(
                IngestRunORM(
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
            )
            for q in quarantine_rows:
                db.add(
                    QuarantineRowORM(
                        quarantine_id=q.quarantine_id,
                        run_id=q.run_id,
                        row_number=q.row_number,
                        reason=q.reason,
                        raw_payload_json=dict(q.raw_payload),
                        source=str(q.source),
                        created_at=q.created_at,
                    )
                )
            db.commit()
            return run

    def upsert_stores_and_skus(
        self,
        stores: list[Store],
        skus: list[Sku],
    ) -> None:
        """Insert or update store and SKU catalog rows idempotently."""
        with self._session_factory() as db:
            for st in stores:
                existing_store = db.get(StoreORM, st.store_id)
                if existing_store is None:
                    db.add(
                        StoreORM(
                            store_id=st.store_id,
                            name=st.name,
                            store_format=st.store_format,
                            region=st.region,
                            timezone=st.timezone,
                            size_sqft=st.size_sqft,
                            city=st.city,
                            state=st.state,
                            city_tier=st.city_tier,
                            opening_date=st.opening_date,
                            label_split=st.label_split,
                            source=str(st.source),
                            created_at=st.created_at,
                        )
                    )
                else:
                    existing_store.name = st.name
                    existing_store.store_format = st.store_format
                    existing_store.region = st.region
                    existing_store.timezone = st.timezone
                    existing_store.size_sqft = st.size_sqft
                    existing_store.city = st.city
                    existing_store.state = st.state
                    existing_store.city_tier = st.city_tier
                    existing_store.opening_date = st.opening_date
                    existing_store.label_split = st.label_split
                    existing_store.source = str(st.source)
            for sk in skus:
                existing_sku = db.get(SkuORM, sk.sku_id)
                if existing_sku is None:
                    db.add(
                        SkuORM(
                            sku_id=sk.sku_id,
                            name=sk.name,
                            category=sk.category,
                            sub_category=sk.sub_category,
                            brand=sk.brand,
                            pack_size=sk.pack_size,
                            unit_price=sk.unit_price,
                            unit_cost=sk.unit_cost,
                            unit_margin=sk.unit_margin,
                            shelf_life_class=sk.shelf_life_class,
                            case_pack=sk.case_pack,
                            source=str(sk.source),
                            created_at=sk.created_at,
                        )
                    )
                else:
                    existing_sku.name = sk.name
                    existing_sku.category = sk.category
                    existing_sku.sub_category = sk.sub_category
                    existing_sku.brand = sk.brand
                    existing_sku.pack_size = sk.pack_size
                    existing_sku.unit_price = sk.unit_price
                    existing_sku.unit_cost = sk.unit_cost
                    existing_sku.unit_margin = sk.unit_margin
                    existing_sku.shelf_life_class = sk.shelf_life_class
                    existing_sku.case_pack = sk.case_pack
                    existing_sku.source = str(sk.source)
            db.commit()

    def save_config_version(self, config: ConfigVersion) -> ConfigVersion:
        """Persist a config version if its version number does not yet exist."""
        with self._session_factory() as db:
            existing = db.scalars(
                select(ConfigVersionORM).where(ConfigVersionORM.version == config.version)
            ).first()
            if existing is None:
                db.add(
                    ConfigVersionORM(
                        config_id=config.config_id,
                        version=config.version,
                        payload_json=dict(config.payload),
                        created_by=config.created_by,
                        source=str(config.source),
                        created_at=config.created_at,
                    )
                )
                db.commit()
            return config

    @staticmethod
    def _to_ingest_run(r: IngestRunORM) -> IngestRun:
        return IngestRun(
            run_id=r.run_id,
            adapter_name=r.adapter_name,
            file_sha256=r.file_sha256,
            rows_in=r.rows_in,
            rows_out=r.rows_out,
            rows_quarantined=r.rows_quarantined,
            status=r.status,
            report_path=r.report_path,
            source=SourceKind(r.source),
            started_at=_as_utc(r.started_at),
            finished_at=_as_utc_opt(r.finished_at),
        )

    def list_quarantine_rows(self, run_id: str) -> list[QuarantineRow]:
        """Return quarantined rows for a given ingest run."""
        with self._session_factory() as db:
            stmt = (
                select(QuarantineRowORM)
                .where(QuarantineRowORM.run_id == run_id)
                .order_by(QuarantineRowORM.row_number.asc())
            )
            return [
                QuarantineRow(
                    quarantine_id=r.quarantine_id,
                    run_id=r.run_id,
                    row_number=r.row_number,
                    reason=r.reason,
                    raw_payload=dict(r.raw_payload_json),
                    source=SourceKind(r.source),
                    created_at=_as_utc(r.created_at),
                )
                for r in db.scalars(stmt).all()
            ]

    def list_all_store_ids(self) -> tuple[str, ...]:
        """Return all store IDs (for CLI batch jobs and dev stub scoping)."""
        with self._session_factory() as db:
            stmt = select(StoreORM.store_id).order_by(StoreORM.store_id.asc())
            return tuple(db.scalars(stmt).all())

    def list_store_formats(self) -> dict[str, str]:
        """Return mapping of `store_id -> store_format` for batch demand estimation."""
        with self._session_factory() as db:
            rows = db.execute(select(StoreORM.store_id, StoreORM.store_format)).all()
            return {str(sid): str(fmt) for sid, fmt in rows}

    def replace_candidates_for_source(
        self,
        source: str,
        candidates: list[Candidate],
    ) -> int:
        """Replace candidate rows for `source` in batched inserts."""
        with self._session_factory() as db:
            db.execute(delete(CandidateORM).where(CandidateORM.source == source))
            if candidates:
                batch_size = 5000
                for start in range(0, len(candidates), batch_size):
                    chunk = candidates[start : start + batch_size]
                    rows = [
                        {
                            "candidate_id": c.candidate_id,
                            "candidate_date": c.candidate_date,
                            "store_id": c.store_id,
                            "sku_id": c.sku_id,
                            "score": c.score,
                            "candidate_type": str(c.candidate_type),
                            "reason": c.reason,
                            "evidence_json": dict(c.evidence),
                            "onset_earliest": c.onset_earliest,
                            "onset_most_likely": c.onset_most_likely,
                            "cause_hypotheses_json": [dict(h) for h in c.cause_hypotheses],
                            "scope_flag": str(c.scope_flag),
                            "source": str(c.source),
                            "created_at": c.created_at,
                        }
                        for c in chunk
                    ]
                    db.execute(insert(CandidateORM), rows)
            db.commit()
            return len(candidates)

    def replace_filter_states_for_source(
        self,
        source: str,
        states: list[FilterState],
    ) -> int:
        """Replace serialised filter states for `source` in batched inserts."""
        with self._session_factory() as db:
            db.execute(delete(FilterStateORM).where(FilterStateORM.source == source))
            if states:
                batch_size = 5000
                for start in range(0, len(states), batch_size):
                    chunk = states[start : start + batch_size]
                    rows = [
                        {
                            "store_id": s.store_id,
                            "sku_id": s.sku_id,
                            "last_date": s.last_date,
                            "posterior_phantom": s.posterior_phantom,
                            "expected_demand": s.expected_demand,
                            "silent_days": s.silent_days,
                            "state_payload_json": dict(s.state_payload),
                            "source": str(s.source),
                            "updated_at": s.updated_at,
                        }
                        for s in chunk
                    ]
                    db.execute(insert(FilterStateORM), rows)
            db.commit()
            return len(states)

    def replace_systemic_issues_for_source(
        self,
        source: str,
        issues: list[SystemicIssue],
    ) -> int:
        """Replace HQ systemic issue records for `source` in batched inserts."""
        with self._session_factory() as db:
            db.execute(delete(SystemicIssueORM).where(SystemicIssueORM.source == source))
            if issues:
                batch_size = 5000
                for start in range(0, len(issues), batch_size):
                    chunk = issues[start : start + batch_size]
                    rows = [
                        {
                            "issue_id": iss.issue_id,
                            "issue_date": iss.issue_date,
                            "sku_id": iss.sku_id,
                            "affected_store_ids_json": list(iss.affected_store_ids),
                            "affected_store_count": iss.affected_store_count,
                            "onset_date": iss.onset_date,
                            "estimated_lost_units": iss.estimated_lost_units,
                            "summary": iss.summary,
                            "source": str(iss.source),
                            "created_at": iss.created_at,
                        }
                        for iss in chunk
                    ]
                    db.execute(insert(SystemicIssueORM), rows)
            db.commit()
            return len(issues)

    def replace_detectability_for_source(
        self,
        source: str,
        records: list[DetectabilityRecord],
    ) -> int:
        """Replace SKU-store detectability records for `source` in batched inserts."""
        with self._session_factory() as db:
            db.execute(delete(DetectabilityORM).where(DetectabilityORM.source == source))
            if records:
                batch_size = 5000
                for start in range(0, len(records), batch_size):
                    chunk = records[start : start + batch_size]
                    rows = [
                        {
                            "record_id": rec.record_id,
                            "store_id": rec.store_id,
                            "sku_id": rec.sku_id,
                            "expected_daily_demand": rec.expected_daily_demand,
                            "days_to_detect": rec.days_to_detect,
                            "is_blind_spot": rec.is_blind_spot,
                            "cycle_count_cadence_days": rec.cycle_count_cadence_days,
                            "source": str(rec.source),
                            "updated_at": rec.updated_at,
                        }
                        for rec in chunk
                    ]
                    db.execute(insert(DetectabilityORM), rows)
            db.commit()
            return len(records)
