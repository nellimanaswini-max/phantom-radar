"""Service layer for scoped candidate detail and SKU sales-vs-stock time series."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from app.domain.models import (
    Candidate,
    ChartSeriesPoint,
    DetectabilityRecord,
    Sku,
    SourceKind,
)
from app.domain.scope import Scope
from app.repositories.base import ScopeError
from app.repositories.history import DuckDBHistoryReader
from app.repositories.sqlite import (
    SQLAlchemyStoreRepository,
    SQLAlchemySystemMetadataRepository,
)


class CandidateNotFoundError(LookupError):
    """Raised when a candidate does not exist within the caller's Scope."""


class SkuNotFoundError(LookupError):
    """Raised when an SKU or store does not exist within the caller's Scope."""


@dataclass(frozen=True)
class CandidateDetailResult:
    """Candidate detail bundled with SKU catalog and detectability context."""

    candidate: Candidate
    sku: Sku | None
    detectability: DetectabilityRecord | None


@dataclass(frozen=True)
class SkuSeriesResult:
    """Paginated SKU sales-vs-stock series over the requested date window."""

    store_id: str
    sku_id: str
    window_days: int
    start_date: date | None
    end_date: date | None
    points: list[ChartSeriesPoint]
    total: int


class CandidateService:
    """Reads scoped candidate evidence and SKU time series from DB and Parquet history."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        parquet_dir: Path | None = None,
    ) -> None:
        self._store_repo = SQLAlchemyStoreRepository(session_factory)
        self._meta_repo = SQLAlchemySystemMetadataRepository(session_factory)
        self._parquet_dir = parquet_dir

    def get_candidate_detail(
        self,
        scope: Scope,
        *,
        store_id: str,
        candidate_id: str,
    ) -> CandidateDetailResult:
        """Return candidate detail + evidence + SKU metadata strictly within `scope`."""
        if not scope.allows_store(store_id):
            raise ScopeError("Store access denied.")
        candidate = self._store_repo.get_candidate(scope, candidate_id)
        if candidate is None or candidate.store_id != store_id:
            raise CandidateNotFoundError(
                f"Candidate '{candidate_id}' not found for store '{store_id}'."
            )
        sku = self._meta_repo.get_sku(candidate.sku_id)
        det_rows = self._store_repo.list_detectability(scope, store_id=store_id)
        det = next((d for d in det_rows if d.sku_id == candidate.sku_id), None)
        return CandidateDetailResult(candidate=candidate, sku=sku, detectability=det)

    def get_sku_series(
        self,
        scope: Scope,
        *,
        store_id: str,
        sku_id: str,
        start_date: date | None = None,
        end_date: date | None = None,
        window_days: int = 60,
        limit: int = 120,
        offset: int = 0,
    ) -> SkuSeriesResult:
        """Return daily sales, stock, promo flags, and suspicion scores for `(store, SKU)`."""
        if not scope.allows_store(store_id):
            raise ScopeError("Store access denied.")
        if self._store_repo.get_store(scope, store_id) is None:
            raise SkuNotFoundError(f"Store '{store_id}' not found.")
        if self._meta_repo.get_sku(sku_id) is None:
            raise SkuNotFoundError(f"SKU '{sku_id}' not found.")

        points = self._store_repo.list_chart_series(scope, store_id=store_id, sku_id=sku_id)
        if not points and self._parquet_dir is not None and self._parquet_dir.is_dir():
            history = DuckDBHistoryReader(self._parquet_dir).read_store_history(
                scope,
                store_id=store_id,
                start_date=start_date,
                end_date=end_date,
            )
            points = [
                ChartSeriesPoint(
                    point_id=f"pq_{h.store_id}_{h.sku_id}_{h.obs_date.isoformat()}",
                    series_date=h.obs_date,
                    store_id=h.store_id,
                    sku_id=h.sku_id,
                    units_sold=h.units_sold,
                    on_hand=h.on_hand,
                    on_promo=h.on_promo,
                    suspicion_score=None,
                    source=SourceKind(h.source)
                    if h.source in (SourceKind.REAL.value, SourceKind.SYNTHETIC.value)
                    else SourceKind.SYNTHETIC,
                )
                for h in history
                if h.sku_id == sku_id
            ]

        if not points:
            return SkuSeriesResult(
                store_id=store_id,
                sku_id=sku_id,
                window_days=window_days,
                start_date=start_date,
                end_date=end_date,
                points=[],
                total=0,
            )

        resolved_end = end_date if end_date is not None else max(p.series_date for p in points)
        resolved_start = (
            start_date
            if start_date is not None
            else resolved_end - timedelta(days=max(1, window_days) - 1)
        )
        filtered = [p for p in points if resolved_start <= p.series_date <= resolved_end]
        total = len(filtered)
        page = filtered[offset : offset + limit]
        return SkuSeriesResult(
            store_id=store_id,
            sku_id=sku_id,
            window_days=window_days,
            start_date=resolved_start,
            end_date=resolved_end,
            points=page,
            total=total,
        )
