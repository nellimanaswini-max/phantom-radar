"""Service layer for reading and recalculating assumption-tagged rupee impact."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from engine.config import EngineConfig
from engine.impact import ImpactAssumptions, ImpactDataInputs, compute_impact_report

_DEFAULT_SYNTHETIC_DATA = ImpactDataInputs(
    positive_episode_starts_per_store_year=120.0,
    usual_daily_units=2.0,
    unit_margin_inr=16.0,
    days_without_detection=14.0,
    days_to_first_flag=4.0,
    precision_at_20=0.45,
    flags_per_caught_episode=8.0,
    dev_labelled_stores=3,
    total_chain_stores=3,
    dev_window_days=90,
    positive_episode_starts_raw=90,
    annualisation_factor=365.0 / 90.0,
    unweighted_caught_margin_inr=16.0,
    catalog_mean_margin_inr=16.0,
    dataset_name="synthetic baseline fallback (no reports/impact.json)",
    dataset_sha256="unavailable",
    precision_source="Synthetic fallback defaults",
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


class ImpactService:
    """Loads precomputed impact reports and computes live assumption-override sweeps."""

    def __init__(self, *, reports_dir: Path | None = None) -> None:
        self._reports_dir = reports_dir if reports_dir is not None else (_repo_root() / "reports")

    def _load_saved_payload(self) -> tuple[dict[str, Any] | None, str]:
        impact_path = self._reports_dir / "impact.json"
        if not impact_path.is_file():
            return None, "synthetic_fallback"
        raw = json.loads(impact_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None, "synthetic_fallback"
        return raw, "reports/impact.json"

    def get_impact(self) -> dict[str, Any]:
        """Return precomputed impact payload or compute default report if absent."""
        saved, source_report = self._load_saved_payload()
        if saved is not None:
            return {**saved, "source_report": source_report}
        report = compute_impact_report(
            _DEFAULT_SYNTHETIC_DATA,
            ImpactAssumptions.from_config(EngineConfig()),
            config=EngineConfig(),
        )
        return {**report.to_dict(), "source_report": source_report}

    def recalculate(self, overrides: dict[str, float | None]) -> dict[str, Any]:
        """Recompute rupee-impact arithmetic with validated ASSUMPTION overrides."""
        saved, source_report = self._load_saved_payload()
        data_inputs, base_assumptions, variants = self._extract_inputs(saved)

        def _override(key: str, default: float) -> float:
            raw = overrides.get(key)
            return float(raw) if raw is not None else default

        checks = _override("checks_per_store_per_year", base_assumptions.checks_per_store_per_year)
        mins = _override("minutes_per_check", base_assumptions.minutes_per_check)
        wage = _override("wage_per_hour_inr", base_assumptions.wage_per_hour_inr)
        sub = _override("substitution_rate", base_assumptions.substitution_rate)
        rec = _override("recovery_rate", base_assumptions.recovery_rate)
        sim = _override("store_similarity_scale", base_assumptions.store_similarity_scale)

        updated_assumptions = replace(
            base_assumptions,
            checks_per_store_per_year=checks,
            minutes_per_check=mins,
            wage_per_hour_inr=wage,
            substitution_rate=sub,
            recovery_rate=rec,
            store_similarity_scale=sim,
            checks_band=(
                min(base_assumptions.checks_band[0], checks),
                max(base_assumptions.checks_band[1], checks),
            ),
            minutes_band=(
                min(base_assumptions.minutes_band[0], mins),
                max(base_assumptions.minutes_band[1], mins),
            ),
            wage_band=(
                min(base_assumptions.wage_band[0], wage),
                max(base_assumptions.wage_band[1], wage),
            ),
            substitution_band=(
                min(base_assumptions.substitution_band[0], sub),
                max(base_assumptions.substitution_band[1], sub),
            ),
            recovery_band=(
                min(base_assumptions.recovery_band[0], rec),
                max(base_assumptions.recovery_band[1], rec),
            ),
            store_similarity_band=(
                min(base_assumptions.store_similarity_band[0], sim),
                max(base_assumptions.store_similarity_band[1], sim),
            ),
        )
        report = compute_impact_report(
            data_inputs,
            updated_assumptions,
            config=EngineConfig(),
            benchmark_variants=variants,
        )
        return {**report.to_dict(), "source_report": source_report}

    @staticmethod
    def _extract_inputs(
        saved: dict[str, Any] | None,
    ) -> tuple[ImpactDataInputs, ImpactAssumptions, tuple[tuple[str, float, str], ...]]:
        base_assumptions = ImpactAssumptions.from_config(EngineConfig())
        if saved is None:
            return _DEFAULT_SYNTHETIC_DATA, base_assumptions, ()

        tagged = {str(item["name"]): item for item in saved.get("tagged_inputs", [])}

        def _val(name: str, default: float) -> float:
            entry = tagged.get(name)
            return float(entry["value"]) if entry is not None else default

        data_inputs = ImpactDataInputs(
            positive_episode_starts_per_store_year=_val(
                "positive_episode_starts_per_store_year", 842.0
            ),
            usual_daily_units=_val("usual_daily_units", 2.1),
            unit_margin_inr=_val("unit_margin_inr", 16.33),
            days_without_detection=_val("days_without_detection", 20.51),
            days_to_first_flag=_val("days_to_first_flag", 5.62),
            precision_at_20=_val("precision_at_20", 0.5064),
            flags_per_caught_episode=max(1.0, _val("flags_per_caught_episode", 14.43)),
            dev_labelled_stores=max(1, int(_val("dev_labelled_stores", 13))),
            total_chain_stores=max(1, int(_val("total_chain_stores", 25))),
            dataset_name=str(saved.get("dataset_name") or "R1 official synthetic pack, dev labels"),
            dataset_sha256=str(saved.get("dataset_sha256") or ""),
            precision_source=str(
                tagged.get("precision_at_20", {}).get(
                    "source", "Out-of-sample 5-fold store-grouped CV"
                )
            ),
        )
        variants = tuple(
            (
                str(row["name"]),
                float(row["precision_at_20"]),
                str(row.get("source", "")),
            )
            for row in saved.get("benchmark_comparison", [])
            if isinstance(row, dict) and "name" in row and "precision_at_20" in row
        )
        return data_inputs, base_assumptions, variants
