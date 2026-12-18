"""Pure fix-closure, recovery measurement, and weekly store-health logic (Pillars P4 & P5)."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from engine.config import EngineConfig


@dataclass(frozen=True)
class ReorderPlan:
    """Reorder calculation result with explicit editable lead-time assumption."""

    expected_daily_demand: float
    lead_time_days: int
    suggested_qty: float
    assumption_note: str


@dataclass(frozen=True)
class RecoveryObservation:
    """Single confirmed fix's measured post-fix demand vs expected demand."""

    verdict_id: str
    observed_units: float
    expected_units: float
    window_days: int
    recovery_ratio: float


@dataclass(frozen=True)
class RecoverySummary:
    """Gated post-fix recovery summary (never exposes ratios below min_required_fixes)."""

    confirmed_fix_count: int
    min_required_fixes: int
    is_gated: bool
    mean_recovery_ratio: float | None
    ci_low: float | None
    ci_high: float | None
    total_observed_units: float | None
    total_expected_units: float | None
    statement: str
    is_estimate: bool = True


@dataclass(frozen=True)
class StoreHealthDigest:
    """Estimated weekly store health metrics and plain-English digest summary."""

    week_start: date
    store_id: str
    phantom_rate_estimate: float
    phantom_rate_ci_low: float
    phantom_rate_ci_high: float
    trend_delta: float
    cause_mix: dict[str, float]
    blind_spot_count: int
    checked_count: int
    confirmed_phantom_count: int
    digest_summary: str
    is_estimate: bool = True


def compute_reorder_quantity(
    *,
    expected_daily_demand: float,
    lead_time_days: int | None = None,
    config: EngineConfig | None = None,
) -> ReorderPlan:
    """Compute `expected_daily_demand * lead_time_days` using the configured assumption."""
    cfg = config if config is not None else EngineConfig()
    eff_lead = max(
        1, int(lead_time_days if lead_time_days is not None else cfg.closure_lead_time_days)
    )
    safe_rate = (
        max(0.0, float(expected_daily_demand)) if math.isfinite(expected_daily_demand) else 0.0
    )
    qty = round(safe_rate * eff_lead, 2)
    return ReorderPlan(
        expected_daily_demand=round(safe_rate, 6),
        lead_time_days=eff_lead,
        suggested_qty=qty,
        assumption_note=f"ASSUMPTION: lead_time_days={eff_lead} (editable in config).",
    )


