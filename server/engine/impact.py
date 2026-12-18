"""Pure, assumption-tagged rupee-impact calculator for Phantom Radar (Prompt 10).

Every metric is explicitly tagged as ``DATA`` (measured from the R1 dev pack and
backtest/CV validation) or ``ASSUMPTION`` (operational/economic parameter with
stated uncertainty bands). Zero file I/O, zero clocks, deterministic seeds.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

import numpy as np

from engine.config import EngineConfig

InputTag = Literal["DATA", "ASSUMPTION"]


@dataclass(frozen=True)
class TaggedInput:
    """Single input parameter with explicit DATA vs ASSUMPTION provenance."""

    name: str
    label: str
    value: float
    unit: str
    tag: InputTag
    source: str
    low_band: float | None = None
    high_band: float | None = None
    notes: str = ""


@dataclass(frozen=True)
class ImpactDataInputs:
    """Measured inputs strictly derived from dev pack labels, masters, and backtest/CV.

    All fields represent empirical observations (tag = ``DATA``) and are never
    varied inside the assumption-only Monte-Carlo simulation.
    """

    positive_episode_starts_per_store_year: float
    usual_daily_units: float
    unit_margin_inr: float
    days_without_detection: float
    days_to_first_flag: float
    precision_at_20: float
    flags_per_caught_episode: float
    dev_labelled_stores: int = 13
    total_chain_stores: int = 25
    dev_window_days: int = 91
    positive_episode_starts_raw: int = 0
    annualisation_factor: float = 365.0 / 91.0
    unweighted_caught_margin_inr: float = 0.0
    catalog_mean_margin_inr: float = 0.0
    dataset_name: str = "R1 official synthetic pack, dev labels"
    dataset_sha256: str = ""
    precision_source: str = "Out-of-sample 5-fold store-grouped CV (held-out stores >= cutoff)"

    def __post_init__(self) -> None:
        if self.positive_episode_starts_per_store_year < 0.0:
            raise ValueError("positive_episode_starts_per_store_year must be >= 0")
        if self.usual_daily_units < 0.0:
            raise ValueError("usual_daily_units must be >= 0")
        if self.unit_margin_inr < 0.0:
            raise ValueError("unit_margin_inr must be >= 0")
        if self.days_without_detection < 0.0:
            raise ValueError("days_without_detection must be >= 0")
        if self.days_to_first_flag < 0.0:
            raise ValueError("days_to_first_flag must be >= 0")
        if not (0.0 <= self.precision_at_20 <= 1.0):
            raise ValueError("precision_at_20 must lie in [0, 1]")
        if self.flags_per_caught_episode < 1.0:
            raise ValueError("flags_per_caught_episode must be >= 1.0")
        if self.dev_labelled_stores < 1 or self.total_chain_stores < 1:
            raise ValueError("store counts must be >= 1")
        if self.dev_window_days < 1:
            raise ValueError("dev_window_days must be >= 1")


@dataclass(frozen=True)
class ImpactAssumptions:
    """Explicit operational & economic ASSUMPTION inputs and their sensitivity bands."""

    checks_per_store_per_year: float
    minutes_per_check: float
    wage_per_hour_inr: float
    substitution_rate: float
    recovery_rate: float
    store_similarity_scale: float
    checks_band: tuple[float, float]
    minutes_band: tuple[float, float]
    wage_band: tuple[float, float]
    substitution_band: tuple[float, float]
    recovery_band: tuple[float, float]
    store_similarity_band: tuple[float, float]

    @classmethod
    def from_config(cls, config: EngineConfig | None = None) -> ImpactAssumptions:
        """Build default assumptions and triangular bands from `EngineConfig`."""
        cfg = config if config is not None else EngineConfig()
        return cls(
            checks_per_store_per_year=cfg.impact_checks_per_store_per_year,
            minutes_per_check=cfg.impact_minutes_per_check,
            wage_per_hour_inr=cfg.impact_wage_per_hour_inr,
            substitution_rate=cfg.impact_substitution_rate,
            recovery_rate=cfg.impact_recovery_rate,
            store_similarity_scale=cfg.impact_store_similarity_scale,
            checks_band=(cfg.impact_checks_low, cfg.impact_checks_high),
            minutes_band=(cfg.impact_minutes_low, cfg.impact_minutes_high),
            wage_band=(cfg.impact_wage_low, cfg.impact_wage_high),
            substitution_band=(cfg.impact_substitution_low, cfg.impact_substitution_high),
            recovery_band=(cfg.impact_recovery_low, cfg.impact_recovery_high),
            store_similarity_band=(
                cfg.impact_store_similarity_low,
                cfg.impact_store_similarity_high,
            ),
        )

    def __post_init__(self) -> None:
        if self.checks_per_store_per_year < 0.0:
            raise ValueError("checks_per_store_per_year must be >= 0")
        if self.minutes_per_check < 0.0 or self.wage_per_hour_inr < 0.0:
            raise ValueError("minutes_per_check and wage_per_hour_inr must be >= 0")
        if not (0.0 <= self.substitution_rate <= 1.0):
            raise ValueError("substitution_rate must lie in [0, 1]")
        if not (0.0 <= self.recovery_rate <= 1.0):
            raise ValueError("recovery_rate must lie in [0, 1]")
        if self.store_similarity_scale < 0.0:
            raise ValueError("store_similarity_scale must be >= 0")


@dataclass(frozen=True)
class ImpactScopeSummary:
    """Computed annual rupee arithmetic for a given store scope (`dev` vs `25-store chain`)."""

    scope_label: str
    n_stores: int
    uses_store_similarity_assumption: bool
    available_positive_episodes: float
    total_checks: float
    hit_flags: float
    false_or_decoy_checks: float
    episodes_caught: float
    episode_catch_share: float
    recoverable_days_per_episode: float
    daily_units_per_episode: float
    unit_margin_inr: float
    recovered_margin_inr: float
    verification_cost_inr: float
    net_recovered_inr: float
    roi_multiple: float
    cost_per_caught_episode_inr: float


@dataclass(frozen=True)
class MonteCarloSummary:
    """Monte-Carlo percentiles generated strictly over stated ASSUMPTION bands."""

    scope_label: str
    seed: int
    n_simulations: int
    net_min_inr: float
    net_p5_inr: float
    net_p25_inr: float
    net_p50_inr: float
    net_mean_inr: float
    net_p75_inr: float
    net_p95_inr: float
    net_max_inr: float
    recovered_p5_inr: float
    recovered_p50_inr: float
    recovered_p95_inr: float
    cost_p5_inr: float
    cost_p95_inr: float
    prob_positive_net: float


@dataclass(frozen=True)
class SensitivityRow:
    """One-at-a-time sensitivity sweep over a single tagged ASSUMPTION input."""

    parameter: str
    label: str
    tag: InputTag
    unit: str
    low_value: float
    base_value: float
    high_value: float
    net_at_low_inr: float
    net_at_base_inr: float
    net_at_high_inr: float
    recovered_at_low_inr: float
    recovered_at_high_inr: float
    cost_at_low_inr: float
    cost_at_high_inr: float
    swing_inr: float
    affected_outputs: str


@dataclass(frozen=True)
class ImpactReport:
    """Complete serialisable rupee-impact payload for docs (`IMPACT.md`) and web UI."""

    dataset_name: str
    dataset_sha256: str
    tagged_inputs: tuple[TaggedInput, ...]
    dev_stores_summary: ImpactScopeSummary
    chain_scaled_summary: ImpactScopeSummary
    dev_monte_carlo: MonteCarloSummary
    chain_monte_carlo: MonteCarloSummary
    sensitivity_table: tuple[SensitivityRow, ...]
    benchmark_comparison: tuple[dict[str, Any], ...]
    methodology_notes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Convert to JSON-serialisable dict with explicit ASSUMPTION/DATA labels."""
        return {
            "dataset_name": self.dataset_name,
            "dataset_sha256": self.dataset_sha256,
            "formula": {
                "recovered_margin_inr": (
                    "episodes_caught * recoverable_days * usual_daily_units "
                    "* unit_margin_inr * (1 - substitution_rate) * recovery_rate"
                ),
                "verification_cost_inr": (
                    "total_checks * (minutes_per_check / 60.0) * wage_per_hour_inr"
                ),
                "net_recovered_inr": "recovered_margin_inr - verification_cost_inr",
                "episodes_caught": (
                    "min(available_positive_episodes, "
                    "(total_checks * precision_at_20) / flags_per_caught_episode)"
                ),
                "recoverable_days": "max(0.0, days_without_detection - days_to_first_flag)",
            },
            "tagged_inputs": [asdict(item) for item in self.tagged_inputs],
            "dev_stores_summary": asdict(self.dev_stores_summary),
            "chain_scaled_summary": asdict(self.chain_scaled_summary),
            "dev_monte_carlo": asdict(self.dev_monte_carlo),
            "chain_monte_carlo": asdict(self.chain_monte_carlo),
            "sensitivity_table": [asdict(row) for row in self.sensitivity_table],
            "benchmark_comparison": list(self.benchmark_comparison),
            "methodology_notes": list(self.methodology_notes),
        }


