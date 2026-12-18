"""Append-only SHA-256 hash-chained audit writer and integrity verifier."""

from __future__ import annotations

import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.domain.audit import GENESIS_PREV_HASH, compute_audit_hash
from app.domain.models import AuditEntry, SourceKind
from app.repositories.base import AuditRepository


@dataclass(frozen=True)
class AuditVerificationResult:
    """Result of verifying the full `audit_log` hash chain."""

    is_valid: bool
    entries_checked: int
    broken_seq: int | None
    reason: str | None


def append_audit_event(
    audit_repo: AuditRepository,
    *,
    actor_user_id: str | None,
    action: str,
    target_type: str,
    target_id: str,
    details: dict[str, Any],
    source: SourceKind = SourceKind.SYNTHETIC,
    now: datetime | None = None,
) -> AuditEntry:
    """Append a single hash-chained entry to the append-only audit log."""
    ts = now if now is not None else datetime.now(UTC)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    latest = audit_repo.get_latest_entry()
    seq = 1 if latest is None else latest.seq + 1
    prev_hash = GENESIS_PREV_HASH if latest is None else latest.entry_hash
    entry_hash = compute_audit_hash(
        seq=seq,
        prev_hash=prev_hash,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=details,
        created_at=ts,
    )
    return audit_repo.append_entry(
        AuditEntry(
            audit_id=f"aud_{uuid.uuid4().hex[:16]}",
            seq=seq,
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
            source=source,
            created_at=ts,
        )
    )


def verify_audit_chain(audit_repo: AuditRepository) -> AuditVerificationResult:
    """Verify monotonic sequence numbers, prev_hash linkage, and SHA-256 hashes."""
    entries = audit_repo.list_entries(limit=1_000_000)
    expected_prev = GENESIS_PREV_HASH
    for idx, entry in enumerate(entries, start=1):
        if entry.seq != idx:
            return AuditVerificationResult(
                is_valid=False,
                entries_checked=idx - 1,
                broken_seq=entry.seq,
                reason=f"Non-contiguous audit seq: expected {idx}, got {entry.seq}.",
            )
        if not hmac.compare_digest(entry.prev_hash, expected_prev):
            return AuditVerificationResult(
                is_valid=False,
                entries_checked=idx - 1,
                broken_seq=entry.seq,
                reason=f"Broken prev_hash link at seq={entry.seq}.",
            )
        recomputed = compute_audit_hash(
            seq=entry.seq,
            prev_hash=entry.prev_hash,
            action=entry.action,
            target_type=entry.target_type,
            target_id=entry.target_id,
            details=entry.details,
            created_at=entry.created_at,
        )
        if not hmac.compare_digest(entry.entry_hash, recomputed):
            return AuditVerificationResult(
                is_valid=False,
                entries_checked=idx - 1,
                broken_seq=entry.seq,
                reason=f"Tampered audit entry hash mismatch at seq={entry.seq}.",
            )
        expected_prev = entry.entry_hash

    return AuditVerificationResult(
        is_valid=True,
        entries_checked=len(entries),
        broken_seq=None,
        reason=None,
    )
