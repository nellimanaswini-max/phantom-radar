"""Exhaustive negative security & validation matrix across EVERY API endpoint (Prompt 12 T5)."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from app.domain.models import (
    AccessRequestStatus,
    CandidateScopeFlag,
    CandidateType,
    SourceKind,
    VerdictReasonCode,
)
from app.domain.scope import Role
from app.main import create_app
from app.repositories.orm import (
    AccessRequestORM,
    CandidateORM,
    ChartSeriesORM,
    ConfigVersionORM,
    DetectabilityORM,
    FilterStateORM,
    IngestRunORM,
    InviteORM,
    PasswordResetTokenORM,
    QuarantineRowORM,
    ReorderSuggestionORM,
    SkuORM,
    StockAdjustmentORM,
    StoreHealthWeeklyORM,
    StoreORM,
    SystemicIssueORM,
    UserORM,
    UserStoreAccessORM,
    VerdictORM,
)
from app.repositories.sqlite import SQLAlchemyAuditRepository, create_session_factory
from app.security.audit import append_audit_event
from app.security.passwords import hash_password
from app.security.rate_limit import InMemoryRateLimiter
from app.security.sessions import hash_token
from app.settings import Settings
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

CSRF_HEADERS = {
    "Origin": "http://localhost:3000",
    "X-Requested-With": "XMLHttpRequest",
}
DAY = date(2026, 9, 10)
NOW = datetime(2026, 9, 10, 9, 0, tzinfo=UTC)


@dataclass(frozen=True)
class EndpointCase:
    """Test matrix descriptor for one HTTP endpoint."""

    method: str
    route_pattern: str
    sample_path: str
    public: bool
    allowed_roles: frozenset[str]
    wrong_role_user: str | None
    store_scoped: bool
    wrong_store_path: str | None
    valid_body: dict[str, Any] | None
    malformed_query: str | None


@dataclass
class SeededApiEnv:
    """Test environment with migrated DB, seeded entities, and per-role credentials."""

    app: FastAPI
    sf: sessionmaker[Session]
    passwords: dict[str, str]
    invite_code: str
    reset_token: str


def _build_env(tmp_path: Path) -> SeededApiEnv:
    db_path = tmp_path / "api_neg.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    server_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(server_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(server_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    sf = create_session_factory(db_url)
    data_dir = tmp_path / "parquet"
    reports_dir = tmp_path / "reports"
    data_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    passwords = {
        "admin": "Kestrel!Vault#9142",
        "mgr_a": "Falcon!Ledger#8253",
        "analyst_a": "Heron!Signal#7364",
        "hq_a": "Plover!Radar#6475",
    }
    invite_code = "invite-code-matrix-2026"
    reset_token = "reset-token-matrix-2026"

    with sf() as db:
        db.add_all(
            [
                StoreORM(
                    store_id="STORE_A",
                    name="Alpha Store",
                    store_format="Market",
                    region="South",
                    timezone="Asia/Kolkata",
                    source=SourceKind.SYNTHETIC.value,
                    created_at=NOW,
                ),
                StoreORM(
                    store_id="STORE_B",
                    name="Beta Store",
                    store_format="Hyper",
                    region="North",
                    timezone="Asia/Kolkata",
                    source=SourceKind.SYNTHETIC.value,
                    created_at=NOW,
                ),
                SkuORM(
                    sku_id="SKU_1",
                    name="Whole Milk 1L",
                    category="Dairy",
                    unit_price=65.0,
                    unit_margin=15.0,
                    source=SourceKind.SYNTHETIC.value,
                    created_at=NOW,
                ),
                UserORM(
                    user_id="usr_admin",
                    username="admin",
                    password_hash=hash_password(passwords["admin"], username="admin"),
                    role=Role.ADMIN.value,
                    is_active=True,
                    source=SourceKind.SYNTHETIC.value,
                    created_at=NOW,
                ),
                UserORM(
                    user_id="usr_mgr_a",
                    username="mgr_a",
                    password_hash=hash_password(passwords["mgr_a"], username="mgr_a"),
                    role=Role.STORE_MANAGER.value,
                    is_active=True,
                    source=SourceKind.SYNTHETIC.value,
                    created_at=NOW,
                ),
                UserORM(
                    user_id="usr_analyst_a",
                    username="analyst_a",
                    password_hash=hash_password(passwords["analyst_a"], username="analyst_a"),
                    role=Role.REGIONAL_ANALYST.value,
                    is_active=True,
                    source=SourceKind.SYNTHETIC.value,
                    created_at=NOW,
                ),
                UserORM(
                    user_id="usr_hq_a",
                    username="hq_a",
                    password_hash=hash_password(passwords["hq_a"], username="hq_a"),
                    role=Role.HQ_PLANNER.value,
                    is_active=True,
                    source=SourceKind.SYNTHETIC.value,
                    created_at=NOW,
                ),
            ]
        )
        db.flush()

        for uid, sids in (
            ("usr_admin", ("STORE_A", "STORE_B")),
            ("usr_mgr_a", ("STORE_A",)),
            ("usr_analyst_a", ("STORE_A",)),
            ("usr_hq_a", ("STORE_A",)),
        ):
            for sid in sids:
                db.add(
                    UserStoreAccessORM(
                        user_id=uid,
                        store_id=sid,
                        source=SourceKind.SYNTHETIC.value,
                        granted_at=NOW,
                    )
                )

        db.add(
            CandidateORM(
                candidate_id="CAND_A",
                candidate_date=DAY,
                store_id="STORE_A",
                sku_id="SKU_1",
                score=0.92,
                candidate_type=CandidateType.PHANTOM.value,
                reason="Silent 5 days with 6 on hand",
                evidence_json={"silent_days": 5, "expected_lost_units": 10.0},
                onset_earliest=DAY - timedelta(days=5),
                onset_most_likely=DAY - timedelta(days=4),
                cause_hypotheses_json=[{"cause": "receiving_or_putaway", "score": 0.8}],
                scope_flag=CandidateScopeFlag.STORE_LOCAL.value,
                source=SourceKind.SYNTHETIC.value,
                created_at=NOW,
            )
        )
        db.add(
            ChartSeriesORM(
                point_id="PT_A_1",
                series_date=DAY - timedelta(days=1),
                store_id="STORE_A",
                sku_id="SKU_1",
                units_sold=0.0,
                on_hand=6.0,
                on_promo=False,
                suspicion_score=0.92,
                source=SourceKind.SYNTHETIC.value,
            )
        )
        db.add(
            DetectabilityORM(
                record_id="DET_A_1",
                store_id="STORE_A",
                sku_id="SKU_1",
                expected_daily_demand=2.0,
                days_to_detect=4,
                is_blind_spot=False,
                cycle_count_cadence_days=30,
                source=SourceKind.SYNTHETIC.value,
                updated_at=NOW,
            )
        )
        db.add(
            FilterStateORM(
                store_id="STORE_A",
                sku_id="SKU_1",
                last_date=DAY - timedelta(days=1),
                posterior_phantom=0.92,
                expected_demand=2.0,
                silent_days=5,
                state_payload_json={"posterior_phantom": 0.92, "expected_demand": 2.0},
                source=SourceKind.SYNTHETIC.value,
                updated_at=NOW,
            )
        )
        db.add(
            VerdictORM(
                verdict_id="VERD_A",
                verdict_date=DAY,
                store_id="STORE_A",
                sku_id="SKU_1",
                user_id="usr_mgr_a",
                user_role=Role.STORE_MANAGER.value,
                reason_code=VerdictReasonCode.FOUND_PHANTOM.value,
                idempotency_key="seed-idem-a",
                notes="Seeded phantom",
                source=SourceKind.SYNTHETIC.value,
                created_at=datetime.now(UTC),
            )
        )
        db.flush()
        db.add(
            StockAdjustmentORM(
                adjustment_id="ADJ_A",
                verdict_id="VERD_A",
                adjustment_date=DAY,
                store_id="STORE_A",
                sku_id="SKU_1",
                previous_on_hand=6.0,
                new_on_hand=0.0,
                is_reverted=False,
                source=SourceKind.SYNTHETIC.value,
                created_at=NOW,
            )
        )
        db.add(
            ReorderSuggestionORM(
                suggestion_id="REORD_A",
                verdict_id="VERD_A",
                suggestion_date=DAY,
                store_id="STORE_A",
                sku_id="SKU_1",
                expected_daily_demand=2.0,
                lead_time_days=3,
                suggested_qty=6.0,
                source=SourceKind.SYNTHETIC.value,
                created_at=NOW,
            )
        )
        db.add(
            StoreHealthWeeklyORM(
                health_id="HLTH_A",
                week_start=date(2026, 9, 7),
                store_id="STORE_A",
                phantom_rate_estimate=0.1,
                phantom_rate_ci_low=0.03,
                phantom_rate_ci_high=0.25,
                trend_delta=0.0,
                cause_mix_json={"receiving_or_putaway": 1.0},
                blind_spot_count=0,
                source=SourceKind.SYNTHETIC.value,
                created_at=NOW,
            )
        )
        db.add(
            SystemicIssueORM(
                issue_id="SYS_1",
                issue_date=DAY,
                sku_id="SKU_1",
                affected_store_ids_json=["STORE_A", "STORE_B"],
                affected_store_count=2,
                onset_date=DAY - timedelta(days=3),
                estimated_lost_units=18.0,
                summary="Chain-wide silence on SKU_1",
                source=SourceKind.SYNTHETIC.value,
                created_at=NOW,
            )
        )
        db.add(
            IngestRunORM(
                run_id="RUN_1",
                adapter_name="canonical_tabular_v1",
                file_sha256="a" * 64,
                rows_in=10,
                rows_out=9,
                rows_quarantined=1,
                status="completed",
                report_path="reports/ingest_RUN_1.md",
                source=SourceKind.SYNTHETIC.value,
                started_at=NOW,
                finished_at=NOW,
            )
        )
        db.flush()
        db.add(
            QuarantineRowORM(
                quarantine_id="Q_1",
                run_id="RUN_1",
                row_number=3,
                reason="Negative on_hand",
                raw_payload_json={"sku_id": "SKU_1", "on_hand": -1},
                source=SourceKind.SYNTHETIC.value,
                created_at=NOW,
            )
        )
        db.add(
            ConfigVersionORM(
                config_id="CFG_1",
                version=1,
                payload_json={"delist_run_days": 7},
                created_by="usr_admin",
                source=SourceKind.SYNTHETIC.value,
                created_at=NOW,
            )
        )
        db.add(
            InviteORM(
                invite_id="INV_1",
                code_hash=hash_token(invite_code),
                role=Role.STORE_MANAGER.value,
                store_scope_json=["STORE_A"],
                expires_at=datetime.now(UTC) + timedelta(hours=24),
                is_used=False,
                used_at=None,
                created_by="usr_admin",
                source=SourceKind.SYNTHETIC.value,
                created_at=NOW,
            )
        )
        db.add(
            AccessRequestORM(
                request_id="REQ_1",
                username="req_user_pending",
                note="Store A",
                status=AccessRequestStatus.PENDING.value,
                assigned_role=None,
                assigned_store_scope_json=[],
                reviewed_by=None,
                reviewed_at=None,
                source=SourceKind.SYNTHETIC.value,
                created_at=NOW,
            )
        )
        db.add(
            PasswordResetTokenORM(
                reset_id="RST_1",
                user_id="usr_mgr_a",
                token_hash=hash_token(reset_token),
                expires_at=datetime.now(UTC) + timedelta(hours=2),
                used_at=None,
                issued_by="usr_admin",
                source=SourceKind.SYNTHETIC.value,
                created_at=NOW,
            )
        )
        db.commit()

    append_audit_event(
        SQLAlchemyAuditRepository(sf),
        actor_user_id="usr_admin",
        action="seed.created",
        target_type="system",
        target_id="init",
        details={"ok": True},
        source=SourceKind.SYNTHETIC,
        now=NOW,
    )

    settings = Settings.model_validate(
        {
            "APP_ENV": "test",
            "DATABASE_URL": db_url,
            "SESSION_SECRET": "test-secret-key-at-least-32-chars-0001",
            "DATA_DIR": str(data_dir),
            "ALLOWED_ORIGINS": "http://localhost:3000",
            "REQUEST_MAX_BODY_BYTES": 2048,
        }
    )
    app = create_app(settings, session_factory=sf)
    app.state.reports_dir = reports_dir
    app.state.rate_limiter = InMemoryRateLimiter(
        {"login": (500, 60), "invite": (500, 60), "signup": (500, 60), "reset": (500, 60)}
    )
    return SeededApiEnv(
        app=app,
        sf=sf,
        passwords=passwords,
        invite_code=invite_code,
        reset_token=reset_token,
    )


def _endpoint_matrix(env: SeededApiEnv) -> list[EndpointCase]:
    csv_b64 = base64.b64encode(
        b"date,store_id,sku_id,units_sold,on_hand,on_promo\n2026-09-09,STORE_A,SKU_1,2,5,0\n"
    ).decode("ascii")
    all_roles = frozenset({"store_manager", "regional_analyst", "hq_planner", "admin"})
    analytics_roles = frozenset({"regional_analyst", "hq_planner", "admin"})
    verdict_roles = frozenset({"store_manager", "admin"})
    admin_only = frozenset({"admin"})

    return [
        EndpointCase("GET", "/healthz", "/healthz", True, frozenset(), None, False, None, None, None),
        EndpointCase("GET", "/readyz", "/readyz", True, frozenset(), None, False, None, None, None),
        EndpointCase(
            "POST",
            "/v1/auth/login",
            "/v1/auth/login",
            True,
            frozenset(),
            None,
            False,
            None,
            {"username": "mgr_a", "password": env.passwords["mgr_a"]},
            None,
        ),
        EndpointCase(
            "POST",
            "/v1/auth/logout",
            "/v1/auth/logout",
            True,
            frozenset(),
            None,
            False,
            None,
            {},
            None,
        ),
        EndpointCase(
            "POST",
            "/v1/auth/signup",
            "/v1/auth/signup",
            True,
            frozenset(),
            None,
            False,
            None,
            {
                "username": "new_invite_user",
                "password": "Strong!Signup#Pass2026",
                "invite_code": env.invite_code,
            },
            None,
        ),
        EndpointCase(
            "POST",
            "/v1/auth/access-requests",
            "/v1/auth/access-requests",
            True,
            frozenset(),
            None,
            False,
            None,
            {"username": "req_new_user", "note": "Need Store A"},
            None,
        ),
        EndpointCase(
            "POST",
            "/v1/auth/password-reset/confirm",
            "/v1/auth/password-reset/confirm",
            True,
            frozenset(),
            None,
            False,
            None,
            {"token": env.reset_token, "new_password": "Rotated!Strong#Pass2026"},
            None,
        ),
        EndpointCase(
            "GET", "/v1/auth/me", "/v1/auth/me", False, all_roles, None, False, None, None, None
        ),
        EndpointCase(
            "POST",
            "/v1/auth/invites",
            "/v1/auth/invites",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            {"role": "store_manager", "store_ids": ["STORE_A"], "ttl_hours": 12},
            None,
        ),
        EndpointCase(
            "POST",
            "/v1/auth/access-requests/{request_id}/approve",
            "/v1/auth/access-requests/REQ_1/approve",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            {"role": "store_manager", "store_ids": ["STORE_A"]},
            None,
        ),
        EndpointCase(
            "POST",
            "/v1/auth/access-requests/{request_id}/deny",
            "/v1/auth/access-requests/REQ_1/deny",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            {},
            None,
        ),
        EndpointCase(
            "POST",
            "/v1/auth/password-reset/issue",
            "/v1/auth/password-reset/issue",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            {"username": "mgr_a", "ttl_hours": 2},
            None,
        ),
        EndpointCase(
            "GET",
            "/v1/stores",
            "/v1/stores",
            False,
            all_roles,
            None,
            False,
            None,
            None,
            "?limit=999",
        ),
        EndpointCase(
            "GET",
            "/v1/stores/{store_id}/daily-list",
            "/v1/stores/STORE_A/daily-list",
            False,
            all_roles,
            None,
            True,
            "/v1/stores/STORE_B/daily-list",
            None,
            "?date=not-a-date",
        ),
        EndpointCase(
            "GET",
            "/v1/stores/{store_id}/daily-list/export",
            "/v1/stores/STORE_A/daily-list/export",
            False,
            all_roles,
            None,
            True,
            "/v1/stores/STORE_B/daily-list/export",
            None,
            "?objective=invalid_obj",
        ),
        EndpointCase(
            "GET",
            "/v1/stores/{store_id}/candidates/{candidate_id}",
            "/v1/stores/STORE_A/candidates/CAND_A",
            False,
            all_roles,
            None,
            True,
            "/v1/stores/STORE_B/candidates/CAND_A",
            None,
            None,
        ),
        EndpointCase(
            "GET",
            "/v1/stores/{store_id}/skus/{sku_id}/series",
            "/v1/stores/STORE_A/skus/SKU_1/series",
            False,
            all_roles,
            None,
            True,
            "/v1/stores/STORE_B/skus/SKU_1/series",
            None,
            "?limit=999",
        ),
        EndpointCase(
            "POST",
            "/v1/stores/{store_id}/verdicts",
            "/v1/stores/STORE_A/verdicts",
            False,
            verdict_roles,
            "analyst_a",
            True,
            "/v1/stores/STORE_B/verdicts",
            {
                "sku_id": "SKU_1",
                "verdict_date": "2026-09-10",
                "reason_code": "shelf_fine",
                "idempotency_key": "neg-test-verdict-1",
                "previous_on_hand": 6.0,
            },
            None,
        ),
        EndpointCase(
            "GET",
            "/v1/stores/{store_id}/verdicts",
            "/v1/stores/STORE_A/verdicts",
            False,
            all_roles,
            None,
            True,
            "/v1/stores/STORE_B/verdicts",
            None,
            "?limit=500",
        ),
        EndpointCase(
            "POST",
            "/v1/stores/{store_id}/verdicts/{verdict_id}/undo",
            "/v1/stores/STORE_A/verdicts/VERD_A/undo",
            False,
            verdict_roles,
            "analyst_a",
            True,
            "/v1/stores/STORE_B/verdicts/VERD_A/undo",
            {"reason": "accidental tap"},
            None,
        ),
        EndpointCase(
            "GET",
            "/v1/stores/{store_id}/verdicts/{verdict_id}/fix-card",
            "/v1/stores/STORE_A/verdicts/VERD_A/fix-card",
            False,
            all_roles,
            None,
            True,
            "/v1/stores/STORE_B/verdicts/VERD_A/fix-card",
            None,
            None,
        ),
        EndpointCase(
            "GET",
            "/v1/stores/{store_id}/reorders",
            "/v1/stores/STORE_A/reorders",
            False,
            all_roles,
            None,
            True,
            "/v1/stores/STORE_B/reorders",
            None,
            "?offset=-5",
        ),
        EndpointCase(
            "GET",
            "/v1/stores/{store_id}/health",
            "/v1/stores/STORE_A/health",
            False,
            all_roles,
            None,
            True,
            "/v1/stores/STORE_B/health",
            None,
            None,
        ),
        EndpointCase(
            "GET",
            "/v1/impact",
            "/v1/impact",
            False,
            analytics_roles,
            "mgr_a",
            False,
            None,
            None,
            None,
        ),
        EndpointCase(
            "POST",
            "/v1/impact/recalc",
            "/v1/impact/recalc",
            False,
            analytics_roles,
            "mgr_a",
            False,
            None,
            {"minutes_per_check": 2.0, "recovery_rate": 0.75},
            None,
        ),
        EndpointCase(
            "GET",
            "/v1/model-lab",
            "/v1/model-lab",
            False,
            analytics_roles,
            "mgr_a",
            False,
            None,
            None,
            None,
        ),
        EndpointCase(
            "GET",
            "/v1/insights/systemic-queue",
            "/v1/insights/systemic-queue",
            False,
            analytics_roles,
            "mgr_a",
            False,
            None,
            None,
            "?limit=999",
        ),
        EndpointCase(
            "GET",
            "/v1/insights/blind-spots",
            "/v1/insights/blind-spots",
            False,
            all_roles,
            None,
            True,
            "/v1/insights/blind-spots?store_id=STORE_B",
            None,
            "?limit=999",
        ),
        EndpointCase(
            "GET",
            "/v1/insights/digest",
            "/v1/insights/digest",
            False,
            all_roles,
            None,
            True,
            "/v1/insights/digest?store_id=STORE_B",
            None,
            "?limit=999",
        ),
        EndpointCase(
            "GET",
            "/v1/admin/users",
            "/v1/admin/users",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            None,
            "?limit=999",
        ),
        EndpointCase(
            "POST",
            "/v1/admin/users/{user_id}/status",
            "/v1/admin/users/usr_hq_a/status",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            {"is_active": True},
            None,
        ),
        EndpointCase(
            "GET",
            "/v1/admin/invites",
            "/v1/admin/invites",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            None,
            "?limit=999",
        ),
        EndpointCase(
            "GET",
            "/v1/admin/access-requests",
            "/v1/admin/access-requests",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            None,
            "?status=bogus",
        ),
        EndpointCase(
            "POST",
            "/v1/admin/uploads",
            "/v1/admin/uploads",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            {"filename": "obs.csv", "content_base64": csv_b64, "source": "synthetic"},
            None,
        ),
        EndpointCase(
            "GET",
            "/v1/admin/ingest-runs",
            "/v1/admin/ingest-runs",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            None,
            "?limit=999",
        ),
        EndpointCase(
            "GET",
            "/v1/admin/ingest-runs/{run_id}/quarantine",
            "/v1/admin/ingest-runs/RUN_1/quarantine",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            None,
            "?limit=999",
        ),
        EndpointCase(
            "GET",
            "/v1/admin/configs",
            "/v1/admin/configs",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            None,
            "?limit=999",
        ),
        EndpointCase(
            "POST",
            "/v1/admin/configs",
            "/v1/admin/configs",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            {"payload": {"delist_run_days": 8}},
            None,
        ),
        EndpointCase(
            "GET",
            "/v1/admin/audit",
            "/v1/admin/audit",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            None,
            "?limit=999",
        ),
        EndpointCase(
            "GET",
            "/v1/admin/audit/verify",
            "/v1/admin/audit/verify",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            None,
            None,
        ),
        EndpointCase(
            "GET",
            "/v1/admin/data-health",
            "/v1/admin/data-health",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            None,
            None,
        ),
        EndpointCase(
            "POST",
            "/v1/admin/run-detect-now",
            "/v1/admin/run-detect-now",
            False,
            admin_only,
            "mgr_a",
            False,
            None,
            {"use_sample": True},
            None,
        ),
    ]


def _login_client(env: SeededApiEnv, username: str) -> TestClient:
    client = TestClient(env.app)
    res = client.post(
        "/v1/auth/login",
        json={"username": username, "password": env.passwords[username]},
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 200, f"Login failed for {username}: {res.text}"
    return client


def test_every_registered_route_is_covered_in_negative_matrix(tmp_path: Path) -> None:
    """Prove no FastAPI APIRoute was omitted from the negative test matrix."""
    env = _build_env(tmp_path)
    registered: set[tuple[str, str]] = set()
    for route in env.app.routes:
        if isinstance(route, APIRoute):
            for method in route.methods:
                if method in {"HEAD", "OPTIONS"}:
                    continue
                registered.add((method, route.path))

    covered = {(case.method, case.route_pattern) for case in _endpoint_matrix(env)}
    missing = sorted(registered - covered)
    extra = sorted(covered - registered)
    assert missing == [], f"Uncovered API routes in negative matrix: {missing}"
    assert extra == [], f"Stale matrix routes not registered: {extra}"


def test_negative_matrix_every_endpoint(tmp_path: Path) -> None:
    """For EVERY endpoint test: no session, wrong role, wrong store, malformed, oversize, extra."""
    env = _build_env(tmp_path)
    matrix = _endpoint_matrix(env)

    with (
        TestClient(env.app) as anon,
        _login_client(env, "admin") as admin_client,
        _login_client(env, "mgr_a") as mgr_client,
        _login_client(env, "analyst_a") as analyst_client,
    ):
        role_clients = {
            "admin": admin_client,
            "mgr_a": mgr_client,
            "analyst_a": analyst_client,
        }

        for case in matrix:
            headers = CSRF_HEADERS if case.method == "POST" else {}

            # 1. No session
            if not case.public:
                no_sess = anon.request(
                    case.method,
                    case.sample_path,
                    json=case.valid_body if case.method == "POST" else None,
                    headers=headers,
                )
                assert no_sess.status_code == 401, (
                    f"{case.method} {case.route_pattern}: expected 401 no session, "
                    f"got {no_sess.status_code} ({no_sess.text})"
                )
                assert "detail" in no_sess.json()

            # 2. Wrong role
            if case.wrong_role_user is not None:
                wrong_client = role_clients[case.wrong_role_user]
                wr = wrong_client.request(
                    case.method,
                    case.sample_path,
                    json=case.valid_body if case.method == "POST" else None,
                    headers=headers,
                )
                assert wr.status_code == 403, (
                    f"{case.method} {case.route_pattern}: expected 403 wrong role, "
                    f"got {wr.status_code} ({wr.text})"
                )
                assert "detail" in wr.json()

            # 3. Wrong store (scoped user attempting cross-store access)
            if case.store_scoped and case.wrong_store_path is not None:
                ws = mgr_client.request(
                    case.method,
                    case.wrong_store_path,
                    json=case.valid_body if case.method == "POST" else None,
                    headers=headers,
                )
                assert ws.status_code == 403, (
                    f"{case.method} {case.route_pattern}: expected 403 wrong store, "
                    f"got {ws.status_code} ({ws.text})"
                )
                assert "detail" in ws.json()

            # Select an authorized client for input-validation tests
            if case.public:
                auth_client = anon
            elif "admin" in case.allowed_roles and len(case.allowed_roles) == 1:
                auth_client = admin_client
            elif "store_manager" in case.allowed_roles:
                auth_client = mgr_client
            else:
                auth_client = analyst_client

            # 4. Malformed body / malformed query input
            if case.method == "POST":
                mal = auth_client.post(
                    case.sample_path,
                    content=b"{malformed-json",
                    headers={**CSRF_HEADERS, "Content-Type": "application/json"},
                )
                assert mal.status_code == 422, (
                    f"{case.method} {case.route_pattern}: expected 422 malformed body, "
                    f"got {mal.status_code}"
                )
                mal_json = mal.json()
                assert mal_json["detail"] == "Validation failed."
                assert isinstance(mal_json["errors"], list)
            elif case.malformed_query is not None:
                mal_q = auth_client.get(f"{case.sample_path}{case.malformed_query}")
                assert mal_q.status_code == 422, (
                    f"{case.method} {case.route_pattern}: expected 422 malformed query, "
                    f"got {mal_q.status_code}"
                )
                assert "detail" in mal_q.json()

            # 5. Oversize body (> REQUEST_MAX_BODY_BYTES=2048)
            oversize = auth_client.request(
                case.method,
                case.sample_path,
                content=b'{"pad":"' + (b"x" * 3072) + b'"}',
                headers={**headers, "Content-Type": "application/json"},
            )
            assert oversize.status_code == 413, (
                f"{case.method} {case.route_pattern}: expected 413 oversize body, "
                f"got {oversize.status_code}"
            )
            assert oversize.json() == {"detail": "Request body too large."}

            # 6. Unknown field (extra="forbid" on every POST endpoint)
            if case.method == "POST":
                payload_with_extra = dict(case.valid_body or {})
                payload_with_extra["unknown_extra_field"] = "forbidden"
                extra_resp = auth_client.post(
                    case.sample_path,
                    json=payload_with_extra,
                    headers=CSRF_HEADERS,
                )
                assert extra_resp.status_code == 422, (
                    f"{case.method} {case.route_pattern}: expected 422 unknown field, "
                    f"got {extra_resp.status_code} ({extra_resp.text})"
                )
                extra_json = extra_resp.json()
                assert extra_json["detail"] == "Validation failed."
                assert any(err["type"] == "extra_forbidden" for err in extra_json["errors"])
