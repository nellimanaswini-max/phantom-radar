"""Pure L8 ranking optimiser, decoy control, and tie-breaking for top-20 lists."""

from __future__ import annotations

import math
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from engine.config import EngineConfig


@dataclass(frozen=True)
class ObjectiveSpec:
    """Metadata describing a registered L8 ranking objective."""

    name: str
    description: str
    uses_margins: bool


OBJECTIVE_REGISTRY: dict[str, ObjectiveSpec] = {
    "benchmark": ObjectiveSpec(
        name="benchmark",
        description=(
            "Maximises expected hit value P(wrong shelf) * (1 - P(delisted)) "
            "using unclipped continuous log-odds evidence with fixed tie-breaks."
        ),
        uses_margins=False,
    ),
    "business": ObjectiveSpec(
        name="business",
        description=(
            "Maximises expected margin per verification minute "
            "E[hit] * unit_margin / check_minutes with optional category diversity cap."
        ),
        uses_margins=True,
    ),
}


@dataclass(frozen=True)
class OptimiseCandidate:
    """Input candidate payload consumed by `rank_candidates`."""

    sku_id: str
    p_wrong_shelf: float
    unclipped_log_odds: float | None = None
    p_delisted: float = 0.0
    expected_lost_units: float = 0.0
    silent_days: int = 0
    is_delisted_decoy: bool = False
    predicted_type: str = ""
    has_stock: bool = True
    is_primary: bool = True
    unit_margin: float | None = None
    category: str | None = None


@dataclass(frozen=True)
class OptimisedChoice:
    """Single ranked output returned by `rank_candidates`."""

    sku_id: str
    rank: int
    score: float
    expected_hit_value: float
    continuous_score: float
    is_decoy_demoted: bool
    objective_used: str


@dataclass(frozen=True)
class OptimiseResult:
    """Complete ranked top-K list plus decoy accounting diagnostics."""

    choices: list[OptimisedChoice]
    decoys_in_top_k: int
    decoys_demoted_total: int
    objective_used: str


def _softplus(x: float) -> float:
    """Numerically stable log(1 + exp(x)) > 0, strictly increasing for all real x."""
    if not math.isfinite(x):
        return 0.0
    if x > 30.0:
        return x + math.log1p(math.exp(-x))
    if x < -30.0:
        return math.exp(x)
    return math.log1p(math.exp(x))


def _safe_logit(prob: float, eps: float) -> float:
    p = min(1.0 - eps, max(eps, prob))
    return math.log(p / (1.0 - p))


def is_delisted_decoy_signature(
    *,
    silent_days: int,
    frozen_days: int | None,
    replenishment_gap: int | None,
    last_on_hand: float,
    peer_store_sales_ratio: float | None = None,
    config: EngineConfig | None = None,
) -> bool:
    """Return True when causal history matches the delisted decoy signature.

    Signature (Prompt 8 T3):
    1. Continuous silence at least `delist_run_days`.
    2. Positive stock on hand (`last_on_hand > 0`).
    3. Flat on-hand across the silent run (no recent stock movement).
    4. Zero on-hand increases across the silent run.
    5. When multi-store `peer_store_sales_ratio` is observed, peers must also show
       demand collapse (`<= delist_peer_max_ratio`) so store-local long phantoms
       are not mistaken for chain-wide delists.
    """
    cfg = config if config is not None else EngineConfig()
    if silent_days < cfg.delist_run_days:
        return False
    if not math.isfinite(last_on_hand) or last_on_hand <= 0.0:
        return False
    if frozen_days is None:
        return False
    req_flat = max(cfg.delist_flat_min_days, cfg.delist_run_days - 1)
    if frozen_days < req_flat:
        return False
    if replenishment_gap is None or replenishment_gap < max(0, silent_days - 1):
        return False
    if peer_store_sales_ratio is not None and math.isfinite(peer_store_sales_ratio):
        return peer_store_sales_ratio <= cfg.delist_peer_max_ratio
    return True


