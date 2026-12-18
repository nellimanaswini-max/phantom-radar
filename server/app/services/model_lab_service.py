"""Service layer for Model Lab validation, backtest, ablation, and calibration summaries."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


class ModelLabService:
    """Reads committed backtest & learned-ranker validation reports without running training."""

    def __init__(self, *, reports_dir: Path | None = None) -> None:
        self._reports_dir = reports_dir if reports_dir is not None else (_repo_root() / "reports")

    def get_summary(self) -> dict[str, Any]:
        """Return latest backtest & learned-ranker validation summaries with source paths."""
        source_reports: list[str] = []
        bt_files = sorted(self._reports_dir.glob("backtest_*.json"))
        bt_data: dict[str, Any] = {}
        if bt_files:
            latest_bt = bt_files[-1]
            bt_data = json.loads(latest_bt.read_text(encoding="utf-8"))
            source_reports.append(f"reports/{latest_bt.name}")

        val_path = self._reports_dir / "learned_ranker_validation.json"
        val_data: dict[str, Any] = {}
        if val_path.is_file():
            val_data = json.loads(val_path.read_text(encoding="utf-8"))
            source_reports.append("reports/learned_ranker_validation.json")

        meta = bt_data.get("metadata", {}) if isinstance(bt_data.get("metadata"), dict) else {}
        breakdowns = (
            bt_data.get("breakdowns", {}) if isinstance(bt_data.get("breakdowns"), dict) else {}
        )
        dataset_name = str(
            meta.get("dataset_name")
            or val_data.get("dataset_name")
            or "synthetic sample (no backtest report present)"
        )
        source_kind = "synthetic" if "synthetic" in dataset_name.lower() else "real"

        learned_summary: dict[str, Any] | None = None
        if val_data:
            learned_summary = {
                "training_time_sec": val_data.get("training_time_sec"),
                "pool_size_used": val_data.get("pool_size_used"),
                "pool_positive_recall": val_data.get("pool_positive_recall"),
                "rules_heldout": val_data.get("rules_heldout"),
                "learned_heldout": val_data.get("learned_heldout"),
                "per_format_comparison": val_data.get("per_format_comparison", []),
            }

        return {
            "dataset_name": dataset_name,
            "source_kind": source_kind,
            "commit": meta.get("commit"),
            "obs_sha256": meta.get("obs_sha256"),
            "truth_sha256": meta.get("truth_sha256"),
            "generated_at_utc": meta.get("generated_at_utc") or val_data.get("generated_at_utc"),
            "baselines": list(bt_data.get("baselines", [])),
            "ablations": list(bt_data.get("ablations", [])),
            "per_format": list(breakdowns.get("per_format", [])),
            "per_store": list(breakdowns.get("per_store", [])),
            "list_behaviour": dict(bt_data.get("list_behaviour", {})),
            "learned_summary": learned_summary,
            "calibration_table": list(val_data.get("calibration_table", [])),
            "source_reports": source_reports,
        }
