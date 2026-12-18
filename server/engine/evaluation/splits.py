"""Time folds, format-stratified store folds, holdout guard, and cluster bootstrap CIs."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from engine.config import EngineConfig

logger = logging.getLogger(__name__)


class HoldoutGuardError(ValueError):
    """Raised whenever tuning/parameter selection touches the reserved holdout window."""


@dataclass(frozen=True)
class TimeFold:
    """One rolling-origin weekly time fold strictly causal (`train_end < eval_start`)."""

    fold_id: int
    train_end: date
    eval_start: date
    eval_end: date
    is_holdout: bool


@dataclass(frozen=True)
class StoreFold:
    """One format-stratified store-grouped cross-validation split (`train ∩ eval == ∅`)."""

    fold_id: int
    train_stores: tuple[str, ...]
    eval_stores: tuple[str, ...]
    eval_format_counts: dict[str, int]


@dataclass(frozen=True)
class BootstrapCI:
    """Two-stage cluster bootstrap summary (resample stores, then store-days)."""

    mean: float
    ci_low: float
    ci_high: float
    se: float
    n_reps: int
    n_stores: int
    n_store_days: int


class HoldoutAccessTracker:
    """Guards the reserved dev holdout (`2026-08-13..2026-09-02`) and tracks read count."""

    def __init__(self, config: EngineConfig | None = None) -> None:
        cfg = config if config is not None else EngineConfig()
        self.holdout_start = date.fromisoformat(cfg.backtest_holdout_start)
        self.holdout_end = date.fromisoformat(cfg.backtest_holdout_end)
        self.read_count: int = 0
        self.warnings_emitted: list[str] = []

    def overlaps_holdout(self, dates: Sequence[date]) -> bool:
        """Return True if any date falls inside `[holdout_start, holdout_end]`."""
        return any(self.holdout_start <= d <= self.holdout_end for d in dates)

    def check_access(
        self,
        dates: Sequence[date],
        *,
        for_tuning: bool,
        purpose: str = "evaluation",
    ) -> bool:
        """Refuse tuning on holdout; emit explicit warning + increment counter on eval read."""
        if not self.overlaps_holdout(dates):
            return False
        if for_tuning:
            raise HoldoutGuardError(
                f"Holdout window {self.holdout_start}..{self.holdout_end} cannot be used "
                f"for tuning ({purpose})."
            )
        self.read_count += 1
        msg = (
            f"WARNING: Reading reserved holdout window "
            f"{self.holdout_start.isoformat()}..{self.holdout_end.isoformat()} "
            f"for {purpose} (read #{self.read_count}; tuning prohibited)."
        )
        logger.warning(msg)
        print(msg, flush=True)
        self.warnings_emitted.append(msg)
        return True


def build_rolling_weekly_folds(
    *,
    dev_start: date,
    dev_end: date,
    config: EngineConfig | None = None,
    include_holdout: bool = False,
) -> list[TimeFold]:
    """Build weekly rolling-origin folds with `train_end = eval_start - 1 day`."""
    cfg = config if config is not None else EngineConfig()
    holdout_start = date.fromisoformat(cfg.backtest_holdout_start)
    holdout_end = date.fromisoformat(cfg.backtest_holdout_end)
    step_days = max(1, cfg.backtest_fold_days)

    folds: list[TimeFold] = []
    cur = dev_start
    fold_idx = 1
    while cur <= dev_end:
        f_end = min(dev_end, cur + timedelta(days=step_days - 1))
        is_holdout = not (f_end < holdout_start or cur > holdout_end)
        if is_holdout and not include_holdout:
            cur = f_end + timedelta(days=1)
            continue
        # Ensure tuning folds stop cleanly before holdout_start if boundary crosses
        if not include_holdout and f_end >= holdout_start:
            f_end = holdout_start - timedelta(days=1)
            if f_end < cur:
                break
        folds.append(
            TimeFold(
                fold_id=fold_idx,
                train_end=cur - timedelta(days=1),
                eval_start=cur,
                eval_end=f_end,
                is_holdout=is_holdout,
            )
        )
        fold_idx += 1
        cur = f_end + timedelta(days=1)
    return folds


def build_stratified_store_folds(
    store_formats: Mapping[str, str],
    *,
    n_folds: int | None = None,
    config: EngineConfig | None = None,
) -> list[StoreFold]:
    """Build deterministic format-stratified store folds (`train_stores ∩ eval_stores == ∅`)."""
    cfg = config if config is not None else EngineConfig()
    k_folds = cfg.backtest_store_folds if n_folds is None else max(2, int(n_folds))
    if not store_formats:
        return []
    k_folds = min(k_folds, len(store_formats))

    # Deterministic sort by (format, store_id) and round-robin across folds
    ordered = sorted((str(fmt), str(sid)) for sid, fmt in store_formats.items())
    buckets: list[list[tuple[str, str]]] = [[] for _ in range(k_folds)]
    for idx, pair in enumerate(ordered):
        buckets[idx % k_folds].append(pair)

    all_stores = sorted(sid for _fmt, sid in ordered)
    folds: list[StoreFold] = []
    for fold_idx, eval_pairs in enumerate(buckets):
        eval_stores = tuple(sorted(sid for _fmt, sid in eval_pairs))
        eval_set = set(eval_stores)
        train_stores = tuple(sid for sid in all_stores if sid not in eval_set)
        fmt_counts: dict[str, int] = {}
        for fmt, _sid in eval_pairs:
            fmt_counts[fmt] = fmt_counts.get(fmt, 0) + 1
        folds.append(
            StoreFold(
                fold_id=fold_idx + 1,
                train_stores=train_stores,
                eval_stores=eval_stores,
                eval_format_counts=fmt_counts,
            )
        )
    return folds


def cluster_bootstrap_ci(
    store_day_scores: Mapping[tuple[date, str], float],
    *,
    n_reps: int | None = None,
    seed: int | None = None,
    config: EngineConfig | None = None,
) -> BootstrapCI:
    """Two-stage cluster bootstrap CI: resample stores with replacement, then days within store."""
    cfg = config if config is not None else EngineConfig()
    reps = cfg.backtest_bootstrap_reps if n_reps is None else max(10, int(n_reps))
    rng_seed = cfg.backtest_bootstrap_seed if seed is None else int(seed)

    if not store_day_scores:
        return BootstrapCI(
            mean=0.0,
            ci_low=0.0,
            ci_high=0.0,
            se=0.0,
            n_reps=reps,
            n_stores=0,
            n_store_days=0,
        )

    by_store: dict[str, list[float]] = {}
    for (_d, sid), val in sorted(store_day_scores.items()):
        by_store.setdefault(sid, []).append(float(val))

    store_arrays = [np.asarray(vals, dtype=np.float64) for vals in by_store.values()]
    n_stores = len(store_arrays)
    all_vals = np.concatenate(store_arrays)
    observed_mean = float(all_vals.mean())
    n_total_sd = len(all_vals)

    if n_stores == 1 and len(store_arrays[0]) <= 1:
        return BootstrapCI(
            mean=observed_mean,
            ci_low=observed_mean,
            ci_high=observed_mean,
            se=0.0,
            n_reps=reps,
            n_stores=n_stores,
            n_store_days=n_total_sd,
        )

    rng = np.random.default_rng(rng_seed)
    boot_means = np.empty(reps, dtype=np.float64)
    for r in range(reps):
        sampled_store_idxs = rng.integers(0, n_stores, size=n_stores)
        total_sum = 0.0
        total_cnt = 0
        for s_idx in sampled_store_idxs.tolist():
            arr = store_arrays[s_idx]
            day_idxs = rng.integers(0, len(arr), size=len(arr))
            total_sum += float(arr[day_idxs].sum())
            total_cnt += len(arr)
        boot_means[r] = total_sum / max(1, total_cnt)

    return BootstrapCI(
        mean=observed_mean,
        ci_low=float(np.percentile(boot_means, 2.5)),
        ci_high=float(np.percentile(boot_means, 97.5)),
        se=float(boot_means.std(ddof=1)),
        n_reps=reps,
        n_stores=n_stores,
        n_store_days=n_total_sd,
    )
