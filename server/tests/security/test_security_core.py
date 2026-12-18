"""Security core verification tests (Prompt 11)."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from app.domain.models import SourceKind
from app.domain.scope import Role
from app.main import create_app
from app.repositories.orm import StoreORM
from app.repositories.sqlite import (
    SQLAlchemyAuditRepository,
    SQLAlchemyAuthRepository,
    create_session_factory,
)
from app.security.audit import verify_audit_chain
from app.security.lockout import LoginLockoutTracker
from app.security.passwords import (
    WeakPasswordError,
    constant_time_equals,
    hash_password,
    verify_password,
)
from app.security.policy import DenyByDefaultPolicyMiddleware
from app.security.rate_limit import InMemoryRateLimiter
from app.security.sessions import SESSION_COOKIE_NAME, SessionManager, hash_token
from app.settings import Settings
from cli.create_admin import create_admin_interactive
from cli.create_admin import main as create_admin_main
from cli.verify_audit import main as verify_audit_main
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

CSRF_HEADERS = {
    "Origin": "http://localhost:3000",
    "X-Requested-With": "XMLHttpRequest",
}


def _make_settings(
    db_path: Path,
    *,
    cookie_secure: bool = False,
    idle_minutes: int = 30,
    absolute_hours: int = 12,
    max_body_bytes: int = 1024 * 1024,
) -> tuple[Settings, sessionmaker[Session]]:
    db_url = f"sqlite:///{db_path.as_posix()}"
    server_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(server_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(server_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")
    sf = create_session_factory(db_url)
    settings = Settings.model_validate(
        {
            "APP_ENV": "test",
            "DATABASE_URL": db_url,
            "SESSION_SECRET": "super-secret-session-test-key-0123456789",
            "ALLOWED_ORIGINS": "http://localhost:3000",
            "COOKIE_SECURE": cookie_secure,
            "SESSION_IDLE_MINUTES": idle_minutes,
            "SESSION_ABSOLUTE_HOURS": absolute_hours,
            "REQUEST_MAX_BODY_BYTES": max_body_bytes,
        }
    )
    return settings, sf


def _seed_stores(sf: sessionmaker[Session]) -> None:
    now = datetime.now(UTC)
    with sf() as db:
        db.add_all(
            [
                StoreORM(
                    store_id="S001",
                    name="Store One",
                    store_format="Hyper",
                    region="North",
                    timezone="Asia/Kolkata",
                    city_tier=1,
                    size_sqft=25000,
                    opening_date=None,
                    label_split="dev_labelled",
                    source=str(SourceKind.REAL),
                    created_at=now,
                ),
                StoreORM(
                    store_id="S002",
                    name="Store Two",
                    store_format="Super",
                    region="South",
                    timezone="Asia/Kolkata",
                    city_tier=2,
                    size_sqft=15000,
                    opening_date=None,
                    label_split="dev_labelled",
                    source=str(SourceKind.REAL),
                    created_at=now,
                ),
            ]
        )
        db.commit()


def _create_admin(sf: sessionmaker[Session], *, username: str, password: str) -> None:
    inputs = iter([username])
    secrets = iter([password, password])
    create_admin_interactive(
        sf,
        prompt_fn=lambda _p: next(inputs),
        secret_fn=lambda _p: next(secrets),
    )


def test_password_policy_argon2id_and_constant_time() -> None:
    """Common or short passwords are rejected; hashes use Argon2id and verify safely."""
    with pytest.raises(WeakPasswordError):
        hash_password("password123")
    with pytest.raises(WeakPasswordError):
        hash_password("short")
    with pytest.raises(WeakPasswordError):
        hash_password("AliceManager2026!", username="AliceManager")

    strong = "V3ry!Strong#Retail99"
    digest = hash_password(strong, username="alice")
    assert digest.startswith("$argon2id$")
    assert verify_password(digest, strong) is True
    assert verify_password(digest, "WrongPassword!99") is False
    assert constant_time_equals("abc", "abc") is True
    assert constant_time_equals("abc", "abd") is False


def test_create_admin_cli_rejects_password_flag_and_prompts_interactively(tmp_path: Path) -> None:
    """Admin CLI never accepts password flags and seeds admin + audit row cleanly."""
    db_path = tmp_path / "admin.db"
    _, sf = _make_settings(db_path)
    _seed_stores(sf)

    with pytest.raises(SystemExit) as exc_info:
        create_admin_main(["--database-url", f"sqlite:///{db_path.as_posix()}", "--password", "x"])
    assert exc_info.value.code == 2

    admin_pw = "Admin!Bootstrap#Secret99"
    _create_admin(sf, username="boss_admin", password=admin_pw)

    auth_repo = SQLAlchemyAuthRepository(sf)
    admin = auth_repo.get_user_by_username("boss_admin")
    assert admin is not None
    assert admin.role == Role.ADMIN
    assert auth_repo.get_user_store_ids(admin.user_id) == frozenset({"S001", "S002"})
    assert verify_audit_chain(SQLAlchemyAuditRepository(sf)).is_valid is True


def test_unauthenticated_and_cross_store_isolation_denied(tmp_path: Path) -> None:
    """Unauthenticated calls return 401 and store managers cannot read sibling stores."""
    settings, sf = _make_settings(tmp_path / "scope.db")
    _seed_stores(sf)
    admin_pw = "Admin!Scope#Test99"
    _create_admin(sf, username="root_admin", password=admin_pw)

    app = create_app(settings, session_factory=sf)
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 204
        assert client.get("/v1/auth/me").status_code == 401
        assert client.get("/v1/stores").status_code == 401
        assert client.get("/v1/stores/S001/daily-list").status_code == 401

        login_res = client.post(
            "/v1/auth/login",
            json={"username": "root_admin", "password": admin_pw},
            headers=CSRF_HEADERS,
        )
        assert login_res.status_code == 200

        # Admin issues an invite strictly bound to S001 and STORE_MANAGER role
        invite_res = client.post(
            "/v1/auth/invites",
            json={"role": "store_manager", "store_ids": ["S001"], "ttl_hours": 12},
            headers=CSRF_HEADERS,
        )
        assert invite_res.status_code == 201
        invite_code = invite_res.json()["invite_code"]

        client.post("/v1/auth/logout", headers=CSRF_HEADERS)

    # New user signs up with invite -> strictly gets S001 only
    with TestClient(app) as mgr_client:
        mgr_pw = "StoreMgr!Password#88"
        signup_res = mgr_client.post(
            "/v1/auth/signup",
            json={"username": "mgr_s1", "password": mgr_pw, "invite_code": invite_code},
            headers=CSRF_HEADERS,
        )
        assert signup_res.status_code == 201
        assert signup_res.json()["role"] == "store_manager"
        assert signup_res.json()["store_ids"] == ["S001"]

        # Re-using the single-use invite fails
        reuse_res = mgr_client.post(
            "/v1/auth/signup",
            json={"username": "mgr_s2", "password": mgr_pw, "invite_code": invite_code},
            headers=CSRF_HEADERS,
        )
        assert reuse_res.status_code == 400

        assert (
            mgr_client.post(
                "/v1/auth/login",
                json={"username": "mgr_s1", "password": mgr_pw},
                headers=CSRF_HEADERS,
            ).status_code
            == 200
        )

        # Store manager sees ONLY S001 and cannot hit S002 or admin routes
        stores = mgr_client.get("/v1/stores").json()["stores"]
        assert [s["store_id"] for s in stores] == ["S001"]
        assert mgr_client.get("/v1/stores/S001/daily-list").status_code == 200
        assert mgr_client.get("/v1/stores/S002/daily-list").status_code == 403
        assert (
            mgr_client.post(
                "/v1/auth/invites",
                json={"role": "admin", "store_ids": ["S001", "S002"]},
                headers=CSRF_HEADERS,
            ).status_code
            == 403
        )


def test_csrf_rejection_and_security_headers(tmp_path: Path) -> None:
    """Missing custom header / bad Origin blocks POST; CSP has no unsafe-inline script-src."""
    settings, sf = _make_settings(tmp_path / "csrf.db", cookie_secure=True)
    app = create_app(settings, session_factory=sf)

    # Register an extra test route without adding it to ROUTE_POLICIES -> deny-by-default blocks
    @app.get("/v1/unlisted-debug")
    async def unlisted_debug() -> dict[str, str]:
        return {"leak": "no"}

    with TestClient(app) as client:
        health = client.get("/healthz")
        assert health.status_code == 204
        csp = health.headers["Content-Security-Policy"]
        assert "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
        assert "frame-ancestors 'none'" in csp
        assert health.headers["X-Content-Type-Options"] == "nosniff"
        assert health.headers["X-Frame-Options"] == "DENY"
        assert "Strict-Transport-Security" in health.headers
        assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"

        # Deny-by-default blocks unregistered route policy
        assert client.get("/v1/unlisted-debug").status_code == 403

        # Missing CSRF header or wrong Origin rejected with 403
        no_header = client.post(
            "/v1/auth/access-requests",
            json={"username": "bob", "note": "hi"},
            headers={"Origin": "http://localhost:3000"},
        )
        assert no_header.status_code == 403

        bad_origin = client.post(
            "/v1/auth/access-requests",
            json={"username": "bob", "note": "hi"},
            headers={"Origin": "https://evil.example", "X-Requested-With": "XMLHttpRequest"},
        )
        assert bad_origin.status_code == 403

        missing_origin = client.post(
            "/v1/auth/access-requests",
            json={"username": "bob", "note": "hi"},
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert missing_origin.status_code == 403

    assert DenyByDefaultPolicyMiddleware is not None


def test_bruteforce_lockout_rate_limit_and_uniform_errors(tmp_path: Path) -> None:
    """Failed logins lock out uniformly without leaking account existence."""
    settings, sf = _make_settings(tmp_path / "lockout.db")
    _create_admin(sf, username="real_admin", password="RealAdmin!Pass#2026")
    app = create_app(settings, session_factory=sf)

    # Give rate_limiter plenty of headroom so lockout triggers deterministically first
    app.state.rate_limiter = InMemoryRateLimiter({"login": (50, 60)})
    app.state.lockout_tracker = LoginLockoutTracker(
        max_failures=3,
        base_lockout_seconds=30,
    )

    with TestClient(app) as client:
        for _ in range(3):
            r_missing = client.post(
                "/v1/auth/login",
                json={"username": "no_such_user", "password": "wrongPassword123!"},
                headers=CSRF_HEADERS,
            )
            assert r_missing.status_code == 401
            assert r_missing.json() == {"detail": "Invalid credentials."}

        r_missing_locked = client.post(
            "/v1/auth/login",
            json={"username": "no_such_user", "password": "wrongPassword123!"},
            headers=CSRF_HEADERS,
        )
        assert r_missing_locked.status_code == 429

        for _ in range(3):
            r_real = client.post(
                "/v1/auth/login",
                json={"username": "real_admin", "password": "wrongPassword123!"},
                headers=CSRF_HEADERS,
            )
            assert r_real.status_code == 401
            assert r_real.json() == {"detail": "Invalid credentials."}

        r_real_locked = client.post(
            "/v1/auth/login",
            json={"username": "real_admin", "password": "RealAdmin!Pass#2026"},
            headers=CSRF_HEADERS,
        )
        assert r_real_locked.status_code == 429
        assert "Retry-After" in r_real_locked.headers


def test_session_fixation_idle_absolute_and_reset_revocation(tmp_path: Path) -> None:
    """Sessions rotate on login, hash cookies, expire on idle/absolute, and revoke on reset."""
    settings, sf = _make_settings(tmp_path / "sessions.db")
    _seed_stores(sf)
    pw1 = "InitialStrong!Pass#99"
    pw2 = "RotatedStrong!Pass#77"
    _create_admin(sf, username="sec_admin", password=pw1)

    app = create_app(settings, session_factory=sf)
    auth_repo = SQLAlchemyAuthRepository(sf)
    admin_user = auth_repo.get_user_by_username("sec_admin")
    assert admin_user is not None

    with TestClient(app) as client:
        # Attacker plants a pre-existing session cookie (fixation attempt)
        fixed_token = "attacker-fixed-token"
        client.cookies.set(SESSION_COOKIE_NAME, fixed_token, domain="testserver.local")
        res = client.post(
            "/v1/auth/login",
            json={"username": "sec_admin", "password": pw1},
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 200
        cookie_val = res.cookies.get(SESSION_COOKIE_NAME)
        assert cookie_val is not None and cookie_val != fixed_token

        # DB stores SHA-256 hash only, never raw cookie
        assert auth_repo.get_session_by_hash(cookie_val) is None
        assert auth_repo.get_session_by_hash(hash_token(cookie_val)) is not None

        # Issue and confirm password reset -> revokes existing session cookie!
        rst_issue = client.post(
            "/v1/auth/password-reset/issue",
            json={"username": "sec_admin", "ttl_hours": 2},
            headers=CSRF_HEADERS,
        )
        assert rst_issue.status_code == 201
        reset_token = rst_issue.json()["reset_token"]

        with TestClient(app) as reset_client:
            confirm = reset_client.post(
                "/v1/auth/password-reset/confirm",
                json={"token": reset_token, "new_password": pw2},
                headers=CSRF_HEADERS,
            )
            assert confirm.status_code == 204
            # Reuse of reset token fails
            assert (
                reset_client.post(
                    "/v1/auth/password-reset/confirm",
                    json={"token": reset_token, "new_password": pw2},
                    headers=CSRF_HEADERS,
                ).status_code
                == 400
            )

        # Old admin session was revoked by password reset
        client.cookies.clear()
        client.cookies.set(SESSION_COOKIE_NAME, cookie_val, domain="testserver.local")
        assert client.get("/v1/auth/me").status_code == 401

    # Idle & absolute expiry unit check using SessionManager clock injection
    t0 = datetime(2026, 9, 1, 10, 0, tzinfo=UTC)
    mgr = SessionManager(idle_minutes=30, absolute_hours=2)
    raw = "opaque-unit-session-" + uuid.uuid4().hex
    from app.domain.models import SessionRecord

    auth_repo.create_session(
        SessionRecord(
            session_hash=hash_token(raw),
            user_id=admin_user.user_id,
            expires_at=t0 + timedelta(hours=2),
            idle_expires_at=t0 + timedelta(minutes=30),
            revoked_at=None,
            source=SourceKind.REAL,
            created_at=t0,
        )
    )
    assert mgr.validate_session(auth_repo, raw_token=raw, now=t0 + timedelta(minutes=45)) is None

    raw2 = "opaque-abs-session-" + uuid.uuid4().hex
    auth_repo.create_session(
        SessionRecord(
            session_hash=hash_token(raw2),
            user_id=admin_user.user_id,
            expires_at=t0 + timedelta(hours=2),
            idle_expires_at=t0 + timedelta(minutes=30),
            revoked_at=None,
            source=SourceKind.REAL,
            created_at=t0,
        )
    )
    for step_min in (20, 40, 60, 80, 100):
        assert (
            mgr.validate_session(auth_repo, raw_token=raw2, now=t0 + timedelta(minutes=step_min))
            is not None
        )
    assert (
        mgr.validate_session(auth_repo, raw_token=raw2, now=t0 + timedelta(hours=2, seconds=1))
        is None
    )


def test_access_request_pending_until_admin_approval_and_extra_fields_forbidden(
    tmp_path: Path,
) -> None:
    """Self-chosen role/stores are rejected; access requests grant nothing until approved."""
    settings, sf = _make_settings(tmp_path / "req.db")
    _seed_stores(sf)
    admin_pw = "Admin!Approval#2026"
    _create_admin(sf, username="approver", password=admin_pw)
    app = create_app(settings, session_factory=sf)
    auth_repo = SQLAlchemyAuthRepository(sf)

    with TestClient(app) as anon:
        # Attempt to escalate via extra fields in signup & access-requests fails validation (422)
        assert (
            anon.post(
                "/v1/auth/signup",
                json={
                    "username": "mallory",
                    "password": "Mallory!Password#99",
                    "invite_code": "fake-code-123456",
                    "role": "admin",
                },
                headers=CSRF_HEADERS,
            ).status_code
            == 422
        )
        assert (
            anon.post(
                "/v1/auth/access-requests",
                json={"username": "pending_user", "note": "please", "role": "admin"},
                headers=CSRF_HEADERS,
            ).status_code
            == 422
        )

        req_res = anon.post(
            "/v1/auth/access-requests",
            json={"username": "pending_user", "note": "Store Two night shift"},
            headers=CSRF_HEADERS,
        )
        assert req_res.status_code == 201
        req_id = req_res.json()["request_id"]
        assert req_res.json()["status"] == "pending"
        # No user exists and no stores granted before approval
        assert auth_repo.get_user_by_username("pending_user") is None

    with TestClient(app) as admin_client:
        assert (
            admin_client.post(
                "/v1/auth/login",
                json={"username": "approver", "password": admin_pw},
                headers=CSRF_HEADERS,
            ).status_code
            == 200
        )
        approve_res = admin_client.post(
            f"/v1/auth/access-requests/{req_id}/approve",
            json={"role": "store_manager", "store_ids": ["S002"]},
            headers=CSRF_HEADERS,
        )
        assert approve_res.status_code == 200
        body = approve_res.json()
        assert body["status"] == "approved"
        assert body["store_ids"] == ["S002"]
        reset_tok = body["reset_token"]

    with TestClient(app) as new_user_client:
        user_pw = "PendingApproved!Pass#99"
        assert (
            new_user_client.post(
                "/v1/auth/password-reset/confirm",
                json={"token": reset_tok, "new_password": user_pw},
                headers=CSRF_HEADERS,
            ).status_code
            == 204
        )
        assert (
            new_user_client.post(
                "/v1/auth/login",
                json={"username": "pending_user", "password": user_pw},
                headers=CSRF_HEADERS,
            ).status_code
            == 200
        )
        assert [s["store_id"] for s in new_user_client.get("/v1/stores").json()["stores"]] == [
            "S002"
        ]
        assert new_user_client.get("/v1/stores/S001/daily-list").status_code == 403


def test_audit_tamper_detected_by_verifier_and_cli(tmp_path: Path) -> None:
    """Modifying any audit_log row breaks the hash chain and fails `cli.verify_audit`."""
    db_path = tmp_path / "audit.db"
    settings, sf = _make_settings(db_path)
    _seed_stores(sf)
    _create_admin(sf, username="audit_admin", password="AuditAdmin!Pass#2026")
    db_url = settings.database_url

    assert verify_audit_main(["--database-url", db_url]) == 0

    with sf() as db:
        db.execute(text("UPDATE audit_log SET action = 'tampered.action' WHERE seq = 1"))
        db.commit()

    check = verify_audit_chain(SQLAlchemyAuditRepository(sf))
    assert check.is_valid is False
    assert check.broken_seq == 1
    assert verify_audit_main(["--database-url", db_url]) == 1


def test_request_body_size_limit_and_no_secret_leak_in_logs(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Oversized requests return 413 and logs/audit never contain raw secrets."""
    settings, sf = _make_settings(tmp_path / "leak.db", max_body_bytes=2048)
    _seed_stores(sf)
    admin_pw = "UniqueAdminSecret#Pass42"
    mgr_pw = "UniqueMgrSecret#Pass84"
    _create_admin(sf, username="log_admin", password=admin_pw)

    app = create_app(settings, session_factory=sf)
    caplog.set_level(logging.DEBUG)

    with TestClient(app) as client:
        oversized = client.post(
            "/v1/auth/access-requests",
            json={"username": "biguser", "note": "x" * 4096},
            headers=CSRF_HEADERS,
        )
        assert oversized.status_code == 413

        assert (
            client.post(
                "/v1/auth/login",
                json={"username": "log_admin", "password": admin_pw},
                headers=CSRF_HEADERS,
            ).status_code
            == 200
        )
        inv = client.post(
            "/v1/auth/invites",
            json={"role": "store_manager", "store_ids": ["S001"]},
            headers=CSRF_HEADERS,
        )
        invite_code = inv.json()["invite_code"]
        cookie_val = client.cookies.get(SESSION_COOKIE_NAME) or ""

        client.post(
            "/v1/auth/signup",
            json={"username": "log_mgr", "password": mgr_pw, "invite_code": invite_code},
            headers=CSRF_HEADERS,
        )

    combined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    audit_dump = str([e.details for e in SQLAlchemyAuditRepository(sf).list_entries(limit=100)])
    for secret in (
        admin_pw,
        mgr_pw,
        invite_code,
        cookie_val,
        settings.session_secret.get_secret_value(),
    ):
        assert secret and secret not in combined_logs
        assert secret not in audit_dump
