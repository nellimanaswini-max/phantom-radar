"""Pure causal rules for ranked phantom cause hypotheses (Pillar P2, Prompt 7B)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from engine.config import EngineConfig
from engine.features import StoreFeatureContext


@dataclass(frozen=True)
class CauseHypothesis:
    """Single ranked cause hypothesis backed solely by measured causal evidence."""

    cause: str
    rank: int
    score: float
    is_hypothesis: bool
    label: str
    evidence: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Serialize hypothesis to JSON-ready dict for persistence."""
        return {
            "cause": self.cause,
            "rank": int(self.rank),
            "score": round(float(self.score), 4),
            "is_hypothesis": bool(self.is_hypothesis),
            "label": self.label,
            "evidence": dict(self.evidence),
        }


@dataclass(frozen=True)
class CauseEvaluationResult:
    """Ranked cause hypotheses plus explicitly disabled causes (never findings)."""

    hypotheses: tuple[CauseHypothesis, ...]
    disabled_causes: dict[str, str]


def _window_sum(cum_vec: NDArray[Any], start: int, end: int) -> float:
    if end < start or end < 0:
        return 0.0
    hi = float(cum_vec[end])
    lo = float(cum_vec[start - 1]) if start > 0 else 0.0
    return max(0.0, hi - lo)


