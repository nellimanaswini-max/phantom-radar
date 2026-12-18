"""Property-based tests for Prompt 10 assumption-tagged rupee-impact calculator."""

from __future__ import annotations

import dataclasses

import pytest
from engine.config import EngineConfig
from engine.impact import (
    ImpactAssumptions,
    ImpactDataInputs,
    compute_impact_report,
    evaluate_scope_impact,
    run_monte_carlo,
)
from hypothesis import given, settings
from hypothesis import strategies as st


def _base_data(**overrides: float | int) -> ImpactDataInputs:
    defaults: dict[str, float | int] = {
        "positive_episode_starts_per_store_year": 842.0,
        "usual_daily_units": 2.1,
        "unit_margin_inr": 16.33,
        "days_without_detection": 20.5,
        "days_to_first_flag": 5.6,
        "precision_at_20": 0.5064,
        "flags_per_caught_episode": 14.43,
        "dev_labelled_stores": 13,
        "total_chain_stores": 25,
        "dev_window_days": 91,
    }
    defaults.update(overrides)
    return ImpactDataInputs(**defaults)  # type: ignore[arg-type]


def _base_assumptions(**overrides: float | tuple[float, float]) -> ImpactAssumptions:
    base = ImpactAssumptions.from_config(EngineConfig())
    return dataclasses.replace(base, **overrides)  # type: ignore[arg-type]