def build_tagged_inputs_table(
    data: ImpactDataInputs,
    assumptions: ImpactAssumptions,
) -> tuple[TaggedInput, ...]:
    """Return all model inputs explicitly tagged ``DATA`` or ``ASSUMPTION``."""
    return (
        TaggedInput(
            name="positive_episode_starts_per_store_year",
            label="Positive episode starts / store / year",
            value=round(data.positive_episode_starts_per_store_year, 2),
            unit="episodes / store / year",
            tag="DATA",
            source=(
                f"dev_labels.csv ({data.positive_episode_starts_raw} phantom+misplaced starts / "
                f"{data.dev_labelled_stores} dev stores * 365 / {data.dev_window_days} days)"
            ),
        ),
        TaggedInput(
            name="usual_daily_units",
            label="Usual pre-episode daily units of caught flagged SKUs",
            value=round(data.usual_daily_units, 4),
            unit="units / day",
            tag="DATA",
            source="daily_sales_inventory.parquet (28d positive-stock mean prior to episode)",
        ),
        TaggedInput(
            name="unit_margin_inr",
            label="Covariance-clean unit margin (INR / unit)",
            value=round(data.unit_margin_inr, 2),
            unit="INR / unit",
            tag="DATA",
            source=(
                "sku_master.csv rate-weighted E[rate*margin]/E[rate] "
                f"(unweighted caught mean INR {data.unweighted_caught_margin_inr:.2f}; "
                f"800-SKU catalog mean INR {data.catalog_mean_margin_inr:.2f})"
            ),
        ),
        TaggedInput(
            name="days_without_detection",
            label="Mean episode duration without detection",
            value=round(data.days_without_detection, 2),
            unit="days",
            tag="DATA",
            source="dev_labels.csv (caught phantom+misplaced episode duration start..last)",
        ),
        TaggedInput(
            name="days_to_first_flag",
            label="Mean days to first flag with Phantom Radar",
            value=round(data.days_to_first_flag, 2),
            unit="days",
            tag="DATA",
            source="Backtest / dev predictions matched against dev_labels.csv",
        ),
        TaggedInput(
            name="precision_at_20",
            label="Model precision@20",
            value=round(data.precision_at_20, 4),
            unit="fraction (0..1)",
            tag="DATA",
            source=data.precision_source,
        ),
        TaggedInput(
            name="flags_per_caught_episode",
            label="Mean hit flags per distinct caught episode",
            value=round(data.flags_per_caught_episode, 2),
            unit="flags / episode",
            tag="DATA",
            source="Dev evaluation (under non-reactive official repeat policy)",
        ),
        TaggedInput(
            name="dev_labelled_stores",
            label="Public dev labelled store count",
            value=float(data.dev_labelled_stores),
            unit="stores",
            tag="DATA",
            source="store_master.csv (label_split = dev_labelled)",
        ),
        TaggedInput(
            name="total_chain_stores",
            label="Total chain stores",
            value=float(data.total_chain_stores),
            unit="stores",
            tag="DATA",
            source="store_master.csv (13 dev + 12 hidden-label test stores)",
        ),
        TaggedInput(
            name="checks_per_store_per_year",
            label="Physical shelf checks / store / year",
            value=round(assumptions.checks_per_store_per_year, 1),
            unit="checks / store / year",
            tag="ASSUMPTION",
            source="Operational check cadence (up to 20 slots/day * active check days)",
            low_band=assumptions.checks_band[0],
            high_band=assumptions.checks_band[1],
        ),
        TaggedInput(
            name="minutes_per_check",
            label="Associate time per shelf verification check",
            value=round(assumptions.minutes_per_check, 2),
            unit="minutes / check",
            tag="ASSUMPTION",
            source="Operational floor-walk assumption (walk, scan, verify stock)",
            low_band=assumptions.minutes_band[0],
            high_band=assumptions.minutes_band[1],
        ),
        TaggedInput(
            name="wage_per_hour_inr",
            label="Store associate loaded hourly wage",
            value=round(assumptions.wage_per_hour_inr, 2),
            unit="INR / hour",
            tag="ASSUMPTION",
            source="Assumed urban Indian retail floor wage rate",
            low_band=assumptions.wage_band[0],
            high_band=assumptions.wage_band[1],
        ),
        TaggedInput(
            name="substitution_rate",
            label="Customer substitution rate",
            value=round(assumptions.substitution_rate, 3),
            unit="fraction (0..1)",
            tag="ASSUMPTION",
            source="Share of shoppers who buy another SKU when shelf is empty",
            low_band=assumptions.substitution_band[0],
            high_band=assumptions.substitution_band[1],
        ),
        TaggedInput(
            name="recovery_rate",
            label="Verified shelf recovery rate",
            value=round(assumptions.recovery_rate, 3),
            unit="fraction (0..1)",
            tag="ASSUMPTION",
            source="Share of verified positive shelves corrected / reordered promptly",
            low_band=assumptions.recovery_band[0],
            high_band=assumptions.recovery_band[1],
        ),
        TaggedInput(
            name="store_similarity_scale",
            label="Unseen-store similarity factor (13 -> 25 scaling)",
            value=round(assumptions.store_similarity_scale, 3),
            unit="multiplier",
            tag="ASSUMPTION",
            source="Explicit assumption that the 12 test stores behave like the 13 dev stores",
            low_band=assumptions.store_similarity_band[0],
            high_band=assumptions.store_similarity_band[1],
        ),
    )