def evaluate_cause_hypotheses(
    *,
    day_idx: int,
    sku_idx: int,
    onset_idx: int | None,
    silent_days: int,
    expected_lost_units: float,
    last_on_hand: float,
    units_sold_row: NDArray[np.float64] | None,
    on_hand_row: NDArray[np.float64] | None,
    recorded_row: NDArray[np.bool_] | None,
    feature_context: StoreFeatureContext | None = None,
    evidence_values: dict[str, Any] | None = None,
    deliveries_visible: bool | None = None,
    config: EngineConfig | None = None,
) -> CauseEvaluationResult:
    """Rank plausible cause hypotheses using strictly `< day_idx` measured evidence."""
    cfg = config if config is not None else EngineConfig()
    hist_end = day_idx - 1
    ev = evidence_values or {}
    disabled: dict[str, str] = {}
    candidates: list[tuple[str, float, str, dict[str, Any]]] = []

    has_stock_series = (
        on_hand_row is not None
        and recorded_row is not None
        and hist_end >= 0
        and bool(np.any(recorded_row[:day_idx] & np.isfinite(on_hand_row[:day_idx])))
    )
    can_see_deliveries = (
        deliveries_visible if deliveries_visible is not None else has_stock_series
    ) and has_stock_series

    anchor_idx = (
        onset_idx
        if onset_idx is not None and 0 <= onset_idx <= hist_end
        else max(0, hist_end - max(0, silent_days - 1))
    )

    # 1. receiving_or_putaway: stock increase shortly before onset with no matching sales.
    if (
        not can_see_deliveries
        or on_hand_row is None
        or recorded_row is None
        or units_sold_row is None
    ):
        disabled["receiving_or_putaway"] = (
            "deliveries/stock-increase feed not visible in input data"
        )
    else:
        win_lo = max(1, anchor_idx - max(1, int(cfg.cause_receiving_lookback_days)))
        win_hi = min(hist_end, anchor_idx + max(0, int(cfg.cause_receiving_lookahead_days)))
        best_jump = 0.0
        best_jump_idx = -1
        for t in range(win_lo, win_hi + 1):
            if not (bool(recorded_row[t]) and np.isfinite(on_hand_row[t])):
                continue
            prev_val: float | None = None
            for p in range(t - 1, -1, -1):
                if bool(recorded_row[p]) and np.isfinite(on_hand_row[p]):
                    prev_val = float(on_hand_row[p])
                    break
            if prev_val is None:
                continue
            delta = float(on_hand_row[t]) - prev_val
            if delta > best_jump:
                best_jump = delta
                best_jump_idx = t

        if best_jump_idx >= 0 and best_jump > 0.0:
            sales_after = 0.0
            for t in range(best_jump_idx, hist_end + 1):
                if bool(recorded_row[t]) and np.isfinite(units_sold_row[t]):
                    sales_after += max(0.0, float(units_sold_row[t]))
            sales_ratio = sales_after / max(1e-6, best_jump)
            if sales_ratio <= cfg.cause_receiving_max_sales_ratio:
                days_before = anchor_idx - best_jump_idx
                score = min(
                    0.94,
                    0.72 + 0.14 * (1.0 - min(1.0, sales_ratio)) + 0.04 * min(2.0, best_jump / 5.0),
                )
                candidates.append(
                    (
                        "receiving_or_putaway",
                        round(score, 4),
                        "Hypothesis: booked stock increase near onset with no matching shelf sales",
                        {
                            "stock_increase_units": round(best_jump, 2),
                            "days_before_onset": int(days_before),
                            "sales_after_increase": round(sales_after, 2),
                            "sales_to_increase_ratio": round(sales_ratio, 4),
                        },
                    )
                )

    # 2. transposition_or_misshelf: sibling SKU uplift at onset (disabled if no category field).
    if feature_context is None or not feature_context.has_category_column:
        disabled["transposition_or_misshelf"] = "missing category field in SKU metadata"
    elif hist_end < 0:
        disabled["transposition_or_misshelf"] = "no pre-target history"
    else:
        cat = feature_context.sku_categories[sku_idx]
        if cat is None or cat not in feature_context.cat_cum_sales:
            disabled["transposition_or_misshelf"] = "SKU has no category assigned"
        elif feature_context.cat_sku_counts.get(cat, 0) - 1 < cfg.feature_min_sibling_skus:
            disabled["transposition_or_misshelf"] = f"no sibling SKUs in category '{cat}'"
        else:
            sib_sales_cum = (
                feature_context.cat_cum_sales[cat] - feature_context.store_obs_cum_sales[sku_idx]
            )
            sib_cnt_cum = (
                feature_context.cat_cum_count[cat] - feature_context.store_obs_cum_count[sku_idx]
            )
            base_len = max(1, int(cfg.feature_baseline_window_days))
            base_end = anchor_idx - 1
            base_start = max(0, anchor_idx - base_len)
            rec_cnt = _window_sum(sib_cnt_cum, anchor_idx, hist_end)
            rec_sales = _window_sum(sib_sales_cum, anchor_idx, hist_end)
            base_cnt = _window_sum(sib_cnt_cum, base_start, base_end)
            base_sales = _window_sum(sib_sales_cum, base_start, base_end)

            uplift_val: float | None = None
            if base_cnt > 0.0 and rec_cnt > 0.0:
                base_rate = base_sales / base_cnt
                if base_rate >= cfg.feature_min_baseline_rate:
                    rec_rate = rec_sales / rec_cnt
                    uplift_val = (rec_rate - base_rate) / base_rate
            if uplift_val is None and isinstance(ev.get("sibling_substitute_uplift"), (int, float)):
                uplift_val = float(ev["sibling_substitute_uplift"])

            if uplift_val is not None and uplift_val >= cfg.cause_transposition_min_uplift:
                score = min(0.92, 0.68 + 0.24 * min(1.0, uplift_val))
                candidates.append(
                    (
                        "transposition_or_misshelf",
                        round(score, 4),
                        "Hypothesis: sibling SKUs in the same category rose around onset",
                        {
                            "category": cat,
                            "sibling_uplift_at_onset": round(uplift_val, 4),
                            "sibling_count": int(feature_context.cat_sku_counts[cat] - 1),
                        },
                    )
                )

    # 3. record_frozen: ERP stock unchanged across silent days while demand expectation > 0.
    raw_frozen = ev.get("frozen_days")
    frozen_days = int(raw_frozen) if isinstance(raw_frozen, int) else 0
    if (
        frozen_days == 0
        and feature_context is not None
        and feature_context.frozen_run_hist is not None
    ):
        if hist_end >= 0:
            frozen_days = int(feature_context.frozen_run_hist[sku_idx, hist_end])

    if not has_stock_series:
        disabled["record_frozen"] = "on-hand inventory unavailable before target_date"
    elif (
        np.isfinite(last_on_hand)
        and last_on_hand > 0.0
        and frozen_days >= max(1, int(cfg.cause_frozen_min_days))
        and silent_days >= max(1, int(cfg.min_silent_days))
    ):
        score = min(0.78, 0.52 + 0.03 * min(8, frozen_days))
        candidates.append(
            (
                "record_frozen",
                round(score, 4),
                "Hypothesis: system on-hand stayed completely unchanged through silence",
                {
                    "frozen_days": int(frozen_days),
                    "silent_days": int(silent_days),
                    "last_on_hand": round(float(last_on_hand), 2),
                },
            )
        )

    # 4. unexplained_loss_or_damage: fallback physical shrinkage/damage hypothesis.
    if (
        silent_days >= max(1, int(cfg.min_silent_days))
        and expected_lost_units >= cfg.cause_min_expected_lost
    ):
        has_specific = any(
            c[0] in ("receiving_or_putaway", "transposition_or_misshelf", "record_frozen")
            for c in candidates
        )
        base_score = 0.30 if has_specific else 0.58
        score = min(0.82, base_score + 0.03 * min(6.0, float(expected_lost_units)))
        candidates.append(
            (
                "unexplained_loss_or_damage",
                round(score, 4),
                "Hypothesis: unexplained stock loss, theft, or unrecorded damage",
                {
                    "silent_days": int(silent_days),
                    "expected_lost_units": round(float(expected_lost_units), 2),
                    "last_on_hand": round(float(last_on_hand), 2)
                    if np.isfinite(last_on_hand)
                    else None,
                },
            )
        )

    candidates.sort(key=lambda item: (-item[1], item[0]))
    hypotheses = tuple(
        CauseHypothesis(
            cause=cause_name,
            rank=idx + 1,
            score=score_val,
            is_hypothesis=True,
            label=label,
            evidence=ev_payload,
        )
        for idx, (cause_name, score_val, label, ev_payload) in enumerate(candidates)
    )
    return CauseEvaluationResult(hypotheses=hypotheses, disabled_causes=disabled)
