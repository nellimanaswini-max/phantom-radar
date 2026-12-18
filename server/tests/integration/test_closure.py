"""Integration tests for Prompt 7D fix closure, undo window, recovery, and weekly health."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from alembic import command
from alembic.config import Config
from app.domain.models import (
    Candidate,
    CandidateScopeFlag,
    CandidateType,
    DetectabilityRecord,
    FilterState,
    Sku,
    SourceKind,
    Store,
    VerdictReasonCode,
)
from app.domain.scope import Role, Scope
from app.repositories.sqlite import (
    SQLAlchemyAuditRepository,
    SQLAlchemyStoreRepository,
    SQLAlchemySystemMetadataRepository,
    create_session_factory,
)
from app.services.closure_service import (
    UndoWindowExpiredError,
    build_weekly_digest_text,
    generate_weekly_store_health,
    get_recovery_report,
    record_post_fix_recovery,
    record_verdict_and_close,
    undo_verdict_closure,
)
from engine.config import EngineConfig


def _migrate_db(db_path: Path) -> str:
    db_url = f"sqlite:///{db_path.as_posix()}"
    server_dir = Path(__file__).resolve().parents[2]
    alembic_cfg = Config(str(server_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(server_dir / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")
    return db_url


def _seed_store_skus(db_url: str, n_skus: int = 8) -> tuple[Scope, list[str]]:
    sf = create_session_factory(db_url)
    meta = SQLAlchemySystemMetadataRepository(sf)
    now = datetime(2026, 7, 1, 9, 0, tzinfo=UTC)
    store = Store(
        store_id="STR-SYN-01",
        name="Synthetic Store 01",
        store_format="Market",
        region="South",
        timezone="Asia/Kolkata",
        source=SourceKind.SYNTHETIC,
        created_at=now,
    )
    sku_ids = [f"SKU-{i:02d}" for i in range(n_skus)]
    skus = [
        Sku(
            sku_id=kid,
            name=f"Synthetic {kid}",
            category="Dairy",
            unit_price=80.0,
            unit_margin=20.0,
            source=SourceKind.SYNTHETIC,
            created_at=now,
        )
        for kid in sku_ids
    ]
    meta.upsert_stores_and_skus([store], skus)
    # Seed detectability blind-spot & candidate metadata
    meta.replace_detectability_for_source(
        str(SourceKind.SYNTHETIC),
        [
            DetectabilityRecord(
                record_id=f"det_STR-SYN-01_{kid}",
                store_id="STR-SYN-01",
                sku_id=kid,
                expected_daily_demand=2.0,
                days_to_detect=4 if i < 6 else 18,
                is_blind_spot=(i >= 6),
                cycle_count_cadence_days=30 if i < 6 else 7,
                source=SourceKind.SYNTHETIC,
                updated_at=now,
            )
            for i, kid in enumerate(sku_ids)
        ],
    )
    meta.replace_candidates_for_source(
        str(SourceKind.SYNTHETIC),
        [
            Candidate(
                candidate_id=f"cand_{kid}",
                candidate_date=date(2026, 7, 6) if i < 5 else date(2026, 7, 13),
                store_id="STR-SYN-01",
                sku_id=kid,
                score=0.90,
                candidate_type=CandidateType.PHANTOM,
                reason="Silent 5d with 8 on hand",
                evidence={"silent_days": 5},
                onset_earliest=date(2026, 7, 1),
                onset_most_likely=date(2026, 7, 2),
                cause_hypotheses=[
                    {
                        "cause": "receiving_or_putaway" if i % 2 == 0 else "record_frozen",
                        "score": 0.8,
                    }
                ],
                scope_flag=CandidateScopeFlag.STORE_LOCAL,
                source=SourceKind.SYNTHETIC,
                created_at=now,
            )
            for i, kid in enumerate(sku_ids)
        ],
    )
    scope = Scope(
        user_id="mgr_syn_1",
        role=Role.STORE_MANAGER,
        allowed_store_ids=frozenset({"STR-SYN-01"}),
    )
    return scope, sku_ids


def test_synthetic_fix_closure_and_recovery_simulation(tmp_path: Path) -> None:
    """Synthetic simulation: fixed phantom items resume selling and match planted recovery."""
    db_url = _migrate_db(tmp_path / "closure_sim.db")
    scope, sku_ids = _seed_store_skus(db_url, n_skus=8)
    sf = create_session_factory(db_url)
    store_repo = SQLAlchemyStoreRepository(sf)
    audit_repo = SQLAlchemyAuditRepository(sf)

    cfg = EngineConfig(
        closure_lead_time_days=4,
        closure_recovery_min_fixes=5,
        closure_recovery_window_days=14,
    )
    rng = np.random.default_rng(704)
    planted_recovery_factor = 0.85
    base_ts = datetime(2026, 7, 6, 10, 0, tzinfo=UTC)

    # Seed pre-closure suspicious filter states on fixed SKUs 0..5
    for kid in sku_ids[:6]:
        store_repo.save_filter_state(
            scope,
            FilterState(
                store_id="STR-SYN-01",
                sku_id=kid,
                last_date=date(2026, 7, 5),
                posterior_phantom=0.92,
                expected_demand=2.5,
                silent_days=6,
                state_payload={"log_odds": 2.44, "silent_days": 6, "expected_demand": 2.5},
                source=SourceKind.SYNTHETIC,
                updated_at=base_ts,
            ),
        )

    # Confirm 4 fixes first -> recovery summary MUST stay gated (< min_fixes=5)
    for idx in range(6):
        kid = sku_ids[idx]
        fix_date = date(2026, 7, 6) if idx < 5 else date(2026, 7, 13)
        ts = base_ts if idx < 5 else base_ts + timedelta(days=7)
        outcome = record_verdict_and_close(
            scope=scope,
            store_repo=store_repo,
            audit_repo=audit_repo,
            store_id="STR-SYN-01",
            sku_id=kid,
            verdict_date=fix_date,
            reason_code=VerdictReasonCode.FOUND_PHANTOM,
            idempotency_key=f"fix_{kid}",
            previous_on_hand=9.0,
            new_on_hand=0.0,
            expected_daily_demand=2.5,
            now=ts,
            config=cfg,
        )
        assert outcome.stock_adjustment is not None
        assert outcome.stock_adjustment.previous_on_hand == 9.0
        assert outcome.stock_adjustment.new_on_hand == 0.0
        assert outcome.reorder_suggestion is not None
        # Reorder = expected_daily * lead_time = 2.5 * 4 = 10.0
        assert outcome.reorder_suggestion.lead_time_days == 4
        assert outcome.reorder_suggestion.suggested_qty == 10.0
        assert outcome.filter_state is not None
        assert outcome.filter_state.silent_days == 0
        assert outcome.filter_state.posterior_phantom < 0.02

        # Scripted synthetic post-fix sales resuming at ~85% of expected 2.5/day over 14d
        expected_14d = 2.5 * 14
        observed_14d = float(rng.poisson(2.5 * planted_recovery_factor, size=14).sum())
        record_post_fix_recovery(
            scope=scope,
            store_repo=store_repo,
            audit_repo=audit_repo,
            verdict_id=outcome.verdict.verdict_id,
            window_days=14,
            observed_units=observed_14d,
            expected_units=expected_14d,
            now=ts + timedelta(days=14),
        )
        if idx < 4:
            gated_rep = get_recovery_report(
                scope=scope, store_repo=store_repo, audit_repo=audit_repo, config=cfg
            )
            assert gated_rep.summary.is_gated is True
            assert gated_rep.summary.mean_recovery_ratio is None
            assert gated_rep.exposed_records == ()

    # After 6 >= 5 confirmed synthetic fixes, recovery is exposed and tracks planted rate
    final_rep = get_recovery_report(
        scope=scope, store_repo=store_repo, audit_repo=audit_repo, config=cfg
    )
    assert final_rep.summary.is_gated is False
    assert final_rep.summary.confirmed_fix_count == 6
    assert final_rep.summary.mean_recovery_ratio is not None
    assert final_rep.summary.ci_low is not None and final_rep.summary.ci_high is not None
    assert final_rep.summary.ci_low <= final_rep.summary.mean_recovery_ratio
    assert final_rep.summary.mean_recovery_ratio <= final_rep.summary.ci_high
    assert 0.65 <= final_rep.summary.mean_recovery_ratio <= 1.05
    print(f"Synthetic simulation recovery ratio: {final_rep.summary.statement}")

    # Weekly store health + digest across week 1 & week 2
    w1 = generate_weekly_store_health(
        scope=scope,
        store_repo=store_repo,
        audit_repo=audit_repo,
        store_id="STR-SYN-01",
        week_start=date(2026, 7, 6),
        now=base_ts + timedelta(days=6),
        config=cfg,
    )
    assert w1.record.phantom_rate_estimate == 1.0
    assert w1.record.blind_spot_count == 2
    assert set(w1.record.cause_mix.keys()) == {"receiving_or_putaway", "record_frozen"}

    # Week 2 includes a non-phantom SHELF_FINE check + 1 confirmed phantom
    record_verdict_and_close(
        scope=scope,
        store_repo=store_repo,
        audit_repo=audit_repo,
        store_id="STR-SYN-01",
        sku_id=sku_ids[6],
        verdict_date=date(2026, 7, 14),
        reason_code=VerdictReasonCode.SHELF_FINE,
        idempotency_key="check_fine_06",
        previous_on_hand=6.0,
        now=base_ts + timedelta(days=8),
        config=cfg,
    )
    w2 = generate_weekly_store_health(
        scope=scope,
        store_repo=store_repo,
        audit_repo=audit_repo,
        store_id="STR-SYN-01",
        week_start=date(2026, 7, 13),
        now=base_ts + timedelta(days=13),
        config=cfg,
    )
    assert w2.record.phantom_rate_estimate == 0.5
    assert w2.record.trend_delta == -0.5
    assert w2.record.phantom_rate_ci_low < 0.5 < w2.record.phantom_rate_ci_high
    digest = build_weekly_digest_text([w1, w2])
    assert "Estimates" in digest
    assert "STR-SYN-01" in digest


def test_non_phantom_verdicts_never_change_stock_and_undo_restores_state(tmp_path: Path) -> None:
    """Non-phantom verdicts never adjust stock/filter; undo reverses adjustment and state."""
    db_url = _migrate_db(tmp_path / "undo_closure.db")
    scope, sku_ids = _seed_store_skus(db_url, n_skus=4)
    sf = create_session_factory(db_url)
    store_repo = SQLAlchemyStoreRepository(sf)
    audit_repo = SQLAlchemyAuditRepository(sf)
    cfg = EngineConfig(closure_undo_window_hours=24)
    t0 = datetime(2026, 7, 6, 10, 0, tzinfo=UTC)

    # Seed prior suspicious filter state on SKU-00
    prior_state = FilterState(
        store_id="STR-SYN-01",
        sku_id=sku_ids[0],
        last_date=date(2026, 7, 5),
        posterior_phantom=0.89,
        expected_demand=2.2,
        silent_days=5,
        state_payload={
            "sku_id": sku_ids[0],
            "log_odds": 2.09,
            "unclipped_log_odds": 2.09,
            "posterior_phantom": 0.89,
            "silent_days": 5,
            "expected_demand": 2.2,
            "last_on_hand": 7.0,
        },
        source=SourceKind.SYNTHETIC,
        updated_at=t0 - timedelta(hours=1),
    )
    store_repo.save_filter_state(scope, prior_state)

    # Non-phantom verdicts never adjust stock, reorder, or filter state
    for idx, rc in enumerate(
        [
            VerdictReasonCode.SHELF_FINE,
            VerdictReasonCode.MISPLACED,
            VerdictReasonCode.DELISTED,
            VerdictReasonCode.SKIPPED,
        ]
    ):
        res = record_verdict_and_close(
            scope=scope,
            store_repo=store_repo,
            audit_repo=audit_repo,
            store_id="STR-SYN-01",
            sku_id=sku_ids[idx],
            verdict_date=date(2026, 7, 6),
            reason_code=rc,
            idempotency_key=f"non_ph_{idx}",
            previous_on_hand=7.0,
            expected_daily_demand=2.0,
            now=t0,
            config=cfg,
        )
        assert res.stock_adjustment is None
        assert res.reorder_suggestion is None
        assert res.filter_state is None
    assert store_repo.list_stock_adjustments(scope) == []
    assert store_repo.list_reorder_suggestions(scope) == []

    # Confirmed phantom closes, adjusts stock, resets filter state
    closed = record_verdict_and_close(
        scope=scope,
        store_repo=store_repo,
        audit_repo=audit_repo,
        store_id="STR-SYN-01",
        sku_id=sku_ids[0],
        verdict_date=date(2026, 7, 6),
        reason_code=VerdictReasonCode.FOUND_PHANTOM,
        idempotency_key="ph_undo_test",
        previous_on_hand=7.0,
        new_on_hand=0.0,
        expected_daily_demand=2.2,
        now=t0,
        config=cfg,
    )
    assert closed.filter_state is not None
    assert closed.filter_state.silent_days == 0
    verdict_count_before = len(store_repo.list_verdicts(scope))

    # Undo within 24h reverses adjustment and restores exact prior filter state
    undone = undo_verdict_closure(
        scope=scope,
        store_repo=store_repo,
        audit_repo=audit_repo,
        verdict_id=closed.verdict.verdict_id,
        now=t0 + timedelta(hours=4),
        config=cfg,
    )
    assert undone.reverted_adjustment is not None
    assert undone.reverted_adjustment.is_reverted is True
    assert undone.restored_filter_state is not None
    assert undone.restored_filter_state.silent_days == 5
    assert undone.restored_filter_state.posterior_phantom == 0.89
    assert undone.audit_entry.action == "closure.undone"
    # Verdicts table remains strictly append-only
    assert len(store_repo.list_verdicts(scope)) == verdict_count_before

    # Expired undo window is rejected cleanly
    late = record_verdict_and_close(
        scope=scope,
        store_repo=store_repo,
        audit_repo=audit_repo,
        store_id="STR-SYN-01",
        sku_id=sku_ids[1],
        verdict_date=date(2026, 7, 6),
        reason_code=VerdictReasonCode.FOUND_PHANTOM,
        idempotency_key="ph_expired_undo",
        previous_on_hand=4.0,
        now=t0,
        config=cfg,
    )
    with pytest.raises(UndoWindowExpiredError):
        undo_verdict_closure(
            scope=scope,
            store_repo=store_repo,
            audit_repo=audit_repo,
            verdict_id=late.verdict.verdict_id,
            now=t0 + timedelta(hours=25),
            config=cfg,
        )
