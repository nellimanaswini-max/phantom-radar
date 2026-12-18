"""Service layer for daily ranked candidate lists, store summaries, and CSV exports."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date

from engine.config import EngineConfig
from engine.optimise import OptimiseCandidate, rank_candidates
from sqlalchemy.orm import Session, sessionmaker

from app.domain.models import Candidate, CandidateType, Store
from app.domain.scope import Scope
from app.repositories.base import ScopeError
from app.repositories.sqlite import (
    SQLAlchemyStoreRepository,
    SQLAlchemySystemMetadataRepository,
)
from app.schemas.common import ObjectiveChoice

MAX_DAILY_LIST_ITEMS = 20
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def neutralize_csv_cell(value: str) -> str:
    """Neutralize spreadsheet formula-injection prefixes on free-text CSV fields."""
    stripped = value.lstrip(" ")
    if stripped and stripped.startswith(CSV_FORMULA_PREFIXES):
        return "'" + value
    return value


@dataclass(frozen=True)
class DailyListResult:
    """Service output for a store's daily ranked list."""

    store_id: str
    target_date: date | None
    objective: ObjectiveChoice
    available_dates: list[date]
    items: list[Candidate]


class DailyListService:
    """Use-case service reading scoped stores, ranked daily candidates, and CSV exports."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._repo = SQLAlchemyStoreRepository(session_factory)
        self._meta = SQLAlchemySystemMetadataRepository(session_factory)

    def list_stores(self, scope: Scope) -> list[Store]:
        """List all stores permitted by `scope`."""
        return self._repo.list_stores(scope)

    def list_stores_paginated(
        self,
        scope: Scope,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Store], int]:
        """Return paginated stores permitted by `scope` plus total count."""
        all_stores = self._repo.list_stores(scope)
        return all_stores[offset : offset + limit], len(all_stores)

    def get_daily_list(
        self,
        scope: Scope,
        *,
        store_id: str,
        target_date: date | None = None,
        objective: ObjectiveChoice = "benchmark",
    ) -> DailyListResult:
        """Fetch at most 20 ranked candidates for `(store_id, target_date)` within `scope`."""
        if not scope.allows_store(store_id):
            raise ScopeError("Store access denied.")

        available_dates = self._repo.list_candidate_dates(scope, store_id=store_id)
        resolved_date = target_date
        if resolved_date is None and available_dates:
            resolved_date = available_dates[0]

        if resolved_date is None:
            return DailyListResult(
                store_id=store_id,
                target_date=None,
                objective=objective,
                available_dates=[],
                items=[],
            )

        candidates = self._repo.list_candidates(
            scope,
            candidate_date=resolved_date,
            store_id=store_id,
        )
        ranked = self._rank_candidates(candidates, objective=objective)
        return DailyListResult(
            store_id=store_id,
            target_date=resolved_date,
            objective=objective,
            available_dates=available_dates[:60],
            items=ranked,
        )

    def _rank_candidates(
        self,
        candidates: list[Candidate],
        *,
        objective: ObjectiveChoice,
    ) -> list[Candidate]:
        if not candidates:
            return []

        if objective == "benchmark":
            return sorted(candidates, key=lambda c: (-c.score, c.sku_id))[:MAX_DAILY_LIST_ITEMS]

        skus = self._meta.get_skus_by_ids([c.sku_id for c in candidates])
        by_sku = {c.sku_id: c for c in candidates}
        opt_inputs: list[OptimiseCandidate] = []
        for c in candidates:
            sku = skus.get(c.sku_id)
            ev = c.evidence
            silent_days = int(ev.get("silent_days", 0) or 0)
            lost_units = float(ev.get("expected_lost_units", 0.0) or 0.0)
            is_delisted = c.candidate_type == CandidateType.DELISTED_OR_RANGE
            opt_inputs.append(
                OptimiseCandidate(
                    sku_id=c.sku_id,
                    p_wrong_shelf=min(1.0, max(0.0, float(c.score))),
                    p_delisted=1.0 if is_delisted else 0.0,
                    expected_lost_units=lost_units,
                    silent_days=silent_days,
                    is_delisted_decoy=is_delisted,
                    predicted_type="delisted" if is_delisted else str(c.candidate_type),
                    has_stock=True,
                    is_primary=True,
                    unit_margin=sku.unit_margin if sku is not None else None,
                    category=sku.category if sku is not None else None,
                )
            )
        opt_res = rank_candidates(
            opt_inputs,
            objective="business",
            max_items=MAX_DAILY_LIST_ITEMS,
            config=EngineConfig(),
        )
        return [by_sku[choice.sku_id] for choice in opt_res.choices if choice.sku_id in by_sku][
            :MAX_DAILY_LIST_ITEMS
        ]

    def export_daily_list_csv(
        self,
        scope: Scope,
        *,
        store_id: str,
        target_date: date | None = None,
        objective: ObjectiveChoice = "benchmark",
    ) -> tuple[str, str]:
        """Render the scoped daily list (<=20) as formula-safe CSV `(filename, text)`."""
        result = self.get_daily_list(
            scope,
            store_id=store_id,
            target_date=target_date,
            objective=objective,
        )
        skus = self._meta.get_skus_by_ids([c.sku_id for c in result.items])
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "date",
                "store_id",
                "sku_id",
                "sku_name",
                "rank",
                "confidence",
                "type",
                "objective",
                "reason",
                "source",
            ]
        )
        date_str = result.target_date.isoformat() if result.target_date is not None else ""
        for idx, item in enumerate(result.items, start=1):
            sku = skus.get(item.sku_id)
            sku_name = neutralize_csv_cell(sku.name) if sku is not None else item.sku_id
            writer.writerow(
                [
                    date_str,
                    item.store_id,
                    item.sku_id,
                    sku_name,
                    idx,
                    f"{min(1.0, max(0.0, float(item.score))):.4f}",
                    neutralize_csv_cell(str(item.candidate_type)),
                    objective,
                    neutralize_csv_cell(item.reason),
                    str(item.source),
                ]
            )
        filename_date = date_str or "latest"
        return f"daily_list_{store_id}_{filename_date}.csv", buf.getvalue()