def evaluate_scope_impact(
    data: ImpactDataInputs,
    assumptions: ImpactAssumptions,
    *,
    n_stores: int,
    scope_label: str,
    apply_similarity_scale: bool,
) -> ImpactScopeSummary:
    """Compute exact annual recovered margin, check labour cost, and net benefit.

    Cost strictly charges every check, including false flags and delisted decoys.
    """
    sim_scale = assumptions.store_similarity_scale if apply_similarity_scale else 1.0
    unseen_stores = max(0, n_stores - data.dev_labelled_stores) if apply_similarity_scale else 0
    known_stores = n_stores - unseen_stores
    effective_stores_ratio = (known_stores + unseen_stores * sim_scale) / float(n_stores)
    available_eps = data.positive_episode_starts_per_store_year * (
        known_stores + unseen_stores * sim_scale
    )
    total_checks = assumptions.checks_per_store_per_year * n_stores
    hit_flags = total_checks * data.precision_at_20 * effective_stores_ratio
    false_or_decoy = max(0.0, total_checks - hit_flags)

    raw_caught = hit_flags / data.flags_per_caught_episode if total_checks > 0.0 else 0.0
    episodes_caught = min(available_eps, raw_caught)
    catch_share = (episodes_caught / available_eps) if available_eps > 0.0 else 0.0

    recoverable_days = max(0.0, data.days_without_detection - data.days_to_first_flag)
    recovered_margin = (
        episodes_caught
        * recoverable_days
        * data.usual_daily_units
        * data.unit_margin_inr
        * (1.0 - assumptions.substitution_rate)
        * assumptions.recovery_rate
    )
    verification_cost = (
        total_checks * (assumptions.minutes_per_check / 60.0) * assumptions.wage_per_hour_inr
    )
    net_recovered = recovered_margin - verification_cost
    roi = (recovered_margin / verification_cost) if verification_cost > 0.0 else 0.0
    cost_per_caught = (verification_cost / episodes_caught) if episodes_caught > 0.0 else 0.0

    return ImpactScopeSummary(
        scope_label=scope_label,
        n_stores=n_stores,
        uses_store_similarity_assumption=apply_similarity_scale,
        available_positive_episodes=round(available_eps, 2),
        total_checks=round(total_checks, 2),
        hit_flags=round(hit_flags, 2),
        false_or_decoy_checks=round(false_or_decoy, 2),
        episodes_caught=round(episodes_caught, 2),
        episode_catch_share=round(catch_share, 4),
        recoverable_days_per_episode=round(recoverable_days, 4),
        daily_units_per_episode=round(data.usual_daily_units, 4),
        unit_margin_inr=round(data.unit_margin_inr, 4),
        recovered_margin_inr=round(recovered_margin, 2),
        verification_cost_inr=round(verification_cost, 2),
        net_recovered_inr=round(net_recovered, 2),
        roi_multiple=round(roi, 3),
        cost_per_caught_episode_inr=round(cost_per_caught, 2),
    )


