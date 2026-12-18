"""Functional & invariant integration tests for the versioned /v1 API (Prompt 12)."""

from __future__ import annotations

import base64
import csv
import io
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from app.domain.models import (
    CandidateScopeFlag,
    CandidateType,
    SourceKind,
    VerdictReasonCode,
)
from app.domain.scope import Role
from app.main import create_app
from app.repositories.orm import (
    AuditLogORM,
    CandidateORM,
    ChartSeriesORM,
    DetectabilityORM,
    FilterStateORM,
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
from app.repositories.sqlite import SQLAlchemyStoreRepository, create_session_factory
from app.security.passwords import hash_password
from app.security.rate_limit import InMemoryRateLimiter
from app.settings import Settings
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

CSRF_HEADERS = {
    "Origin": "http://localhost:3000",
    "X-Requested-With": "XMLHttpRequest",
}
DAY = date(2026, 9, 10)
NOW = datetime(2026, 9, 10, 9, 0, tzinfo=UTC)


def _setup_app(
    tmp_path: Path,
    *,
    num_candidates: int = 25,
) -> tuple[FastAPI, sessionmaker[Session], dict[str, str]]:
    db_path = tmp_path / "api_v1.db"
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
    }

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
            ]
        )
        for idx in range(num_candidates):
            kid = f"SKU_{idx:03d}"
            db.add(
                SkuORM(
                    sku_id=kid,
                    name=f"=FormulaName {kid}" if idx == 0 else f"Item {kid}",
                    category=f"Cat_{idx % 3}",
                    unit_price=100.0 + idx,
                    unit_margin=5.0 if idx < 15 else 80.0,
                    source=SourceKind.SYNTHETIC.value,
                    created_at=NOW,
                )
            )
        db.flush()

        for idx in range(num_candidates):
            kid = f"SKU_{idx:03d}"
            score = round(0.95 - (idx * 0.02), 4)
            # Deliberately create a score tie between idx=2 and idx=3 to test stable sku_id order
            if idx == 3:
                score = round(0.95 - (2 * 0.02), 4)
            reason = "=CMD('calc')" if idx == 0 else f"Silent {5 + idx % 4} days with 6 on hand"
            db.add(
                CandidateORM(
                    candidate_id=f"CAND_{idx:03d}",
                    candidate_date=DAY,
                    store_id="STORE_A",
                    sku_id=kid,
                    score=score,
                    candidate_type=CandidateType.PHANTOM.value,
                    reason=reason,
                    evidence_json={
                        "silent_days": 5,
                        "expected_lost_units": 10.0 - idx * 0.1,
                    },
                    onset_earliest=DAY - timedelta(days=5),
                    onset_most_likely=DAY - timedelta(days=4),
                    cause_hypotheses_json=[{"cause": "receiving_or_putaway", "score": 0.75}],
                    scope_flag=CandidateScopeFlag.STORE_LOCAL.value,
                    source=SourceKind.SYNTHETIC.value,
                    created_at=NOW,
                )
            )

        for d_off in range(10):
            d_pt = DAY - timedelta(days=9 - d_off)
            db.add(
                ChartSeriesORM(
                    point_id=f"PT_{d_off}",
                    series_date=d_pt,
                    store_id="STORE_A",
                    sku_id="SKU_000",
                    units_sold=3.0 if d_off < 5 else 0.0,
                    on_hand=8.0,
                    on_promo=(d_off == 2),
                    suspicion_score=0.05 if d_off < 5 else 0.88,
                    source=SourceKind.SYNTHETIC.value,
                )
            )

        db.add(
            DetectabilityORM(
                record_id="DET_000",
                store_id="STORE_A",
                sku_id="SKU_000",
                expected_daily_demand=3.0,
                days_to_detect=4,
                is_blind_spot=False,
                cycle_count_cadence_days=30,
                source=SourceKind.SYNTHETIC.value,
                updated_at=NOW,
            )
        )
        db.add(
            DetectabilityORM(
                record_id="DET_BLIND_B",
                store_id="STORE_B",
                sku_id="SKU_001",
                expected_daily_demand=0.1,
                days_to_detect=25,
                is_blind_spot=True,
                cycle_count_cadence_days=7,
                source=SourceKind.SYNTHETIC.value,
                updated_at=NOW,
            )
        )
        db.add(
            FilterStateORM(
                store_id="STORE_A",
                sku_id="SKU_000",
                last_date=DAY - timedelta(days=1),
                posterior_phantom=0.91,
                expected_demand=3.0,
                silent_days=5,
                state_payload_json={"posterior_phantom": 0.91, "expected_demand": 3.0},
                source=SourceKind.SYNTHETIC.value,
                updated_at=NOW,
            )
        )
        db.add(
            StoreHealthWeeklyORM(
                health_id="HLTH_A_W1",
                week_start=date(2026, 9, 7),
                store_id="STORE_A",
                phantom_rate_estimate=0.12,
                phantom_rate_ci_low=0.04,
                phantom_rate_ci_high=0.28,
                trend_delta=-0.02,
                cause_mix_json={"receiving_or_putaway": 1.0},
                blind_spot_count=0,
                source=SourceKind.SYNTHETIC.value,
                created_at=NOW,
            )
        )
        db.add(
            SystemicIssueORM(
                issue_id="SYS_SKU_000",
                issue_date=DAY,
                sku_id="SKU_000",
                affected_store_ids_json=["STORE_A", "STORE_B"],
                affected_store_count=2,
                onset_date=DAY - timedelta(days=3),
                estimated_lost_units=24.0,
                summary="Systemic outage on SKU_000",
                source=SourceKind.SYNTHETIC.value,
                created_at=NOW,
            )
        )
        db.add_all(
            [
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
            ]
        )
        db.flush()
        for uid, sids in (
            ("usr_admin", ("STORE_A", "STORE_B")),
            ("usr_mgr_a", ("STORE_A",)),
            ("usr_analyst_a", ("STORE_A",)),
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
        db.commit()

    settings = Settings.model_validate(
        {
            "APP_ENV": "test",
            "DATABASE_URL": db_url,
            "SESSION_SECRET": "test-v1-secret-key-at-least-32-chars",
            "DATA_DIR": str(data_dir),
            "ALLOWED_ORIGINS": "http://localhost:3000",
            "REQUEST_MAX_BODY_BYTES": 2 * 1024 * 1024,
        }
    )
    app = create_app(settings, session_factory=sf)
    app.state.reports_dir = reports_dir
    app.state.rate_limiter = InMemoryRateLimiter(
        {"login": (500, 60), "invite": (500, 60), "signup": (500, 60), "reset": (500, 60)}
    )
    return app, sf, passwords


def _login(app: FastAPI, username: str, password: str) -> TestClient:
    client = TestClient(app)
    resp = client.post(
        "/v1/auth/login",
        json={"username": username, "password": password},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 200
    return client


def test_healthz_and_readyz_return_no_data(tmp_path: Path) -> None:
    """/healthz and /readyz return empty bodies; /readyz returns 503 when DB is unavailable."""
    app, _sf, _pw = _setup_app(tmp_path)
    with TestClient(app) as client:
        hz = client.get("/healthz")
        assert hz.status_code == 204
        assert hz.content == b""

        rz = client.get("/readyz")
        assert rz.status_code == 204
        assert rz.content == b""

        app.state.session_factory = None
        rz_down = client.get("/readyz")
        assert rz_down.status_code == 503
        assert rz_down.content == b""


def test_daily_list_cap_stable_order_objectives_and_safe_csv_export(tmp_path: Path) -> None:
    """Daily-list caps at 20 with deterministic order, objective switch, and safe CSV export."""
    app, _sf, passwords = _setup_app(tmp_path, num_candidates=25)
    with _login(app, "mgr_a", passwords["mgr_a"]) as mgr:
        # Pagination cap on /v1/stores
        stores_resp = mgr.get("/v1/stores?limit=1&offset=0")
        assert stores_resp.status_code == 200
        assert stores_resp.json()["total"] == 1
        assert [s["store_id"] for s in stores_resp.json()["stores"]] == ["STORE_A"]

        # Daily list capped at 20 and deterministic order (ties broken by sku_id asc)
        r1 = mgr.get("/v1/stores/STORE_A/daily-list?objective=benchmark")
        r2 = mgr.get("/v1/stores/STORE_A/daily-list?objective=benchmark")
        assert r1.status_code == 200
        assert r1.json() == r2.json()
        items = r1.json()["items"]
        assert len(items) == 20
        assert [i["rank"] for i in items] == list(range(1, 21))
        # Tied score on SKU_002 and SKU_003 keeps ascending sku_id order
        assert items[2]["sku_id"] == "SKU_002"
        assert items[3]["sku_id"] == "SKU_003"

        # Business objective re-ranks high-margin items first while preserving <= 20 cap
        rb = mgr.get("/v1/stores/STORE_A/daily-list?objective=business")
        assert rb.status_code == 200
        bus_items = rb.json()["items"]
        assert len(bus_items) == 20
        assert rb.json()["objective"] == "business"
        assert bus_items[0]["sku_id"] != items[0]["sku_id"]

        # CSV export neutralizes formula prefixes on text fields without altering IDs
        csv_resp = mgr.get("/v1/stores/STORE_A/daily-list/export?objective=benchmark")
        assert csv_resp.status_code == 200
        assert csv_resp.headers["content-type"].startswith("text/csv")
        rows = list(csv.DictReader(io.StringIO(csv_resp.text)))
        assert len(rows) == 20
        assert rows[0]["sku_id"] == "SKU_000"
        assert rows[0]["sku_name"].startswith("'=")
        assert rows[0]["reason"].startswith("'=")


def test_candidate_detail_and_sku_series_windowing(tmp_path: Path) -> None:
    """Candidate detail exposes evidence/onset/causes and SKU series respects window & paging."""
    app, _sf, passwords = _setup_app(tmp_path, num_candidates=5)
    with _login(app, "mgr_a", passwords["mgr_a"]) as mgr:
        detail = mgr.get("/v1/stores/STORE_A/candidates/CAND_000")
        assert detail.status_code == 200
        body = detail.json()
        assert body["candidate_id"] == "CAND_000"
        assert body["evidence"]["silent_days"] == 5
        assert body["onset_earliest"] == (DAY - timedelta(days=5)).isoformat()
        assert body["sku"]["sku_id"] == "SKU_000"
        assert body["detectability"]["days_to_detect"] == 4

        series = mgr.get("/v1/stores/STORE_A/skus/SKU_000/series?window_days=5&limit=3&offset=1")
        assert series.status_code == 200
        sbody = series.json()
        assert sbody["total"] == 5
        assert len(sbody["points"]) == 3
        assert sbody["window_days"] == 5


def test_verdict_atomic_phantom_closure_idempotency_and_rollback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Phantom verdict creates adjustment + queues reset in ONE transaction; non-phantom skips."""
    app, sf, passwords = _setup_app(tmp_path, num_candidates=5)
    with _login(app, "mgr_a", passwords["mgr_a"]) as mgr:
        # 1. Non-phantom verdict creates verdict ONLY (never stock adjustment or reset)
        fine = mgr.post(
            "/v1/stores/STORE_A/verdicts",
            json={
                "sku_id": "SKU_001",
                "verdict_date": DAY.isoformat(),
                "reason_code": "shelf_fine",
                "idempotency_key": "idem-fine-1",
                "previous_on_hand": 7.0,
            },
            headers=CSRF_HEADERS,
        )
        assert fine.status_code == 201
        fine_body = fine.json()
        assert fine_body["idempotent_replay"] is False
        assert fine_body["stock_adjustment"] is None
        assert fine_body["reorder_suggestion"] is None
        assert fine_body["state_reset_queued"] is False

        # 2. Confirmed phantom atomically writes verdict + stock_adjustment + filter reset + reorder
        phantom = mgr.post(
            "/v1/stores/STORE_A/verdicts",
            json={
                "sku_id": "SKU_000",
                "verdict_date": DAY.isoformat(),
                "reason_code": "found_phantom",
                "idempotency_key": "idem-phantom-1",
                "previous_on_hand": 8.0,
                "new_on_hand": 0.0,
                "expected_daily_demand": 3.0,
                "lead_time_days": 4,
            },
            headers=CSRF_HEADERS,
        )
        assert phantom.status_code == 201
        p_body = phantom.json()
        assert p_body["idempotent_replay"] is False
        assert p_body["stock_adjustment"]["previous_on_hand"] == 8.0
        assert p_body["stock_adjustment"]["new_on_hand"] == 0.0
        assert p_body["reorder_suggestion"]["suggested_qty"] == 12.0
        assert p_body["state_reset_queued"] is True
        verdict_id = p_body["verdict"]["verdict_id"]

        # Verify filter_state was reset in DB
        with sf() as db:
            fs = db.get(FilterStateORM, ("STORE_A", "SKU_000"))
            assert fs is not None
            assert fs.silent_days == 0
            assert fs.state_payload_json.get("reset_queued") is True

        # 3. Idempotency replay returns identical verdict without duplicating adjustments
        replay = mgr.post(
            "/v1/stores/STORE_A/verdicts",
            json={
                "sku_id": "SKU_000",
                "verdict_date": DAY.isoformat(),
                "reason_code": "found_phantom",
                "idempotency_key": "idem-phantom-1",
                "previous_on_hand": 8.0,
            },
            headers=CSRF_HEADERS,
        )
        assert replay.status_code == 201
        assert replay.json()["idempotent_replay"] is True
        assert replay.json()["verdict"]["verdict_id"] == verdict_id
        with sf() as db:
            adjs = db.scalars(select(StockAdjustmentORM)).all()
            reords = db.scalars(select(ReorderSuggestionORM)).all()
            assert len(adjs) == 1
            assert len(reords) == 1

        # 4. Fix card & reorders endpoints return closure details
        card = mgr.get(f"/v1/stores/STORE_A/verdicts/{verdict_id}/fix-card")
        assert card.status_code == 200
        assert card.json()["stock_adjustment"]["adjustment_id"] == p_body["stock_adjustment"][
            "adjustment_id"
        ]
        assert card.json()["recovery_summary"]["is_gated"] is True

        reorders = mgr.get("/v1/stores/STORE_A/reorders")
        assert reorders.status_code == 200
        assert reorders.json()["total"] == 1

        # 5. Undo reverses stock adjustment and restores filter state
        undo = mgr.post(
            f"/v1/stores/STORE_A/verdicts/{verdict_id}/undo",
            json={"reason": "rechecked"},
            headers=CSRF_HEADERS,
        )
        assert undo.status_code == 200
        assert undo.json()["reverted_adjustment"]["is_reverted"] is True
        assert undo.json()["filter_state_restored"] is True

        # 6. Atomicity proof: mid-transaction failure rolls back verdict too
        def _boom(*args: Any, **kwargs: Any) -> Any:
            del args, kwargs
            raise RuntimeError("Simulated mid-transaction failure")

        verdicts_before = len(mgr.get("/v1/stores/STORE_A/verdicts").json()["verdicts"])
        with sf() as db:
            audit_before = len(db.scalars(select(AuditLogORM)).all())

        monkeypatch.setattr(SQLAlchemyStoreRepository, "record_verdict_closure_atomic", _boom)
        with pytest.raises(RuntimeError, match="Simulated mid-transaction failure"):
            mgr.post(
                "/v1/stores/STORE_A/verdicts",
                json={
                    "sku_id": "SKU_002",
                    "verdict_date": DAY.isoformat(),
                    "reason_code": "found_phantom",
                    "idempotency_key": "idem-rollback-check",
                    "previous_on_hand": 5.0,
                },
                headers=CSRF_HEADERS,
            )

        with sf() as db:
            assert len(db.scalars(select(VerdictORM)).all()) == verdicts_before
            assert len(db.scalars(select(AuditLogORM)).all()) == audit_before


def test_impact_model_lab_insights_and_admin_endpoints(tmp_path: Path) -> None:
    """Impact recalc, model-lab, insights, admin workflows, and OpenAPI freshness work."""
    app, _sf, passwords = _setup_app(tmp_path, num_candidates=5)

    with (
        _login(app, "analyst_a", passwords["analyst_a"]) as analyst,
        _login(app, "admin", passwords["admin"]) as admin,
    ):
        # Impact get & recalc
        imp = analyst.get("/v1/impact")
        assert imp.status_code == 200
        base_net = imp.json()["chain_scaled_summary"]["net_recovered_inr"]

        rec = analyst.post(
            "/v1/impact/recalc",
            json={"minutes_per_check": 3.0, "wage_per_hour_inr": 240.0},
            headers=CSRF_HEADERS,
        )
        assert rec.status_code == 200
        assert rec.json()["chain_scaled_summary"]["net_recovered_inr"] < base_net

        # Model lab
        ml = analyst.get("/v1/model-lab")
        assert ml.status_code == 200
        assert ml.json()["source_kind"] == "synthetic"

        # Insights: systemic queue, blind-spots, store health & digest
        sq = analyst.get("/v1/insights/systemic-queue")
        assert sq.status_code == 200
        assert sq.json()["total"] == 1

        bs = analyst.get("/v1/insights/blind-spots")
        assert bs.status_code == 200
        assert bs.json()["total"] == 1
        assert bs.json()["items"][0]["store_id"] == "STORE_A"

        sh = analyst.get("/v1/stores/STORE_A/health")
        assert sh.status_code == 200
        assert sh.json()["is_estimate"] is True
        assert "STORE_A" in sh.json()["digest"]

        dig = analyst.get("/v1/insights/digest")
        assert dig.status_code == 200
        assert dig.json()["total"] == 1

        # Admin: users, status, invites, access-requests, uploads, configs, audit, detect
        users = admin.get("/v1/admin/users")
        assert users.status_code == 200
        assert users.json()["total"] == 3
        for u in users.json()["users"]:
            assert "password_hash" not in u

        st_upd = admin.post(
            "/v1/admin/users/usr_analyst_a/status",
            json={"is_active": False},
            headers=CSRF_HEADERS,
        )
        assert st_upd.status_code == 200
        assert st_upd.json()["is_active"] is False

        invs = admin.get("/v1/admin/invites")
        assert invs.status_code == 200

        reqs = admin.get("/v1/admin/access-requests")
        assert reqs.status_code == 200

        # Hostile EXE upload is rejected
        exe_b64 = base64.b64encode(b"MZ" + b"\x00" * 32).decode("ascii")
        bad_up = admin.post(
            "/v1/admin/uploads",
            json={"filename": "malware.csv", "content_base64": exe_b64},
            headers=CSRF_HEADERS,
        )
        assert bad_up.status_code == 400

        # Valid CSV upload succeeds
        csv_b64 = base64.b64encode(
            b"date,store_id,sku_id,units_sold,on_hand,on_promo\n"
            b"2026-09-08,STORE_A,SKU_000,3,9,0\n"
            b"2026-09-09,STORE_A,SKU_000,2,7,1\n"
        ).decode("ascii")
        good_up = admin.post(
            "/v1/admin/uploads",
            json={"filename": "obs.csv", "content_base64": csv_b64, "source": "synthetic"},
            headers=CSRF_HEADERS,
        )
        assert good_up.status_code == 201
        assert good_up.json()["status"] == "completed"

        runs = admin.get("/v1/admin/ingest-runs")
        assert runs.status_code == 200
        run_id = runs.json()["runs"][0]["run_id"]
        quar = admin.get(f"/v1/admin/ingest-runs/{run_id}/quarantine")
        assert quar.status_code == 200

        cfg_post = admin.post(
            "/v1/admin/configs",
            json={"payload": {"delist_run_days": 8, "ranker": "learned"}},
            headers=CSRF_HEADERS,
        )
        assert cfg_post.status_code == 201
        assert cfg_post.json()["version"] == 1
        assert admin.get("/v1/admin/configs").json()["total"] == 1

        aud = admin.get("/v1/admin/audit")
        assert aud.status_code == 200
        assert aud.json()["total"] >= 1
        ver = admin.get("/v1/admin/audit/verify")
        assert ver.status_code == 200
        assert ver.json()["is_valid"] is True

        dh = admin.get("/v1/admin/data-health")
        assert dh.status_code == 200
        assert dh.json()["audit_chain_valid"] is True

        det = admin.post(
            "/v1/admin/run-detect-now",
            json={"use_sample": True},
            headers=CSRF_HEADERS,
        )
        assert det.status_code == 200
        assert det.json()["candidates_written"] > 0

    # OpenAPI schema file matches app.openapi()
    repo_root = Path(__file__).resolve().parents[3]
    openapi_path = repo_root / "docs" / "openapi.json"
    assert openapi_path.is_file(), "docs/openapi.json must be exported"
    expected_openapi = json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n"
    assert openapi_path.read_text(encoding="utf-8") == expected_openapi
