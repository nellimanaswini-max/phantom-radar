"""Interactive CLI to bootstrap the initial ADMIN user (never accepts passwords via CLI/env)."""

from __future__ import annotations

import argparse
import getpass
import sys
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from app.domain.models import SourceKind, User
from app.domain.scope import Role
from app.repositories.orm import StoreORM
from app.repositories.sqlite import (
    SQLAlchemyAuditRepository,
    SQLAlchemyAuthRepository,
    create_session_factory,
)
from app.security.audit import append_audit_event
from app.security.passwords import WeakPasswordError, hash_password
from app.settings import get_database_url
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker


def create_admin_interactive(
    session_factory: sessionmaker[Session],
    *,
    prompt_fn: Callable[[str], str] = input,
    secret_fn: Callable[[str], str] = getpass.getpass,
    source: SourceKind = SourceKind.REAL,
) -> User:
    """Prompt interactively for admin username and password and create the admin account."""
    username = prompt_fn("Admin username: ").strip()
    if not username:
        raise ValueError("Admin username cannot be empty.")

    auth_repo = SQLAlchemyAuthRepository(session_factory)
    if auth_repo.get_user_by_username(username) is not None:
        raise ValueError(f"User {username!r} already exists.")

    password = secret_fn("Admin password (min 12 chars): ")
    confirm = secret_fn("Confirm admin password: ")
    if password != confirm:
        raise ValueError("Password confirmation does not match.")

    password_hash = hash_password(password, username=username)

    with session_factory() as db:
        store_ids = tuple(str(sid) for sid in db.scalars(select(StoreORM.store_id)).all())

    now = datetime.now(UTC)
    admin_user = User(
        user_id=f"usr_{uuid.uuid4().hex[:16]}",
        username=username,
        password_hash=password_hash,
        role=Role.ADMIN,
        is_active=True,
        source=source,
        created_at=now,
    )
    created = auth_repo.create_user(admin_user, store_ids)

    audit_repo = SQLAlchemyAuditRepository(session_factory)
    append_audit_event(
        audit_repo,
        actor_user_id=created.user_id,
        action="auth.admin_created",
        target_type="user",
        target_id=created.user_id,
        details={"username": created.username, "store_count": len(store_ids)},
        source=source,
        now=now,
    )
    return created


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m cli.create_admin",
        description="Interactively create an administrator account (prompts for password).",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Optional SQLAlchemy database URL overriding DATABASE_URL.",
    )
    parser.add_argument(
        "--source",
        choices=[SourceKind.REAL.value, SourceKind.SYNTHETIC.value],
        default=SourceKind.REAL.value,
        help="Data origin label for the created admin record.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for interactive admin creation."""
    args = _build_parser().parse_args(list(argv) if argv is not None else None)
    db_url = args.database_url or get_database_url()
    session_factory = create_session_factory(db_url)
    try:
        admin = create_admin_interactive(
            session_factory,
            source=SourceKind(args.source),
        )
    except (ValueError, WeakPasswordError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Created admin user '{admin.username}' (id={admin.user_id}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
