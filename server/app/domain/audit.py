"""Pure SHA-256 hash-chain computation for immutable audit entries."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

GENESIS_PREV_HASH = "0" * 64


def compute_audit_hash(
    *,
    seq: int,
    prev_hash: str,
    action: str,
    target_type: str,
    target_id: str,
    details: dict[str, Any],
    created_at: datetime,
) -> str:
    """Compute canonical SHA-256 hash binding sequence, prev_hash, payload, and timestamp."""
    ts_norm = (
        created_at.astimezone(UTC)
        if created_at.tzinfo is not None
        else created_at.replace(tzinfo=UTC)
    )
    body = json.dumps(
        {
            "seq": seq,
            "prev_hash": prev_hash,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details,
            "created_at": ts_norm.isoformat(),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()