def _sample_triangular(
    rng: np.random.Generator,
    low: float,
    mode: float,
    high: float,
    size: int,
) -> np.ndarray:
    lo = min(low, mode, high)
    hi = max(low, mode, high)
    if hi <= lo:
        return np.full(size, lo, dtype=np.float64)
    clamped_mode = min(max(mode, lo), hi)
    return rng.triangular(lo, clamped_mode, hi, size=size)


def run_monte_carlo(
    data: ImpactDataInputs,
    assumptions: ImpactAssumptions,
    *,
    n_stores: int,
    scope_label: str,
    apply_similarity_scale: bool,
    n_simulations: int = 5000,
    seed: int = 20260903,
) -> MonteCarloSummary:
    """Run deterministic triangular Monte-Carlo strictly over ASSUMPTION bands."""
    if n_simulations < 1:
        raise ValueError("n_simulations must be >= 1")
    rng = np.random.default_rng(seed)

    checks_s = _sample_triangular(
        rng,
        assumptions.checks_band[0],
        assumptions.checks_per_store_per_year,
        assumptions.checks_band[1],
        n_simulations,
    )
    mins_s = _sample_triangular(
        rng,
        assumptions.minutes_band[0],
        assumptions.minutes_per_check,
        assumptions.minutes_band[1],
        n_simulations,
    )
    wage_s = _sample_triangular(
        rng,
        assumptions.wage_band[0],
        assumptions.wage_per_hour_inr,
        assumptions.wage_band[1],
        n_simulations,
    )
    sub_s = np.clip(
        _sample_triangular(
            rng,
            assumptions.substitution_band[0],
            assumptions.substitution_rate,
            assumptions.substitution_band[1],
            n_simulations,
        ),
        0.0,
        1.0,
    )
    rec_s = np.clip(
        _sample_triangular(
            rng,
            assumptions.recovery_band[0],
            assumptions.recovery_rate,
            assumptions.recovery_band[1],
            n_simulations,
        ),
        0.0,
        1.0,
    )
    unseen_stores = max(0, n_stores - data.dev_labelled_stores) if apply_similarity_scale else 0
    known_stores = n_stores - unseen_stores
    if apply_similarity_scale and unseen_stores > 0:
        sim_s = _sample_triangular(
            rng,
            assumptions.store_similarity_band[0],
            assumptions.store_similarity_scale,
            assumptions.store_similarity_band[1],
            n_simulations,
        )
        eff_ratio = (known_stores + unseen_stores * sim_s) / float(n_stores)
    else:
        sim_s = np.ones(n_simulations, dtype=np.float64)
        eff_ratio = np.ones(n_simulations, dtype=np.float64)

    avail_eps = data.positive_episode_starts_per_store_year * (known_stores + unseen_stores * sim_s)
    total_checks = checks_s * n_stores
    caught = np.minimum(
        avail_eps,
        (total_checks * data.precision_at_20 * eff_ratio) / data.flags_per_caught_episode,
    )
    recoverable_days = max(0.0, data.days_without_detection - data.days_to_first_flag)
    recovered = (
        caught
        * recoverable_days
        * data.usual_daily_units
        * data.unit_margin_inr
        * (1.0 - sub_s)
        * rec_s
    )
    cost = total_checks * (mins_s / 60.0) * wage_s
    net = recovered - cost

    return MonteCarloSummary(
        scope_label=scope_label,
        seed=seed,
        n_simulations=n_simulations,
        net_min_inr=round(float(np.min(net)), 2),
        net_p5_inr=round(float(np.percentile(net, 5)), 2),
        net_p25_inr=round(float(np.percentile(net, 25)), 2),
        net_p50_inr=round(float(np.percentile(net, 50)), 2),
        net_mean_inr=round(float(np.mean(net)), 2),
        net_p75_inr=round(float(np.percentile(net, 75)), 2),
        net_p95_inr=round(float(np.percentile(net, 95)), 2),
        net_max_inr=round(float(np.max(net)), 2),
        recovered_p5_inr=round(float(np.percentile(recovered, 5)), 2),
        recovered_p50_inr=round(float(np.percentile(recovered, 50)), 2),
        recovered_p95_inr=round(float(np.percentile(recovered, 95)), 2),
        cost_p5_inr=round(float(np.percentile(cost, 5)), 2),
        cost_p95_inr=round(float(np.percentile(cost, 95)), 2),
        prob_positive_net=round(float(np.mean(net > 0.0)), 4),
    )


