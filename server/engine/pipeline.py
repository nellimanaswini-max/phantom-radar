"""Pure causal detection pipeline combining demand, HMM filter, features, typology, reasons."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

import numpy as np
from numpy.typing import NDArray

from engine.causes import evaluate_cause_hypotheses
from engine.config import EngineConfig
from engine.demand import (
    ChainSignals,
    StoreDemandEstimate,
    detect_closed_store_days,
    estimate_store_demand,
)
from engine.features import (
    StoreFeatureContext,
    build_store_feature_context,
    extract_candidate_features,
)
from engine.filter import (
    FilterDayState,
    FilterReplayResult,
    init_filter_state,
    step_filter_day,
)
from engine.learned import (
    HolidayEntry,
    LearnedModelBundle,
    SkuMetaFeatures,
    StoreLearnedContext,
    StoreMetaFeatures,
    build_day_candidate_features,
    precompute_store_learned_context,
    score_batch_with_learned_bundle,
)
from engine.onset import estimate_onset_interval
from engine.optimise import (
    OptimiseCandidate,
    estimate_p_delisted,
    is_delisted_decoy_signature,
    rank_candidates,
)
from engine.reasons import build_reason
from engine.typology import classify_candidate, to_official_predicted_type


def _empty_evidence() -> dict[str, Any]:
    return {}


def _empty_hypotheses() -> list[dict[str, Any]]:
    return []


@dataclass(frozen=True)
class EngineCandidate:
    """Single ranked alert emitted by the pure detection pipeline."""

    store_id: str
    sku_id: str
    candidate_date: date
    rank: int
    score: float
    candidate_type: str
    scope_flag: str
    reason: str
    silent_days: int
    expected_daily: float
    expected_lost_units: float
    last_on_hand: float
    predicted_type: str = ""
    evidence: dict[str, Any] = field(default_factory=_empty_evidence)
    is_hypothesis: bool = False
    is_decoy: bool = False
    onset_earliest: date | None = None
    onset_most_likely: date | None = None
    onset_latest: date | None = None
    expected_lost_since_onset: float | None = None
    cause_hypotheses: list[dict[str, Any]] = field(default_factory=_empty_hypotheses)


@dataclass(frozen=True)
class StorePipelineResult:
    """Full pipeline outputs for one store across all dates."""

    candidates: list[EngineCandidate]
    final_state: FilterDayState
    demand_estimate: StoreDemandEstimate
    replay: FilterReplayResult
    decoys_in_top_20_total: int = 0
    decoys_demoted_total: int = 0


def _resolve_sku_margins(
    sku_ids: Sequence[str],
    sku_margins: Sequence[float | None] | Mapping[str, float | None] | None,
) -> tuple[float | None, ...] | None:
    if sku_margins is None:
        return None
    if isinstance(sku_margins, Mapping):
        out_m: list[float | None] = []
        for s in sku_ids:
            mv = sku_margins.get(s)
            out_m.append(float(mv) if mv is not None else None)
        return tuple(out_m)
    if len(sku_margins) != len(sku_ids):
        raise ValueError("sku_margins length must match sku_ids length.")
    return tuple(float(v) if v is not None else None for v in sku_margins)


def _prepare_candidate_payload(
    *,
    k: int,
    is_primary: bool,
    state_before_day: FilterDayState,
    posteriors: NDArray[np.float64],
    unclipped_lo: NDArray[np.float64],
    silent: NDArray[np.int64],
    last_oh: NDArray[np.float64],
    expected_demand: NDArray[np.float64],
    abstain: NDArray[np.bool_],
    lost_arr: NDArray[np.float64],
    feature_context: StoreFeatureContext | None,
    day_idx: int,
    margin_val: float | None,
    cfg: EngineConfig,
) -> tuple[OptimiseCandidate, dict[str, Any], dict[str, str], Any, float, float, float]:
    sku_id = state_before_day.sku_ids[k]
    sil = int(silent[k])
    raw_exp = expected_demand[k]
    exp_daily = (
        float(raw_exp) if np.isfinite(raw_exp) else float(state_before_day.last_expected_demand[k])
    )
    oh_val = float(last_oh[k])
    lost_val = float(lost_arr[k]) if np.isfinite(lost_arr[k]) else 0.0
    p_ws = min(1.0, max(0.0, float(posteriors[k])))
    lo_val = float(unclipped_lo[k])
    lost_rounded = round(lost_val, 2)
    exp_rounded = round(exp_daily, 3)
    oh_rounded = round(oh_val, 2)

    ev_dict: dict[str, Any]
    disabled_feats: dict[str, str]
    category_val: str | None
    if feature_context is not None:
        feat_res = extract_candidate_features(
            ctx=feature_context,
            sku_idx=k,
            day_idx=day_idx,
            silent_days=sil,
            expected_daily=exp_daily,
            expected_lost_units=lost_val,
            last_on_hand=oh_val,
            posterior_phantom=round(p_ws, 4),
            abstain=bool(abstain[k]),
        )
        ev_dict = dict(feat_res.values)
        disabled_feats = dict(feat_res.disabled_features)
        category_val = feature_context.sku_categories[k]
    else:
        ev_dict = {
            "days_silent_recorded": sil,
            "expected_daily": exp_rounded,
            "expected_lost_units": lost_rounded,
            "last_on_hand": oh_rounded,
            "posterior_phantom": round(p_ws, 4),
            "abstain": bool(abstain[k]),
        }
        disabled_feats = {}
        category_val = None

    ev_dict["silent_days"] = sil
    decision = classify_candidate(ev_dict, config=cfg)
    pred_type = to_official_predicted_type(decision.candidate_type)

    frozen_days_val = ev_dict.get("frozen_days")
    if not isinstance(frozen_days_val, int):
        frozen_days_val = int(state_before_day.get_frozen_days()[k])
    rep_gap_val = ev_dict.get("replenishment_gap")
    if not isinstance(rep_gap_val, int):
        rep_gap_val = int(state_before_day.get_replenish_gap()[k])
    peer_ratio_val = ev_dict.get("peer_store_sales_ratio")
    peer_ratio_f = float(peer_ratio_val) if isinstance(peer_ratio_val, (int, float)) else None
    is_decoy_sig = is_delisted_decoy_signature(
        silent_days=sil,
        frozen_days=frozen_days_val,
        replenishment_gap=rep_gap_val,
        last_on_hand=oh_val,
        peer_store_sales_ratio=peer_ratio_f,
        config=cfg,
    )
    p_del = estimate_p_delisted(
        silent_days=sil,
        predicted_type=pred_type,
        is_delisted_decoy=is_decoy_sig,
        peer_store_sales_ratio=peer_ratio_f,
        config=cfg,
    )
    opt_cand = OptimiseCandidate(
        sku_id=sku_id,
        p_wrong_shelf=p_ws,
        unclipped_log_odds=lo_val,
        p_delisted=p_del,
        expected_lost_units=lost_val,
        silent_days=sil,
        is_delisted_decoy=is_decoy_sig,
        predicted_type=pred_type,
        has_stock=(np.isfinite(oh_val) and oh_val > 0.0),
        is_primary=is_primary,
        unit_margin=margin_val,
        category=category_val,
    )
    return (
        opt_cand,
        ev_dict,
        disabled_feats,
        decision,
        exp_rounded,
        lost_rounded,
        oh_rounded,
    )


def select_morning_candidates(
    *,
    store_id: str,
    target_date: date,
    state_before_day: FilterDayState,
    expected_demand: NDArray[np.float64],
    abstain: NDArray[np.bool_],
    expected_lost_units: NDArray[np.float64] | None = None,
    feature_context: StoreFeatureContext | None = None,
    day_idx: int = 0,
    sku_margins: Sequence[float | None] | None = None,
    suppressed_skus: AbstractSet[str] | None = None,
    systemic_skus: AbstractSet[str] | None = None,
    config: EngineConfig | None = None,
    official_slot_fill: bool | None = None,
) -> list[EngineCandidate]:
    """Select at most `config.max_per_store_day` alerts using strictly `< target_date` state."""
    cfg = config if config is not None else EngineConfig()
    slot_fill = cfg.official_slot_fill if official_slot_fill is None else official_slot_fill

    posteriors = state_before_day.posteriors(cfg)
    unclipped_lo = state_before_day.get_unclipped_log_odds()
    silent = state_before_day.silent_days
    last_oh = state_before_day.last_on_hand
    stock_ok = (
        np.isfinite(last_oh) & (last_oh > 0.0) & np.isfinite(posteriors) & np.isfinite(unclipped_lo)
    )

    primary_mask = (
        (~abstain)
        & np.isfinite(expected_demand)
        & (expected_demand >= cfg.min_expected_daily_rate)
        & (silent >= cfg.min_silent_days)
        & (posteriors >= cfg.filter_min_score_threshold)
        & stock_ok
    )
    primary_idxs = np.flatnonzero(primary_mask)
    if expected_lost_units is not None:
        lost_arr = expected_lost_units
    else:
        has_pre = (silent > 0) & (state_before_day.get_pre_run_count() >= cfg.min_history_days)
        cum_dem = state_before_day.get_cum_demand_lost()
        fallback_lost = np.where(
            np.isfinite(expected_demand), expected_demand, 0.0
        ) * silent.astype(np.float64)
        dem_lost = np.where(cum_dem > 0.0, cum_dem, fallback_lost)
        lost_arr = np.where(
            has_pre,
            state_before_day.get_pre_run_rate() * silent.astype(np.float64),
            dem_lost,
        )

    opt_inputs: list[OptimiseCandidate] = []
    payload_by_sku: dict[
        str, tuple[OptimiseCandidate, dict[str, Any], dict[str, str], Any, float, float, float]
    ] = {}
    non_decoy_primaries = 0

    for k in primary_idxs.tolist():
        margin_v = sku_margins[k] if sku_margins is not None else None
        payload = _prepare_candidate_payload(
            k=k,
            is_primary=True,
            state_before_day=state_before_day,
            posteriors=posteriors,
            unclipped_lo=unclipped_lo,
            silent=silent,
            last_oh=last_oh,
            expected_demand=expected_demand,
            abstain=abstain,
            lost_arr=lost_arr,
            feature_context=feature_context,
            day_idx=day_idx,
            margin_val=margin_v,
            cfg=cfg,
        )
        opt_cand = payload[0]
        if not (opt_cand.is_delisted_decoy or opt_cand.predicted_type == "delisted"):
            non_decoy_primaries += 1
        opt_inputs.append(opt_cand)
        payload_by_sku[opt_cand.sku_id] = payload

    if slot_fill and non_decoy_primaries < cfg.max_per_store_day:
        fallback_idxs = np.flatnonzero(stock_ok & (~primary_mask))
        hist_end = day_idx - 1
        req_flat = max(cfg.delist_flat_min_days, cfg.delist_run_days - 1)
        has_chain = feature_context is not None and feature_context.has_chain_signals
        fallback_pre: list[tuple[int, int, float, float, float, str, int]] = []
        for k in fallback_idxs.tolist():
            sil_k = int(silent[k])
            vec_decoy = 0
            if (
                not has_chain
                and sil_k >= cfg.delist_run_days
                and feature_context is not None
                and hist_end >= 0
                and feature_context.frozen_run_hist is not None
                and feature_context.replenish_gap_hist is not None
            ):
                f_days = int(feature_context.frozen_run_hist[k, hist_end])
                r_gap = int(feature_context.replenish_gap_hist[k, hist_end])
                if f_days >= req_flat and r_gap >= max(0, sil_k - 1):
                    vec_decoy = 1
            abs_flag = 1 if bool(abstain[k]) else 0
            lo_k = float(unclipped_lo[k])
            lost_k = float(lost_arr[k]) if np.isfinite(lost_arr[k]) else 0.0
            ev_est = float(posteriors[k]) * (1.0 + lost_k)
            exp_val = float(expected_demand[k]) if np.isfinite(expected_demand[k]) else 0.0
            sku_val = state_before_day.sku_ids[k]
            fallback_pre.append((vec_decoy, abs_flag, ev_est, lo_k, exp_val, sku_val, k))
        fallback_pre.sort(
            key=lambda item: (item[0], item[1], -item[2], -item[3], -item[4], item[5])
        )
        keep_limit = max(
            cfg.max_per_store_day * 2,
            (cfg.max_per_store_day - non_decoy_primaries) * 3,
        )
        for _vd, _af, _ee, _lo, _ev, _sid, k in fallback_pre[:keep_limit]:
            margin_v = sku_margins[k] if sku_margins is not None else None
            payload = _prepare_candidate_payload(
                k=k,
                is_primary=False,
                state_before_day=state_before_day,
                posteriors=posteriors,
                unclipped_lo=unclipped_lo,
                silent=silent,
                last_oh=last_oh,
                expected_demand=expected_demand,
                abstain=abstain,
                lost_arr=lost_arr,
                feature_context=feature_context,
                day_idx=day_idx,
                margin_val=margin_v,
                cfg=cfg,
            )
            opt_inputs.append(payload[0])
            payload_by_sku[payload[0].sku_id] = payload

    if not opt_inputs:
        return []

    opt_result = rank_candidates(
        opt_inputs,
        objective=cfg.optimise_objective,
        max_items=cfg.max_per_store_day,
        suppressed_skus=suppressed_skus,
        systemic_skus=systemic_skus,
        config=cfg,
    )

    out: list[EngineCandidate] = []
    for choice in opt_result.choices:
        opt_cand, ev_dict, disabled_feats, decision, exp_rounded, lost_rounded, oh_rounded = (
            payload_by_sku[choice.sku_id]
        )
        pred_type = opt_cand.predicted_type
        score_val = min(1.0, max(0.0, round(float(choice.score), 4)))
        ev_dict["rank"] = choice.rank
        ev_dict["trigger_evidence"] = dict(decision.trigger_evidence)
        ev_dict["rule_id"] = decision.rule_id
        ev_dict["is_hypothesis"] = decision.is_hypothesis
        ev_dict["predicted_type"] = pred_type
        ev_dict["unclipped_log_odds"] = (
            round(float(opt_cand.unclipped_log_odds), 4)
            if opt_cand.unclipped_log_odds is not None
            else None
        )
        ev_dict["expected_hit_value"] = round(float(choice.expected_hit_value), 6)
        ev_dict["p_delisted"] = round(float(opt_cand.p_delisted), 4)
        ev_dict["is_delisted_decoy"] = bool(opt_cand.is_delisted_decoy)
        ev_dict["is_decoy_demoted"] = bool(choice.is_decoy_demoted)
        ev_dict["objective_used"] = choice.objective_used
        ev_dict["decoys_in_top_20"] = opt_result.decoys_in_top_k
        ev_dict["decoys_demoted_total"] = opt_result.decoys_demoted_total
        if disabled_feats:
            ev_dict["disabled_features"] = disabled_feats

        reason = build_reason(decision.candidate_type, ev_dict, config=cfg)
        out.append(
            EngineCandidate(
                store_id=store_id,
                sku_id=opt_cand.sku_id,
                candidate_date=target_date,
                rank=choice.rank,
                score=score_val,
                candidate_type=decision.candidate_type,
                scope_flag="store_local",
                reason=reason,
                silent_days=opt_cand.silent_days,
                expected_daily=exp_rounded,
                expected_lost_units=lost_rounded,
                last_on_hand=oh_rounded,
                predicted_type=pred_type,
                evidence=ev_dict,
                is_hypothesis=decision.is_hypothesis,
                is_decoy=choice.is_decoy_demoted,
            )
        )
    return out


def run_store_pipeline(
    *,
    store_id: str,
    dates: Sequence[date],
    sku_ids: Sequence[str],
    units_sold: NDArray[np.float64],
    on_hand: NDArray[np.float64],
    recorded: NDArray[np.bool_],
    on_promo: NDArray[np.bool_] | None = None,
    store_format: str = "standard",
    chain_signals: ChainSignals | None = None,
    sku_categories: Sequence[str | None] | Mapping[str, str | None] | None = None,
    sku_margins: Sequence[float | None] | Mapping[str, float | None] | None = None,
    config: EngineConfig | None = None,
    initial_state: FilterDayState | None = None,
    log_disabled_features: bool = True,
    official_slot_fill: bool | None = None,
    emit_dates: frozenset[date] | None = None,
    suppressed_skus_by_date: Mapping[date, AbstractSet[str]] | None = None,
    systemic_skus_by_date: Mapping[date, AbstractSet[str]] | None = None,
    learned_bundle: LearnedModelBundle | None = None,
    sku_meta_map: Mapping[str, SkuMetaFeatures] | None = None,
    store_meta: StoreMetaFeatures | None = None,
    holidays: Sequence[HolidayEntry] = (),
    deliveries_visible: bool | None = None,
) -> StorePipelineResult:
    """Run causal demand estimation, HMM filter, L4 features, L7 typology, and template reasons."""
    cfg = config if config is not None else EngineConfig()
    slot_fill = cfg.official_slot_fill if official_slot_fill is None else official_slot_fill
    date_list = list(dates)
    sku_list = list(sku_ids)
    sku_index_by_id = {sid: idx for idx, sid in enumerate(sku_list)}
    resolved_margins = _resolve_sku_margins(sku_list, sku_margins)
    n_skus = len(sku_list)
    n_days = len(date_list)
    promo_mat = on_promo if on_promo is not None else np.zeros((n_skus, n_days), dtype=bool)

    demand_est = estimate_store_demand(
        dates=date_list,
        sku_ids=sku_list,
        store_format=store_format,
        units_sold=units_sold,
        on_hand=on_hand,
        on_promo=promo_mat,
        recorded=recorded,
        chain_signals=chain_signals,
        config=cfg,
    )

    feat_ctx = build_store_feature_context(
        dates=date_list,
        sku_ids=sku_list,
        units_sold=units_sold,
        on_hand=on_hand,
        recorded=recorded,
        on_promo=on_promo,
        chain_signals=chain_signals,
        sku_categories=sku_categories,
        config=cfg,
        log_disabled=log_disabled_features,
    )

    closed_days = detect_closed_store_days(
        units_sold=units_sold,
        recorded=recorded,
        min_skus=cfg.closed_day_min_skus,
    )

    state = (
        initial_state.copy()
        if initial_state is not None
        else init_filter_state(sku_list, config=cfg)
    )
    post_hist = np.zeros((n_skus, n_days), dtype=np.float64)
    silent_hist = np.zeros((n_skus, n_days), dtype=np.int64)
    elig_hist = np.zeros((n_skus, n_days), dtype=bool)
    candidates: list[EngineCandidate] = []
    decoys_in_top_20_total = 0
    decoys_demoted_total = 0

    use_learned = cfg.ranker == "learned" and learned_bundle is not None
    learned_ctx: StoreLearnedContext | None = (
        precompute_store_learned_context(
            dates=date_list,
            sku_ids=sku_list,
            units_sold=units_sold,
            on_hand=on_hand,
            recorded=recorded,
            on_promo=on_promo,
            sku_meta_map=sku_meta_map,
            store_meta=store_meta,
            config=cfg,
        )
        if use_learned
        else None
    )

    if n_skus > 0 and n_days > 0:
        for d_idx, target_date in enumerate(date_list):
            should_emit = emit_dates is None or target_date in emit_dates
            if should_emit and (slot_fill or np.any(state.silent_days >= cfg.min_silent_days)):
                if use_learned and learned_bundle is not None and learned_ctx is not None:
                    batch = build_day_candidate_features(
                        store_id=store_id,
                        target_date=target_date,
                        day_idx=d_idx,
                        state_before_day=state,
                        demand_estimate=demand_est,
                        feature_context=feat_ctx,
                        learned_context=learned_ctx,
                        holidays=holidays,
                        on_promo_target_day=promo_mat[:, d_idx],
                        systemic_skus=(
                            systemic_skus_by_date.get(target_date)
                            if systemic_skus_by_date is not None
                            else None
                        ),
                        config=cfg,
                    )
                    choices = score_batch_with_learned_bundle(
                        batch,
                        learned_bundle,
                        max_items=cfg.max_per_store_day,
                        config=cfg,
                    )
                    day_cands: list[EngineCandidate] = []
                    for ch in choices:
                        oi = ch.orig_idx
                        ev = dict(batch.evidence_dicts[oi])
                        ev["rank"] = ch.rank
                        ev["confidence_label"] = "estimated hit chance (calibrated on dev stores)"
                        ev["learned_raw_margin"] = round(ch.raw_margin, 4)
                        ev["learned_type_probs"] = [round(v, 4) for v in ch.type_probs]
                        ev["predicted_type"] = ch.predicted_type
                        reason = build_reason(batch.rule_candidate_types[oi], ev, config=cfg)
                        day_cands.append(
                            EngineCandidate(
                                store_id=store_id,
                                sku_id=ch.sku_id,
                                candidate_date=target_date,
                                rank=ch.rank,
                                score=min(1.0, max(0.0, round(ch.calibrated_prob, 4))),
                                candidate_type=batch.rule_candidate_types[oi],
                                scope_flag="store_local",
                                reason=reason,
                                silent_days=batch.silent_days[oi],
                                expected_daily=round(batch.expected_dailies[oi], 3),
                                expected_lost_units=round(batch.expected_lost_units[oi], 2),
                                last_on_hand=round(batch.last_on_hands[oi], 2),
                                predicted_type=ch.predicted_type,
                                evidence=ev,
                                is_hypothesis=batch.rule_is_hypotheses[oi],
                                is_decoy=(ch.predicted_type == "delisted"),
                            )
                        )
                    decoys_in_top_20_total += sum(1 for c in day_cands if c.is_decoy)
                else:
                    day_cands = select_morning_candidates(
                        store_id=store_id,
                        target_date=target_date,
                        state_before_day=state,
                        expected_demand=demand_est.expected_demand[:, d_idx],
                        abstain=demand_est.abstain[:, d_idx],
                        expected_lost_units=None,
                        feature_context=feat_ctx,
                        day_idx=d_idx,
                        sku_margins=resolved_margins,
                        suppressed_skus=(
                            suppressed_skus_by_date.get(target_date)
                            if suppressed_skus_by_date is not None
                            else None
                        ),
                        systemic_skus=(
                            systemic_skus_by_date.get(target_date)
                            if systemic_skus_by_date is not None
                            else None
                        ),
                        config=cfg,
                        official_slot_fill=slot_fill,
                    )
                    if day_cands:
                        decoys_in_top_20_total += int(
                            day_cands[0].evidence.get("decoys_in_top_20", 0)
                        )
                        decoys_demoted_total += int(
                            day_cands[0].evidence.get("decoys_demoted_total", 0)
                        )
                enriched_day_cands: list[EngineCandidate] = []
                for dc in day_cands:
                    k_idx = sku_index_by_id.get(dc.sku_id)
                    if k_idx is None:
                        enriched_day_cands.append(dc)
                        continue
                    onset_est = estimate_onset_interval(
                        dates=date_list,
                        day_idx=d_idx,
                        post_hist_row=post_hist[k_idx],
                        silent_hist_row=silent_hist[k_idx],
                        units_sold_row=units_sold[k_idx],
                        recorded_row=recorded[k_idx],
                        expected_demand_row=demand_est.expected_demand[k_idx],
                        closed_days=closed_days,
                        config=cfg,
                    )
                    causes_res = evaluate_cause_hypotheses(
                        day_idx=d_idx,
                        sku_idx=k_idx,
                        onset_idx=onset_est.onset_idx_most_likely,
                        silent_days=dc.silent_days,
                        expected_lost_units=(
                            onset_est.expected_lost_since_onset
                            if onset_est.expected_lost_since_onset > 0.0
                            else dc.expected_lost_units
                        ),
                        last_on_hand=dc.last_on_hand,
                        units_sold_row=units_sold[k_idx],
                        on_hand_row=on_hand[k_idx],
                        recorded_row=recorded[k_idx],
                        feature_context=feat_ctx,
                        evidence_values=dc.evidence,
                        deliveries_visible=deliveries_visible,
                        config=cfg,
                    )
                    hyps_list = [h.to_dict() for h in causes_res.hypotheses]
                    ev_upd = dict(dc.evidence)
                    ev_upd["onset_earliest"] = (
                        onset_est.onset_earliest.isoformat()
                        if onset_est.onset_earliest is not None
                        else None
                    )
                    ev_upd["onset_most_likely"] = (
                        onset_est.onset_most_likely.isoformat()
                        if onset_est.onset_most_likely is not None
                        else None
                    )
                    ev_upd["onset_latest"] = (
                        onset_est.onset_latest.isoformat()
                        if onset_est.onset_latest is not None
                        else None
                    )
                    ev_upd["onset_expected_lost_units"] = onset_est.expected_lost_since_onset
                    ev_upd["onset_interval_mass"] = onset_est.interval_mass
                    ev_upd["cause_hypotheses"] = hyps_list
                    if causes_res.disabled_causes:
                        ev_upd["disabled_causes"] = dict(causes_res.disabled_causes)
                    enriched_day_cands.append(
                        replace(
                            dc,
                            evidence=ev_upd,
                            onset_earliest=onset_est.onset_earliest,
                            onset_most_likely=onset_est.onset_most_likely,
                            onset_latest=onset_est.onset_latest,
                            expected_lost_since_onset=onset_est.expected_lost_since_onset,
                            cause_hypotheses=hyps_list,
                        )
                    )
                candidates.extend(enriched_day_cands)

            step = step_filter_day(
                state,
                current_date=target_date,
                units_sold=units_sold[:, d_idx],
                on_hand=on_hand[:, d_idx],
                recorded=recorded[:, d_idx],
                expected_demand=demand_est.expected_demand[:, d_idx],
                dispersion=demand_est.dispersion[:, d_idx],
                abstain=demand_est.abstain[:, d_idx],
                config=cfg,
                is_closed_store_day=bool(closed_days[d_idx]),
            )
            state = step.state
            post_hist[:, d_idx] = step.posterior_phantom
            silent_hist[:, d_idx] = step.silent_days
            elig_hist[:, d_idx] = step.eligible

    replay = FilterReplayResult(
        dates=tuple(date_list),
        sku_ids=tuple(sku_list),
        posterior_phantom=post_hist,
        silent_days=silent_hist,
        eligible=elig_hist,
        final_state=state,
    )
    return StorePipelineResult(
        candidates=candidates,
        final_state=state,
        demand_estimate=demand_est,
        replay=replay,
        decoys_in_top_20_total=decoys_in_top_20_total,
        decoys_demoted_total=decoys_demoted_total,
    )


def run_store_incremental_step(
    *,
    store_id: str,
    state_before_day: FilterDayState,
    target_date: date,
    units_sold: NDArray[np.float64],
    on_hand: NDArray[np.float64],
    recorded: NDArray[np.bool_],
    expected_demand: NDArray[np.float64],
    dispersion: NDArray[np.float64],
    abstain: NDArray[np.bool_],
    config: EngineConfig | None = None,
    official_slot_fill: bool | None = None,
) -> tuple[list[EngineCandidate], FilterDayState]:
    """Emit morning alerts for `target_date` from `state_before_day`, then absorb `target_date`."""
    cfg = config if config is not None else EngineConfig()
    cands = select_morning_candidates(
        store_id=store_id,
        target_date=target_date,
        state_before_day=state_before_day,
        expected_demand=expected_demand,
        abstain=abstain,
        config=cfg,
        official_slot_fill=official_slot_fill,
    )
    step = step_filter_day(
        state_before_day,
        current_date=target_date,
        units_sold=units_sold,
        on_hand=on_hand,
        recorded=recorded,
        expected_demand=expected_demand,
        dispersion=dispersion,
        abstain=abstain,
        config=cfg,
    )
    return cands, step.state