def estimate_p_delisted(
    *,
    silent_days: int,
    predicted_type: str,
    is_delisted_decoy: bool,
    peer_store_sales_ratio: float | None = None,
    config: EngineConfig | None = None,
) -> float:
    """Estimate causal P(delisted) in [0.0, 1.0] without using any truth labels."""
    cfg = config if config is not None else EngineConfig()
    if cfg.decoy_policy == "demote" and (is_delisted_decoy or predicted_type == "delisted"):
        return 1.0
    if (
        peer_store_sales_ratio is not None
        and math.isfinite(peer_store_sales_ratio)
        and silent_days >= cfg.typology_delisted_min_silent_days
        and cfg.delist_soft_peer_ratio > 0.0
        and peer_store_sales_ratio < cfg.delist_soft_peer_ratio
    ):
        frac = (cfg.delist_soft_peer_ratio - peer_store_sales_ratio) / cfg.delist_soft_peer_ratio
        return min(cfg.delist_soft_max_penalty, max(0.0, frac * cfg.delist_soft_max_penalty))
    return 0.0


def rank_candidates(
    candidates: Sequence[OptimiseCandidate],
    *,
    objective: str | None = None,
    max_items: int | None = None,
    category_cap: int | None = None,
    suppressed_skus: AbstractSet[str] | None = None,
    systemic_skus: AbstractSet[str] | None = None,
    config: EngineConfig | None = None,
) -> OptimiseResult:
    """Rank eligible candidates into a strictly ordered, budget-capped list.

    - Never returns more than `max_items` (defaults to `config.max_per_store_day`, 20).
    - Places delisted decoys (`decoy_policy == 'demote'` and either decoy signature or
      `predicted_type == 'delisted'`) strictly behind all non-delisted candidates.
    - When `config.repeat_policy == 'product'`, rotates out `suppressed_skus` (clean verdicts
      within `recheck_days`); `official` retains persistent shelves.
    - Uses unclipped continuous log-odds evidence to prevent 1.0000 saturation ties.
    - Fixed deterministic tie-break order: expected_lost_units desc, silent_days desc, sku_id asc.
    """
    cfg = config if config is not None else EngineConfig()
    obj_name = (objective if objective is not None else cfg.optimise_objective).strip().lower()
    if obj_name not in OBJECTIVE_REGISTRY:
        raise ValueError(f"Unknown ranking objective: {obj_name!r}")

    limit = cfg.max_per_store_day if max_items is None else max(0, int(max_items))
    if limit == 0 or not candidates:
        return OptimiseResult(
            choices=[],
            decoys_in_top_k=0,
            decoys_demoted_total=0,
            objective_used=obj_name,
        )

    apply_suppression = cfg.repeat_policy == "product" and bool(suppressed_skus)
    apply_systemic = cfg.systemic_router_enabled and bool(systemic_skus)
    eligible = [
        c
        for c in candidates
        if c.has_stock
        and (not apply_suppression or c.sku_id not in (suppressed_skus or ()))
        and (not apply_systemic or c.sku_id not in (systemic_skus or ()))
    ]
    if not eligible:
        return OptimiseResult(
            choices=[],
            decoys_in_top_k=0,
            decoys_demoted_total=0,
            objective_used=obj_name,
        )

    is_business = obj_name == "business"
    eff_cap = (
        cfg.business_max_per_category
        if (is_business and category_cap is None)
        else (category_cap if category_cap is not None else 0)
    )
    check_mins = max(cfg.filter_eps, float(cfg.business_check_minutes))

    margins: list[float] = []
    if is_business:
        for cand in eligible:
            m = cand.unit_margin
            if m is not None and math.isfinite(m) and m > 0.0:
                margins.append(float(m))
            else:
                margins.append(cfg.optimise_default_margin_inr)
    equal_margins = (not is_business) or (len(set(margins)) <= 1)

    scored_rows: list[
        tuple[
            tuple[int, int, float, float, float, float, float, int, str],
            OptimiseCandidate,
            float,
            float,
            float,
            bool,
        ]
    ] = []
    decoys_demoted_total = 0

    for idx, cand in enumerate(eligible):
        is_decoy = (cfg.decoy_policy == "demote") and (
            cand.is_delisted_decoy or cand.predicted_type == "delisted"
        )
        if is_decoy:
            decoys_demoted_total += 1

        p_ws = (
            min(1.0, max(0.0, float(cand.p_wrong_shelf)))
            if math.isfinite(cand.p_wrong_shelf)
            else 0.0
        )
        p_del = (
            1.0
            if is_decoy
            else (
                min(1.0, max(0.0, float(cand.p_delisted)))
                if math.isfinite(cand.p_delisted)
                else 0.0
            )
        )
        expected_hit_value = p_ws * (1.0 - p_del)

        if cand.unclipped_log_odds is not None and math.isfinite(cand.unclipped_log_odds):
            eff_lo = float(cand.unclipped_log_odds)
        else:
            eff_lo = _safe_logit(p_ws, cfg.filter_eps)

        ev_strength = _softplus(eff_lo)
        lost_val = (
            max(0.0, float(cand.expected_lost_units))
            if math.isfinite(cand.expected_lost_units)
            else 0.0
        )
        silent_val = max(0, int(cand.silent_days))

        # Unclipped continuous posterior-with-evidence score: P(wrong shelf) * (1 - P(delisted))
        # scaled monotonically by expected lost units and unclipped log-odds evidence.
        evidence_mult = (
            1.0
            + cfg.optimise_lost_units_weight * lost_val
            + cfg.optimise_log_odds_weight * ev_strength
        )
        continuous_base = expected_hit_value * evidence_mult

        if equal_margins:
            rate_scale = 1.0
            margin_scale = 1.0
        else:
            m_val = margins[idx]
            margin_scale = m_val
            rate_scale = m_val / check_mins

        obj_cont = continuous_base * rate_scale
        obj_hit = expected_hit_value * rate_scale
        obj_lost = lost_val * margin_scale

        sort_key = (
            1 if is_decoy else 0,
            0 if cand.is_primary else 1,
            -obj_cont,
            -obj_hit,
            -p_ws,
            -ev_strength,
            -obj_lost,
            -silent_val,
            cand.sku_id,
        )
        scored_rows.append((sort_key, cand, expected_hit_value, obj_cont, obj_hit, is_decoy))

    scored_rows.sort(key=lambda item: item[0])

    # Apply business category diversity cap only after primary ordering, then refill
    # skipped rows if fewer than `limit` unique items satisfy the cap so slot-fill stays intact.
    if is_business and eff_cap > 0:
        selected: list[
            tuple[
                tuple[int, int, float, float, float, float, float, int, str],
                OptimiseCandidate,
                float,
                float,
                float,
                bool,
            ]
        ] = []
        deferred: list[
            tuple[
                tuple[int, int, float, float, float, float, float, int, str],
                OptimiseCandidate,
                float,
                float,
                float,
                bool,
            ]
        ] = []
        cat_counts: dict[str, int] = {}
        for row in scored_rows:
            cat = row[1].category
            if cat is not None and cat != "":
                cur = cat_counts.get(cat, 0)
                if cur >= eff_cap:
                    deferred.append(row)
                    continue
                cat_counts[cat] = cur + 1
            selected.append(row)
            if len(selected) >= limit:
                break
        if len(selected) < limit and deferred:
            need = limit - len(selected)
            selected.extend(deferred[:need])
        chosen_rows = selected[:limit]
    else:
        chosen_rows = scored_rows[:limit]

    choices: list[OptimisedChoice] = []
    decoys_in_top_k = 0
    for rank_num, row in enumerate(chosen_rows, start=1):
        _key, cand, expected_hit_val, continuous_sc, _obj_hit, is_decoy = row
        if is_decoy:
            decoys_in_top_k += 1
        choices.append(
            OptimisedChoice(
                sku_id=cand.sku_id,
                rank=rank_num,
                score=min(1.0, max(0.0, float(expected_hit_val))),
                expected_hit_value=expected_hit_val,
                continuous_score=continuous_sc,
                is_decoy_demoted=is_decoy,
                objective_used=obj_name,
            )
        )

    return OptimiseResult(
        choices=choices,
        decoys_in_top_k=decoys_in_top_k,
        decoys_demoted_total=decoys_demoted_total,
        objective_used=obj_name,
    )