def compute_sensitivity_table(
    data: ImpactDataInputs,
    assumptions: ImpactAssumptions,
    *,
    n_stores: int,
    apply_similarity_scale: bool,
) -> tuple[SensitivityRow, ...]:
    """Compute one-at-a-time sensitivity sweeps over each ASSUMPTION band."""
    base = evaluate_scope_impact(
        data,
        assumptions,
        n_stores=n_stores,
        scope_label=f"{n_stores}_stores",
        apply_similarity_scale=apply_similarity_scale,
    )

    def _with(field: str, val: float) -> ImpactAssumptions:
        kw = {
            "checks_per_store_per_year": assumptions.checks_per_store_per_year,
            "minutes_per_check": assumptions.minutes_per_check,
            "wage_per_hour_inr": assumptions.wage_per_hour_inr,
            "substitution_rate": assumptions.substitution_rate,
            "recovery_rate": assumptions.recovery_rate,
            "store_similarity_scale": assumptions.store_similarity_scale,
            "checks_band": assumptions.checks_band,
            "minutes_band": assumptions.minutes_band,
            "wage_band": assumptions.wage_band,
            "substitution_band": assumptions.substitution_band,
            "recovery_band": assumptions.recovery_band,
            "store_similarity_band": assumptions.store_similarity_band,
        }
        kw[field] = val
        return ImpactAssumptions(**kw)  # type: ignore[arg-type]

    specs: list[tuple[str, str, str, float, tuple[float, float], str]] = [
        (
            "recovery_rate",
            "Verified shelf recovery rate",
            "fraction",
            assumptions.recovery_rate,
            assumptions.recovery_band,
            "recovered_margin, net",
        ),
        (
            "substitution_rate",
            "Customer substitution rate",
            "fraction",
            assumptions.substitution_rate,
            assumptions.substitution_band,
            "recovered_margin, net",
        ),
        (
            "minutes_per_check",
            "Minutes per shelf check",
            "minutes",
            assumptions.minutes_per_check,
            assumptions.minutes_band,
            "verification_cost, net",
        ),
        (
            "wage_per_hour_inr",
            "Associate hourly wage",
            "INR/hr",
            assumptions.wage_per_hour_inr,
            assumptions.wage_band,
            "verification_cost, net",
        ),
        (
            "checks_per_store_per_year",
            "Checks per store per year",
            "checks/yr",
            assumptions.checks_per_store_per_year,
            assumptions.checks_band,
            "recovered_margin, verification_cost, net",
        ),
    ]
    if apply_similarity_scale:
        specs.append(
            (
                "store_similarity_scale",
                "13->25 store similarity factor",
                "multiplier",
                assumptions.store_similarity_scale,
                assumptions.store_similarity_band,
                "unseen-store recovered_margin, net",
            )
        )

    rows: list[SensitivityRow] = []
    for field, label, unit, base_val, (lo, hi), affected in specs:
        low_res = evaluate_scope_impact(
            data,
            _with(field, lo),
            n_stores=n_stores,
            scope_label=f"{n_stores}_stores",
            apply_similarity_scale=apply_similarity_scale,
        )
        high_res = evaluate_scope_impact(
            data,
            _with(field, hi),
            n_stores=n_stores,
            scope_label=f"{n_stores}_stores",
            apply_similarity_scale=apply_similarity_scale,
        )
        swing = abs(high_res.net_recovered_inr - low_res.net_recovered_inr)
        rows.append(
            SensitivityRow(
                parameter=field,
                label=label,
                tag="ASSUMPTION",
                unit=unit,
                low_value=round(lo, 4),
                base_value=round(base_val, 4),
                high_value=round(hi, 4),
                net_at_low_inr=low_res.net_recovered_inr,
                net_at_base_inr=base.net_recovered_inr,
                net_at_high_inr=high_res.net_recovered_inr,
                recovered_at_low_inr=low_res.recovered_margin_inr,
                recovered_at_high_inr=high_res.recovered_margin_inr,
                cost_at_low_inr=low_res.verification_cost_inr,
                cost_at_high_inr=high_res.verification_cost_inr,
                swing_inr=round(swing, 2),
                affected_outputs=affected,
            )
        )
    rows.sort(key=lambda r: (-r.swing_inr, r.parameter))
    return tuple(rows)


