"""CLI command to verify the SHA-256 hash chain integrity of `audit_log`."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from app.repositories.sqlite import SQLAlchemyAuditRepository, create_session_factory
from app.security.audit import verify_audit_chain
from app.settings import get_database_url


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m cli.verify_audit",
        description="Verify the append-only hash chain of the audit_log table.",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Optional SQLAlchemy database URL overriding DATABASE_URL.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Verify the entire audit log chain and return 0 on success or 1 on tampering."""
    args = _build_parser().parse_args(list(argv) if argv is not None else None)
    db_url = args.database_url or get_database_url()
    session_factory = create_session_factory(db_url)
    audit_repo = SQLAlchemyAuditRepository(session_factory)
    result = verify_audit_chain(audit_repo)
    if not result.is_valid:
        print(
            f"AUDIT VERIFICATION FAILED (checked={result.entries_checked}, "
            f"broken_seq={result.broken_seq}): {result.reason}",
            file=sys.stderr,
        )
        return 1
    print(f"Audit log verified OK ({result.entries_checked} entries checked).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