@given(
    starts=st.floats(min_value=1.0, max_value=2000.0, allow_nan=False, allow_infinity=False),
    units=st.floats(min_value=0.1, max_value=50.0, allow_nan=False, allow_infinity=False),
    margin=st.floats(min_value=1.0, max_value=500.0, allow_nan=False, allow_infinity=False),
    dur=st.floats(min_value=2.0, max_value=60.0, allow_nan=False, allow_infinity=False),
    checks=st.floats(min_value=100.0, max_value=20000.0, allow_nan=False, allow_infinity=False),
    minutes=st.floats(min_value=0.5, max_value=10.0, allow_nan=False, allow_infinity=False),
    wage=st.floats(min_value=50.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=50, deadline=None)
def test_zero_precision_gives_zero_benefit_and_positive_cost(
    starts: float,
    units: float,
    margin: float,
    dur: float,
    checks: float,
    minutes: float,
    wage: float,
) -> None:
    """Zero precision@20 always yields zero recovered margin while still paying check costs."""
    data = _base_data(
        positive_episode_starts_per_store_year=starts,
        usual_daily_units=units,
        unit_margin_inr=margin,
        days_without_detection=dur,
        days_to_first_flag=min(1.0, dur * 0.5),
        precision_at_20=0.0,
    )
    assump = _base_assumptions(
        checks_per_store_per_year=checks,
        minutes_per_check=minutes,
        wage_per_hour_inr=wage,
    )
    res = evaluate_scope_impact(
        data,
        assump,
        n_stores=13,
        scope_label="test",
        apply_similarity_scale=False,
    )
    assert res.episodes_caught == 0.0
    assert res.recovered_margin_inr == 0.0
    assert res.verification_cost_inr > 0.0
    assert res.net_recovered_inr == pytest.approx(-res.verification_cost_inr, abs=0.02)


@given(
    p1=st.floats(min_value=0.0, max_value=0.89, allow_nan=False, allow_infinity=False),
    delta_p=st.floats(min_value=0.02, max_value=0.10, allow_nan=False, allow_infinity=False),
    sub=st.floats(min_value=0.0, max_value=0.90, allow_nan=False, allow_infinity=False),
    rec=st.floats(min_value=0.05, max_value=1.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=60, deadline=None)
def test_benefit_rises_strictly_with_precision_before_cap(
    p1: float,
    delta_p: float,
    sub: float,
    rec: float,
) -> None:
    """Raising precision@20 strictly raises recovered margin below saturation cap."""
    p2 = min(1.0, p1 + delta_p)
    assump = _base_assumptions(substitution_rate=sub, recovery_rate=rec)
    res1 = evaluate_scope_impact(
        _base_data(precision_at_20=p1),
        assump,
        n_stores=13,
        scope_label="p1",
        apply_similarity_scale=False,
    )
    res2 = evaluate_scope_impact(
        _base_data(precision_at_20=p2),
        assump,
        n_stores=13,
        scope_label="p2",
        apply_similarity_scale=False,
    )
    assert res2.recovered_margin_inr > res1.recovered_margin_inr
    assert res2.verification_cost_inr == res1.verification_cost_inr
    assert res2.net_recovered_inr > res1.net_recovered_inr


@given(
    c1=st.floats(min_value=100.0, max_value=5000.0, allow_nan=False, allow_infinity=False),
    extra_c=st.floats(min_value=50.0, max_value=5000.0, allow_nan=False, allow_infinity=False),
    minutes=st.floats(min_value=0.5, max_value=10.0, allow_nan=False, allow_infinity=False),
    wage=st.floats(min_value=50.0, max_value=500.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=50, deadline=None)
def test_every_check_costs_money(
    c1: float,
    extra_c: float,
    minutes: float,
    wage: float,
) -> None:
    """Adding shelf checks always increases labour cost, even on false/decoy slots."""
    data = _base_data()
    res1 = evaluate_scope_impact(
        data,
        _base_assumptions(
            checks_per_store_per_year=c1,
            minutes_per_check=minutes,
            wage_per_hour_inr=wage,
        ),
        n_stores=13,
        scope_label="c1",
        apply_similarity_scale=False,
    )
    res2 = evaluate_scope_impact(
        data,
        _base_assumptions(
            checks_per_store_per_year=c1 + extra_c,
            minutes_per_check=minutes,
            wage_per_hour_inr=wage,
        ),
        n_stores=13,
        scope_label="c2",
        apply_similarity_scale=False,
    )
    assert res1.verification_cost_inr > 0.0
    assert res2.verification_cost_inr > res1.verification_cost_inr


@given(
    new_wage=st.floats(min_value=80.0, max_value=400.0, allow_nan=False, allow_infinity=False),
    new_sub=st.floats(min_value=0.05, max_value=0.80, allow_nan=False, allow_infinity=False),
    new_scale=st.floats(min_value=0.50, max_value=1.50, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=40, deadline=None)
def test_assumption_isolation_changes_only_dependent_outputs(
    new_wage: float,
    new_sub: float,
    new_scale: float,
) -> None:
    """Changing one ASSUMPTION perturbs only the outputs mathematically dependent on it."""
    data = _base_data()
    base_a = _base_assumptions()
    base_rep = compute_impact_report(data, base_a)

    # 1. Wage affects verification cost & net ONLY, never gross recovered margin or catches
    wage_rep = compute_impact_report(data, _base_assumptions(wage_per_hour_inr=new_wage))
    assert (
        wage_rep.chain_scaled_summary.recovered_margin_inr
        == base_rep.chain_scaled_summary.recovered_margin_inr
    )
    assert (
        wage_rep.chain_scaled_summary.episodes_caught
        == base_rep.chain_scaled_summary.episodes_caught
    )
    if abs(new_wage - base_a.wage_per_hour_inr) > 1.0:
        assert (
            wage_rep.chain_scaled_summary.verification_cost_inr
            != base_rep.chain_scaled_summary.verification_cost_inr
        )

    # 2. Substitution rate affects recovered margin & net ONLY, never verification cost
    sub_rep = compute_impact_report(data, _base_assumptions(substitution_rate=new_sub))
    assert (
        sub_rep.chain_scaled_summary.verification_cost_inr
        == base_rep.chain_scaled_summary.verification_cost_inr
    )
    assert (
        sub_rep.chain_scaled_summary.episodes_caught
        == base_rep.chain_scaled_summary.episodes_caught
    )
    if abs(new_sub - base_a.substitution_rate) > 0.01:
        assert (
            sub_rep.chain_scaled_summary.recovered_margin_inr
            != base_rep.chain_scaled_summary.recovered_margin_inr
        )

    # 3. 13->25 store similarity factor changes chain summary ONLY, never 13-dev-store summary
    scale_rep = compute_impact_report(data, _base_assumptions(store_similarity_scale=new_scale))
    assert scale_rep.dev_stores_summary == base_rep.dev_stores_summary
    if abs(new_scale - base_a.store_similarity_scale) > 0.01:
        assert (
            scale_rep.chain_scaled_summary.recovered_margin_inr
            != base_rep.chain_scaled_summary.recovered_margin_inr
        )


def test_monte_carlo_determinism_and_assumption_tags() -> None:
    """Monte-Carlo varies only ASSUMPTION bands deterministically, keeping DATA inputs fixed."""
    data = _base_data()
    assump = _base_assumptions()
    mc1 = run_monte_carlo(
        data, assump, n_stores=25, scope_label="chain", apply_similarity_scale=True, seed=20260903
    )
    mc2 = run_monte_carlo(
        data, assump, n_stores=25, scope_label="chain", apply_similarity_scale=True, seed=20260903
    )
    assert mc1 == mc2
    assert mc1.net_p5_inr <= mc1.net_p50_inr <= mc1.net_p95_inr

    # Collapsing all assumption bands to point estimates yields zero Monte-Carlo spread
    tight = _base_assumptions(
        checks_band=(assump.checks_per_store_per_year, assump.checks_per_store_per_year),
        minutes_band=(assump.minutes_per_check, assump.minutes_per_check),
        wage_band=(assump.wage_per_hour_inr, assump.wage_per_hour_inr),
        substitution_band=(assump.substitution_rate, assump.substitution_rate),
        recovery_band=(assump.recovery_rate, assump.recovery_rate),
        store_similarity_band=(assump.store_similarity_scale, assump.store_similarity_scale),
    )
    mc_tight = run_monte_carlo(
        data, tight, n_stores=25, scope_label="tight", apply_similarity_scale=True, seed=20260903
    )
    assert mc_tight.net_p5_inr == mc_tight.net_p95_inr

    rep = compute_impact_report(data, assump)
    tags = {t.name: t.tag for t in rep.tagged_inputs}
    assert tags["precision_at_20"] == "DATA"
    assert tags["unit_margin_inr"] == "DATA"
    assert tags["positive_episode_starts_per_store_year"] == "DATA"
    assert tags["minutes_per_check"] == "ASSUMPTION"
    assert tags["substitution_rate"] == "ASSUMPTION"
    assert tags["recovery_rate"] == "ASSUMPTION"
    assert tags["store_similarity_scale"] == "ASSUMPTION"