def compute_impact_report(
    data: ImpactDataInputs,
    assumptions: ImpactAssumptions | None = None,
    *,
    config: EngineConfig | None = None,
    benchmark_variants: tuple[tuple[str, float, str], ...] = (),
) -> ImpactReport:
    """Compute complete dev-measured and 25-store scaled rupee-impact report."""
    cfg = config if config is not None else EngineConfig()
    assump = assumptions if assumptions is not None else ImpactAssumptions.from_config(cfg)

    dev_summary = evaluate_scope_impact(
        data,
        assump,
        n_stores=data.dev_labelled_stores,
        scope_label=f"{data.dev_labelled_stores} dev stores (measured)",
        apply_similarity_scale=False,
    )
    chain_summary = evaluate_scope_impact(
        data,
        assump,
        n_stores=data.total_chain_stores,
        scope_label=f"{data.total_chain_stores} stores (chain-scaled, ASSUMPTION)",
        apply_similarity_scale=True,
    )
    dev_mc = run_monte_carlo(
        data,
        assump,
        n_stores=data.dev_labelled_stores,
        scope_label=dev_summary.scope_label,
        apply_similarity_scale=False,
        n_simulations=cfg.impact_mc_simulations,
        seed=cfg.impact_mc_seed,
    )
    chain_mc = run_monte_carlo(
        data,
        assump,
        n_stores=data.total_chain_stores,
        scope_label=chain_summary.scope_label,
        apply_similarity_scale=True,
        n_simulations=cfg.impact_mc_simulations,
        seed=cfg.impact_mc_seed,
    )
    sens = compute_sensitivity_table(
        data,
        assump,
        n_stores=data.total_chain_stores,
        apply_similarity_scale=True,
    )
    tagged = build_tagged_inputs_table(data, assump)

    bench_rows: list[dict[str, Any]] = []
    for name, prec, src_note in benchmark_variants:
        var_data = ImpactDataInputs(
            positive_episode_starts_per_store_year=data.positive_episode_starts_per_store_year,
            usual_daily_units=data.usual_daily_units,
            unit_margin_inr=data.unit_margin_inr,
            days_without_detection=data.days_without_detection,
            days_to_first_flag=data.days_to_first_flag,
            precision_at_20=prec,
            flags_per_caught_episode=data.flags_per_caught_episode,
            dev_labelled_stores=data.dev_labelled_stores,
            total_chain_stores=data.total_chain_stores,
            dev_window_days=data.dev_window_days,
            positive_episode_starts_raw=data.positive_episode_starts_raw,
            annualisation_factor=data.annualisation_factor,
            unweighted_caught_margin_inr=data.unweighted_caught_margin_inr,
            catalog_mean_margin_inr=data.catalog_mean_margin_inr,
            dataset_name=data.dataset_name,
            dataset_sha256=data.dataset_sha256,
            precision_source=src_note,
        )
        c_res = evaluate_scope_impact(
            var_data,
            assump,
            n_stores=data.total_chain_stores,
            scope_label=name,
            apply_similarity_scale=True,
        )
        bench_rows.append(
            {
                "name": name,
                "precision_at_20": round(prec, 4),
                "source": src_note,
                "chain_episodes_caught": c_res.episodes_caught,
                "chain_recovered_margin_inr": c_res.recovered_margin_inr,
                "chain_verification_cost_inr": c_res.verification_cost_inr,
                "chain_net_recovered_inr": c_res.net_recovered_inr,
            }
        )

    notes = (
        f"Dataset: {data.dataset_name} (synthetic data; no hidden test labels read).",
        (
            f"Annualisation: {data.positive_episode_starts_raw} positive starts in "
            f"{data.dev_window_days} days across {data.dev_labelled_stores} stores multiplied by "
            f"365 / {data.dev_window_days} = {data.annualisation_factor:.4f}x."
        ),
        (
            "Margin covariance protection: unit_margin_inr uses rate-weighted "
            "E[rate * margin] / E[rate] rather than unweighted mean(rate) * mean(margin) "
            "so high-volume/lower-margin items do not inflate estimated INR loss."
        ),
        (
            "All verification checks are charged labour cost, including false flags "
            "and delisted decoys."
        ),
        (
            "25-store chain projection scales linearly from the 13 dev_labelled stores "
            "under the stated ASSUMPTION that the 12 hidden-label stores behave similarly."
        ),
        (
            f"Monte-Carlo range ({cfg.impact_mc_simulations} draws, seed={cfg.impact_mc_seed}) "
            "perturbs ONLY ASSUMPTION inputs across their triangular bands; all DATA inputs "
            "remain fixed."
        ),
    )
    return ImpactReport(
        dataset_name=data.dataset_name,
        dataset_sha256=data.dataset_sha256,
        tagged_inputs=tagged,
        dev_stores_summary=dev_summary,
        chain_scaled_summary=chain_summary,
        dev_monte_carlo=dev_mc,
        chain_monte_carlo=chain_mc,
        sensitivity_table=sens,
        benchmark_comparison=tuple(bench_rows),
        methodology_notes=notes,
    )


