"""Service layer for HQ systemic queue and scoped blind-spot detectability maps."""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from app.domain.models import DetectabilityRecord, SystemicIssue
from app.domain.scope import Scope
from app.repositories.base import ScopeError
from app.repositories.sqlite import (
    SQLAlchemyStoreRepository,
    SQLAlchemySystemMetadataRepository,
)


class InsightsService:
    """Coordinates HQ systemic issue reads and scoped blind-spot detectability maps."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._store_repo = SQLAlchemyStoreRepository(session_factory)
        self._meta_repo = SQLAlchemySystemMetadataRepository(session_factory)

    def list_systemic_queue(
        self,
        *,
        issue_date: date | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[SystemicIssue], int]:
        """Return paginated chain-wide HQ systemic issues."""
        return self._meta_repo.list_systemic_issues_paginated(
            issue_date=issue_date,
            limit=limit,
            offset=offset,
        )

    def list_blind_spots(
        self,
        scope: Scope,
        *,
        store_id: str | None = None,
        only_blind_spots: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[DetectabilityRecord], int, int]:
        """Return paginated detectability records within `scope` plus total and blind-spot count."""
        if store_id is not None and not scope.allows_store(store_id):
            raise ScopeError("Store access denied.")
        all_rows = self._store_repo.list_detectability(scope, store_id=store_id)
        blind_spot_count = sum(1 for r in all_rows if r.is_blind_spot)
        filtered = [r for r in all_rows if r.is_blind_spot] if only_blind_spots else all_rows
        return filtered[offset : offset + limit], len(filtered), blind_spot_count
