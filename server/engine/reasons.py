"""Deterministic template-only reason formatter (no free text, <= 160 chars)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from engine.config import EngineConfig

REASON_TEMPLATES: dict[str, str] = {
    "phantom": (
        "0 sales for {silent}d with {on_hand} on hand "
        "(~{exp_daily}/d, ~{exp_lost} lost; {suspicion_pct}% score)"
    ),
    "phantom_frozen": (
        "0 sales for {silent}d with {on_hand} frozen on hand "
        "(~{exp_daily}/d, ~{exp_lost} lost; {suspicion_pct}% score)"
    ),
    "misplaced": (
        "Hypothesis (misplaced): 0 sales for {silent}d, {on_hand} on hand; sibling +{uplift_pct}%."
    ),
    "delisted_or_range": (
        "Likely delisted/range reset: 0 sales for {silent}d, {on_hand} on hand; "
        "peer ratio {peer_ratio}."
    ),
    "demand_drop_chain": (
        "Demand drop: 0 sales for {silent}d (~{exp_daily}/d); chain trend {chain_trend}."
    ),
    "demand_drop_peer": (
        "Demand drop: 0 sales for {silent}d (~{exp_daily}/d); peer ratio {peer_ratio}."
    ),
    "data_gap": (
        "Data gap: {recorded_pct}% recorded in window ({missing} missing days); "
        "cannot confirm phantom."
    ),
    "insufficient_evidence": ("Insufficient evidence: {silent}d silent, ~{exp_daily}/d expected."),
}


def _fmt_num(value: Any, *, decimals: int = 1, default: str = "n/a") -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    f = float(value)
    if not math.isfinite(f):
        return default
    return f"{f:.{decimals}f}"


def _fmt_stock(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "n/a"
    f = float(value)
    if not math.isfinite(f):
        return "n/a"
    if abs(f - round(f)) < 1e-6:
        return str(round(f))
    return f"{f:.1f}"


def _fmt_int(value: Any, *, default: str = "0") -> str:
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float) and math.isfinite(value):
        return str(int(value))
    return default


def _fmt_pct(value: Any, *, default: str = "0") -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    f = float(value)
    if not math.isfinite(f):
        return default
    return str(round(f * 100.0))


def build_reason(
    candidate_type: str,
    evidence: Mapping[str, Any],
    *,
    config: EngineConfig | None = None,
) -> str:
    """Render deterministic single-line reason (<= 160 chars) from `(candidate_type, evidence)`."""
    cfg = config if config is not None else EngineConfig()

    silent = _fmt_int(evidence.get("days_silent_recorded"))
    on_hand = _fmt_stock(evidence.get("last_on_hand"))
    exp_daily = _fmt_num(evidence.get("expected_daily"), decimals=1)
    exp_lost = _fmt_num(evidence.get("expected_lost_units"), decimals=1)
    suspicion_pct = _fmt_pct(evidence.get("posterior_phantom"))
    uplift_pct = _fmt_pct(evidence.get("sibling_substitute_uplift"))
    peer_ratio = _fmt_num(evidence.get("peer_store_sales_ratio"), decimals=2)
    chain_trend = _fmt_num(evidence.get("chain_wide_trend"), decimals=2)
    recorded_pct = _fmt_pct(evidence.get("recorded_ratio"))
    missing = _fmt_int(evidence.get("missing_days_window"))

    if candidate_type == "phantom":
        tpl_key = "phantom_frozen" if evidence.get("frozen_stock") is True else "phantom"
        raw = REASON_TEMPLATES[tpl_key].format(
            silent=silent,
            on_hand=on_hand,
            exp_daily=exp_daily,
            exp_lost=exp_lost,
            suspicion_pct=suspicion_pct,
        )
    elif candidate_type == "misplaced":
        raw = REASON_TEMPLATES["misplaced"].format(
            silent=silent,
            on_hand=on_hand,
            uplift_pct=uplift_pct,
        )
    elif candidate_type == "delisted_or_range":
        raw = REASON_TEMPLATES["delisted_or_range"].format(
            silent=silent,
            on_hand=on_hand,
            peer_ratio=peer_ratio,
        )
    elif candidate_type == "demand_drop":
        if isinstance(evidence.get("chain_wide_trend"), (int, float)) and not isinstance(
            evidence.get("chain_wide_trend"), bool
        ):
            raw = REASON_TEMPLATES["demand_drop_chain"].format(
                silent=silent,
                exp_daily=exp_daily,
                chain_trend=chain_trend,
            )
        else:
            raw = REASON_TEMPLATES["demand_drop_peer"].format(
                silent=silent,
                exp_daily=exp_daily,
                peer_ratio=peer_ratio,
            )
    elif candidate_type == "data_gap":
        raw = REASON_TEMPLATES["data_gap"].format(
            recorded_pct=recorded_pct,
            missing=missing,
        )
    elif candidate_type == "insufficient_evidence":
        raw = REASON_TEMPLATES["insufficient_evidence"].format(
            silent=silent,
            exp_daily=_fmt_num(evidence.get("expected_daily"), decimals=2),
        )
    else:
        raise ValueError(f"Unsupported candidate_type for template reason: {candidate_type!r}")

    single_line = " ".join(raw.split())
    if len(single_line) > cfg.reason_max_chars:
        return single_line[: cfg.reason_max_chars]
    return single_line