def render_impact_markdown(report: ImpactReport) -> str:
    """Render `docs/IMPACT.md` with transparent formula, worked arithmetic, and tables."""
    dev = report.dev_stores_summary
    chain = report.chain_scaled_summary
    dmc = report.dev_monte_carlo
    cmc = report.chain_monte_carlo
    by_name = {t.name: t for t in report.tagged_inputs}

    lines = [
        "# Annual Rupees Recovered — Phantom Radar Impact Arithmetic",
        "",
        f"- **Dataset:** `{report.dataset_name}` *(synthetic R1 dataset)*",
        f"- **SHA-256 (observations):** `{report.dataset_sha256 or 'N/A'}`",
        (
            f"- **Headline Chain Projection (25 stores, ASSUMPTION):** "
            f"**INR {chain.net_recovered_inr:,.0f}/year net** "
            f"(gross recovered INR {chain.recovered_margin_inr:,.0f} minus "
            f"INR {chain.verification_cost_inr:,.0f} check labour; "
            f"Monte-Carlo p5..p95: **INR {cmc.net_p5_inr:,.0f} .. INR {cmc.net_p95_inr:,.0f}**)"
        ),
        (
            f"- **Measured 13 Dev Stores Only:** "
            f"**INR {dev.net_recovered_inr:,.0f}/year net** "
            f"(gross INR {dev.recovered_margin_inr:,.0f} minus "
            f"INR {dev.verification_cost_inr:,.0f} check labour; "
            f"Monte-Carlo p5..p95: **INR {dmc.net_p5_inr:,.0f} .. INR {dmc.net_p95_inr:,.0f}**)"
        ),
        "",
        "## 1. Exact Arithmetic Formulas",
        "",
        "```text",
        "total_checks          = checks_per_store_per_year * n_stores",
        "hit_flags             = total_checks * precision@20",
        "episodes_caught       = min(positive_starts_per_yr * n_stores * similarity_scale,",
        "                            hit_flags / flags_per_caught_episode)",
        "recoverable_days      = max(0, days_without_detection - days_to_first_flag)",
        "",
        "recovered_margin_inr  = episodes_caught * recoverable_days * usual_daily_units",
        "                        * unit_margin_inr * (1 - substitution_rate) * recovery_rate",
        "verification_cost_inr = total_checks * (minutes_per_check / 60) * wage_per_hour_inr",
        "net_recovered_inr     = recovered_margin_inr - verification_cost_inr",
        "```",
        "",
        "Every check in `total_checks` pays verification labour cost — including false positives "
        "and delisted decoys (`false_or_decoy_checks`).",
        "",
        "## 2. Worked Example (Real R1 Pack Measurements)",
        "",
        f"Using out-of-sample 5-fold store-CV `precision@20 = "
        f"{by_name['precision_at_20'].value:.4f}` (`DATA`) across **{dev.n_stores} dev stores** "
        f"and scaled to **{chain.n_stores} stores** (`ASSUMPTION: similar stores = "
        f"{by_name['store_similarity_scale'].value:.2f}x`):",
        "",
        "1. **Checks run per year (25 stores):** "
        f"`{by_name['checks_per_store_per_year'].value:,.0f}` x `{chain.n_stores}` = "
        f"**`{chain.total_checks:,.0f}` checks** "
        f"(`{chain.hit_flags:,.0f}` hit flags + `{chain.false_or_decoy_checks:,.0f}` "
        "false/decoy checks).",
        "2. **Distinct episodes caught / year (25 stores):** "
        f"`min({chain.available_positive_episodes:,.0f}, "
        f"{chain.hit_flags:,.0f} / {by_name['flags_per_caught_episode'].value:.2f})` = "
        f"**`{chain.episodes_caught:,.1f}` episodes** "
        f"({chain.episode_catch_share * 100:.1f}% of `{chain.available_positive_episodes:,.0f}` "
        "annualised starts).",
        "3. **Recoverable days saved per caught episode:** "
        f"`{by_name['days_without_detection'].value:.2f}` - "
        f"`{by_name['days_to_first_flag'].value:.2f}` = "
        f"**`{chain.recoverable_days_per_episode:.2f}` days**.",
        "4. **Expected daily margin at stake per episode:** "
        f"`{chain.daily_units_per_episode:.4f}` units/day x "
        f"`INR {chain.unit_margin_inr:.2f}`/unit = "
        f"**`INR {chain.daily_units_per_episode * chain.unit_margin_inr:.2f}`/day**.",
        "5. **Gross recovered margin (25 stores):** "
        f"`{chain.episodes_caught:,.2f}` x `{chain.recoverable_days_per_episode:.2f}` x "
        f"`{chain.daily_units_per_episode:.4f}` x `{chain.unit_margin_inr:.2f}` x "
        f"`(1 - {by_name['substitution_rate'].value:.2f})` x "
        f"`{by_name['recovery_rate'].value:.2f}` = "
        f"**`INR {chain.recovered_margin_inr:,.2f}`**.",
        "6. **Verification labour cost (all checks counted):** "
        f"`{chain.total_checks:,.0f}` x `({by_name['minutes_per_check'].value:.2f} / 60)` x "
        f"`INR {by_name['wage_per_hour_inr'].value:.2f}` = "
        f"**`INR {chain.verification_cost_inr:,.2f}`**.",
        "7. **Annual net recovered margin (25 stores):** "
        f"`INR {chain.recovered_margin_inr:,.2f}` - `INR {chain.verification_cost_inr:,.2f}` = "
        f"**`INR {chain.net_recovered_inr:,.2f}`** "
        f"(`{chain.roi_multiple:.2f}x` gross/cost).",
        "",
        "## 3. Input Table (Every Number Tagged `DATA` or `ASSUMPTION`)",
        "",
        "| Input | Tag | Value | Unit | Band (Monte-Carlo) | Source / Rationale |",
        "|---|---|---:|---|---|---|",
    ]
    for item in report.tagged_inputs:
        band_str = (
            f"[{item.low_band:g}, {item.high_band:g}]"
            if item.low_band is not None and item.high_band is not None
            else "Fixed (`DATA`)"
        )
        lines.append(
            f"| {item.label} | `{item.tag}` | {item.value:,.4g} | {item.unit} | "
            f"{band_str} | {item.source} |"
        )

    lines.extend(
        [
            "",
            "## 4. Monte-Carlo Range (Assumptions Only)",
            "",
            f"- Fixed seed: `{cmc.seed}` | Simulations: `{cmc.n_simulations}` "
            "(triangular draws over `ASSUMPTION` bands; `DATA` inputs held fixed).",
            "",
            "| Scope | Point Net (INR/yr) | p5 (INR/yr) | p25 (INR/yr) | p50 Median (INR/yr) | "
            "p75 (INR/yr) | p95 (INR/yr) | P(Net > 0) |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
            f"| {dev.scope_label} | {dev.net_recovered_inr:,.0f} | {dmc.net_p5_inr:,.0f} | "
            f"{dmc.net_p25_inr:,.0f} | {dmc.net_p50_inr:,.0f} | {dmc.net_p75_inr:,.0f} | "
            f"{dmc.net_p95_inr:,.0f} | {dmc.prob_positive_net:.2%} |",
            f"| {chain.scope_label} | {chain.net_recovered_inr:,.0f} | {cmc.net_p5_inr:,.0f} | "
            f"{cmc.net_p25_inr:,.0f} | {cmc.net_p50_inr:,.0f} | {cmc.net_p75_inr:,.0f} | "
            f"{cmc.net_p95_inr:,.0f} | {cmc.prob_positive_net:.2%} |",
            "",
            "## 5. One-at-a-Time Sensitivity Table (25-Store Chain)",
            "",
            "| Assumption Parameter | Low..High | Net at Low (INR) | Net at Base (INR) | "
            "Net at High (INR) | Net Swing (INR) | Outputs Changed |",
            "|---|---|---:|---:|---:|---:|---|",
        ]
    )
    for row in report.sensitivity_table:
        lines.append(
            f"| {row.label} (`{row.tag}`) | {row.low_value:g} .. {row.high_value:g} {row.unit} | "
            f"{row.net_at_low_inr:,.0f} | {row.net_at_base_inr:,.0f} | "
            f"{row.net_at_high_inr:,.0f} | {row.swing_inr:,.0f} | {row.affected_outputs} |"
        )

    if report.benchmark_comparison:
        lines.extend(
            [
                "",
                "## 6. Model Variant Comparison (25-Store Chain)",
                "",
                "| Model | `precision@20` | Episodes Caught / yr | Gross Margin (INR) | "
                "Cost (INR) | Net (INR) |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for bm in report.benchmark_comparison:
            lines.append(
                f"| {bm['name']} | {bm['precision_at_20']:.4f} | "
                f"{bm['chain_episodes_caught']:,.1f} | "
                f"{bm['chain_recovered_margin_inr']:,.0f} | "
                f"{bm['chain_verification_cost_inr']:,.0f} | "
                f"{bm['chain_net_recovered_inr']:,.0f} |"
            )

    lines.extend(["", "## 7. Methodology & Honest Caveats", ""])
    for note in report.methodology_notes:
        lines.append(f"- {note}")

    return "\n".join(lines) + "\n"
