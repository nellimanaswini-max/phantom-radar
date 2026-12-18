"""Readiness and liveness service helpers."""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from app.repositories.sqlite import SQLAlchemySystemMetadataRepository


def check_database_readiness(session_factory: sessionmaker[Session] | None) -> bool:
    """Return True if the configured database session factory responds to `SELECT 1`."""
    if session_factory is None:
        return False
    try:
        return SQLAlchemySystemMetadataRepository(session_factory).check_connection()
    except Exception:
        return False