def reset_filter_payload_for_fix(
    *,
    sku_id: str,
    state_payload: Mapping[str, Any] | None,
    reset_date: date,
    new_on_hand: float,
    expected_daily_demand: float | None = None,
    config: EngineConfig | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return `(reset_payload, previous_snapshot)` for per-SKU `filter_state` persistence."""
    cfg = config if config is not None else EngineConfig()
    eps = cfg.filter_eps
    prior = min(1.0 - eps, max(eps, cfg.filter_initial_prior))
    reset_lo = math.log(prior / (1.0 - prior))

    prev_snap = dict(state_payload) if state_payload is not None else {}
    safe_oh = float(new_on_hand) if math.isfinite(new_on_hand) else 0.0
    safe_exp = (
        float(expected_daily_demand)
        if expected_daily_demand is not None and math.isfinite(expected_daily_demand)
        else float(prev_snap.get("expected_demand", 0.0) or 0.0)
    )

    updated = dict(prev_snap)
    updated.update(
        {
            "sku_id": sku_id,
            "last_date": reset_date.isoformat(),
            "log_odds": reset_lo,
            "unclipped_log_odds": reset_lo,
            "posterior_phantom": prior,
            "silent_days": 0,
            "expected_demand": safe_exp,
            "last_on_hand": safe_oh,
            "reset_log_odds": reset_lo,
            "frozen_days": 0,
            "replenish_gap": 0,
            "cum_demand_lost": 0.0,
        }
    )
    return updated, prev_snap


def summarize_recovery(
    observations: Sequence[RecoveryObservation],
    *,
    min_required_fixes: int | None = None,
    config: EngineConfig | None = None,
) -> RecoverySummary:
    """Summarize post-fix sales recovery vs expected demand with CI and min-fix gate."""
    cfg = config if config is not None else EngineConfig()
    min_fixes = max(
        1,
        int(
            min_required_fixes if min_required_fixes is not None else cfg.closure_recovery_min_fixes
        ),
    )
    valid = [o for o in observations if math.isfinite(o.expected_units) and o.expected_units > 0.0]
    n = len(valid)
    if n < min_fixes:
        return RecoverySummary(
            confirmed_fix_count=n,
            min_required_fixes=min_fixes,
            is_gated=True,
            mean_recovery_ratio=None,
            ci_low=None,
            ci_high=None,
            total_observed_units=None,
            total_expected_units=None,
            statement=(
                f"Estimate gated: {n}/{min_fixes} confirmed fixes recorded; measured recovery "
                f"remains hidden until at least {min_fixes} confirmed fixes accumulate."
            ),
        )

    tot_obs = sum(max(0.0, float(o.observed_units)) for o in valid)
    tot_exp = sum(float(o.expected_units) for o in valid)
    ratios = [max(0.0, float(o.observed_units)) / float(o.expected_units) for o in valid]
    mean_r = tot_obs / tot_exp if tot_exp > 0.0 else 0.0
    sample_mean = sum(ratios) / n
    var = sum((r - sample_mean) ** 2 for r in ratios) / max(1, n - 1)
    se = math.sqrt(var / n) if n > 1 else 0.0
    z = max(0.0, float(cfg.closure_health_z))
    ci_lo = max(0.0, mean_r - z * se)
    ci_hi = mean_r + z * se

    return RecoverySummary(
        confirmed_fix_count=n,
        min_required_fixes=min_fixes,
        is_gated=False,
        mean_recovery_ratio=round(mean_r, 4),
        ci_low=round(ci_lo, 4),
        ci_high=round(ci_hi, 4),
        total_observed_units=round(tot_obs, 2),
        total_expected_units=round(tot_exp, 2),
        statement=(
            f"Estimated post-fix sales recovery across {n} confirmed fixes: "
            f"{mean_r:.1%} [CI {ci_lo:.1%}..{ci_hi:.1%}] of expected demand "
            f"({tot_obs:.1f}/{tot_exp:.1f} units)."
        ),
    )


def wilson_proportion_interval(
    successes: int,
    trials: int,
    *,
    z: float = 1.96,
) -> tuple[float, float, float]:
    """Return `(estimate, ci_low, ci_high)` via deterministic Wilson score interval."""
    if trials <= 0:
        return 0.0, 0.0, 1.0
    k = max(0, min(trials, int(successes)))
    n = float(trials)
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)) / denom
    return round(p, 4), round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


def compute_weekly_store_health(
    *,
    week_start: date,
    store_id: str,
    total_checked: int,
    confirmed_phantom: int,
    prior_week_rate: float | None,
    cause_counts: Mapping[str, int],
    blind_spot_count: int,
    config: EngineConfig | None = None,
) -> StoreHealthDigest:
    """Estimate weekly store phantom rate with Wilson CI, trend delta, and cause mix."""
    cfg = config if config is not None else EngineConfig()
    rate_est, ci_lo, ci_hi = wilson_proportion_interval(
        confirmed_phantom,
        total_checked,
        z=cfg.closure_health_z,
    )
    trend = round(rate_est - float(prior_week_rate), 4) if prior_week_rate is not None else 0.0

    total_causes = sum(max(0, int(v)) for v in cause_counts.values())
    cause_mix: dict[str, float] = {}
    if total_causes > 0:
        for key in sorted(cause_counts):
            cnt = max(0, int(cause_counts[key]))
            if cnt > 0:
                cause_mix[key] = round(cnt / total_causes, 4)

    summary = (
        f"Estimated store {store_id} health ({week_start.isoformat()}): "
        f"phantom rate {rate_est:.1%} [95% CI {ci_lo:.1%}..{ci_hi:.1%}] "
        f"from {confirmed_phantom}/{total_checked} checks "
        f"(trend {trend:+.1%}), {blind_spot_count} blind spots."
    )
    return StoreHealthDigest(
        week_start=week_start,
        store_id=store_id,
        phantom_rate_estimate=rate_est,
        phantom_rate_ci_low=ci_lo,
        phantom_rate_ci_high=ci_hi,
        trend_delta=trend,
        cause_mix=cause_mix,
        blind_spot_count=max(0, int(blind_spot_count)),
        checked_count=max(0, int(total_checked)),
        confirmed_phantom_count=max(0, int(confirmed_phantom)),
        digest_summary=summary,
        is_estimate=True,
    )
