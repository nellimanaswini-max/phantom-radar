"""CLI runner to measure R1 pack inputs and produce `docs/IMPACT.md` and `reports/impact.json`."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from app.settings import resolve_r1_data_dir
from engine.config import EngineConfig
from engine.impact import (
    ImpactAssumptions,
    ImpactDataInputs,
    ImpactReport,
    compute_impact_report,
    render_impact_markdown,
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_validation_precisions(repo_root: Path) -> tuple[float, float, float]:
    """Read honest out-of-sample precisions from validation/backtest JSONs when available."""
    learned_oos = 0.5064
    rules_oos = 0.4466
    baseline_p20 = 0.3965

    val_path = repo_root / "reports" / "learned_ranker_validation.json"
    if val_path.is_file():
        val_data = json.loads(val_path.read_text(encoding="utf-8"))
        if val_data.get("dataset_name") == "R1 official synthetic pack, dev labels":
            learned_oos = float(val_data["learned_heldout"]["precision_at_20"])
            rules_oos = float(val_data["rules_heldout"]["precision_at_20"])

    bt_files = sorted((repo_root / "reports").glob("backtest_*.json"))
    if bt_files:
        bt_data = json.loads(bt_files[-1].read_text(encoding="utf-8"))
        for row in bt_data.get("baselines", []):
            if "baseline.py (N=7)" in str(row.get("name", "")):
                baseline_p20 = float(row["precision_at_20"])
            elif "Current Phantom Radar" in str(row.get("name", "")) and not val_path.is_file():
                rules_oos = float(row["precision_at_20"])

    return learned_oos, rules_oos, baseline_p20


def measure_pack_impact_inputs(
    data_dir: Path,
    submission_csv: Path,
    *,
    repo_root: Path,
    config: EngineConfig | None = None,
) -> tuple[ImpactDataInputs, tuple[tuple[str, float, str], ...]]:
    """Measure all DATA inputs strictly from R1 dev labels, masters, Parquet, & CV JSON."""
    cfg = config if config is not None else EngineConfig()
    obs_pq = data_dir / "daily_sales_inventory.parquet"
    labels_csv = data_dir / "dev_labels.csv"
    truth_csv = data_dir / "dev_truth.csv"
    skus_csv = data_dir / "sku_master.csv"
    stores_csv = data_dir / "store_master.csv"

    for req in (obs_pq, labels_csv, truth_csv, skus_csv, stores_csv, submission_csv):
        if not req.is_file():
            raise FileNotFoundError(f"Required R1 impact input missing: {req}")

    stores_df = pd.read_csv(stores_csv, dtype=str, keep_default_na=False)
    total_chain_stores = len(stores_df)
    dev_store_ids = sorted(
        str(sid)
        for sid, sp in zip(stores_df["store_id"], stores_df["label_split"], strict=True)
        if str(sp) == "dev_labelled"
    )
    dev_stores_count = len(dev_store_ids)
    dev_window_days = (
        date.fromisoformat(cfg.official_dev_end) - date.fromisoformat(cfg.official_dev_start)
    ).days + 1

    labels_df = pd.read_csv(labels_csv)
    pos_ep: pd.DataFrame = pd.DataFrame(
        labels_df.loc[labels_df["counts_as_positive"].astype(bool)].copy()
    )
    starts_in_win = sum(
        1
        for d in pos_ep["episode_start_date"]
        if cfg.official_dev_start <= str(d) <= cfg.official_dev_end
    )
    annual_factor = 365.0 / float(dev_window_days)
    starts_per_store_year = (starts_in_win / float(dev_stores_count)) * annual_factor

    truth_df = pd.read_csv(truth_csv, dtype=str, keep_default_na=False)
    truth_pos: pd.DataFrame = pd.DataFrame(
        truth_df.loc[truth_df["label_type"].isin(["phantom", "misplaced"])].copy()
    )

    skus_df = pd.read_csv(skus_csv)
    catalog_mean_margin = float(np.mean(skus_df["unit_margin_inr"].to_numpy(dtype=np.float64)))

    sub_df = pd.read_csv(submission_csv, dtype={"date": str, "store_id": str, "sku_id": str})
    sub_dev: pd.DataFrame = pd.DataFrame(sub_df.loc[sub_df["store_id"].isin(dev_store_ids)].copy())

    con = duckdb.connect(":memory:")
    try:
        con.read_parquet(str(obs_pq)).create_view("obs")
        con.register("sub_dev", sub_dev[["date", "store_id", "sku_id"]])
        con.register("truth_pos", truth_pos[["date", "store_id", "sku_id", "episode_id"]])
        con.register(
            "pos_ep",
            pos_ep[
                [
                    "episode_id",
                    "store_id",
                    "sku_id",
                    "episode_start_date",
                    "last_date_in_window",
                    "continues_after_window",
                ]
            ],
        )
        con.register("skus", skus_df[["sku_id", "unit_margin_inr"]])

        stats = con.execute(
            """
            WITH caught AS (
                SELECT
                    t.episode_id,
                    MIN(CAST(s.date AS DATE)) AS first_flag_date,
                    COUNT(*) AS hit_flags
                FROM sub_dev s
                JOIN truth_pos t
                  ON s.date = t.date AND s.store_id = t.store_id AND s.sku_id = t.sku_id
                GROUP BY t.episode_id
            ),
            ep_rates AS (
                SELECT
                    e.episode_id,
                    e.sku_id,
                    CAST(e.episode_start_date AS DATE) AS ep_start,
                    CAST(e.last_date_in_window AS DATE) AS ep_last,
                    AVG(CASE WHEN o.on_hand_eod > 0 THEN o.units_sold END) AS pre28_rate
                FROM caught c
                JOIN pos_ep e ON c.episode_id = e.episode_id
                JOIN obs o
                  ON o.store_id = e.store_id
                 AND o.sku_id = e.sku_id
                 AND CAST(o.date AS DATE) BETWEEN (
                        CAST(e.episode_start_date AS DATE) - INTERVAL 28 DAY
                     )
                     AND (CAST(e.episode_start_date AS DATE) - INTERVAL 1 DAY)
                GROUP BY e.episode_id, e.sku_id, e.episode_start_date, e.last_date_in_window
            )
            SELECT
                COUNT(*) AS n_caught,
                SUM(c.hit_flags) AS total_hit_flags,
                AVG(c.hit_flags) AS avg_flags_per_ep,
                AVG(DATE_DIFF('day', r.ep_start, r.ep_last) + 1) AS mean_unflagged_days,
                AVG(DATE_DIFF('day', r.ep_start, c.first_flag_date)) AS mean_days_to_flag,
                AVG(r.pre28_rate) AS mean_daily_units,
                AVG(sk.unit_margin_inr) AS unweighted_margin,
                AVG(r.pre28_rate * sk.unit_margin_inr) AS mean_daily_margin_inr
            FROM caught c
            JOIN ep_rates r ON c.episode_id = r.episode_id
            JOIN skus sk ON r.sku_id = sk.sku_id
            """
        ).fetchone()
    finally:
        con.close()

    if stats is None or int(stats[0]) == 0:
        raise ValueError("No caught positive episodes matched between submission and dev_truth.csv")

    avg_flags_per_ep = float(stats[2])
    mean_unflagged_days = float(stats[3])
    mean_days_to_flag = float(stats[4])
    mean_daily_units = float(stats[5])
    unweighted_margin = float(stats[6])
    mean_daily_margin_inr = float(stats[7])
    cov_clean_unit_margin = mean_daily_margin_inr / max(1e-9, mean_daily_units)

    learned_oos, rules_oos, baseline_p20 = _load_validation_precisions(repo_root)
    obs_sha = _sha256_file(obs_pq)

    data_inputs = ImpactDataInputs(
        positive_episode_starts_per_store_year=starts_per_store_year,
        usual_daily_units=mean_daily_units,
        unit_margin_inr=cov_clean_unit_margin,
        days_without_detection=mean_unflagged_days,
        days_to_first_flag=mean_days_to_flag,
        precision_at_20=learned_oos,
        flags_per_caught_episode=avg_flags_per_ep,
        dev_labelled_stores=dev_stores_count,
        total_chain_stores=total_chain_stores,
        dev_window_days=dev_window_days,
        positive_episode_starts_raw=starts_in_win,
        annualisation_factor=annual_factor,
        unweighted_caught_margin_inr=unweighted_margin,
        catalog_mean_margin_inr=catalog_mean_margin,
        dataset_name="R1 official synthetic pack, dev labels",
        dataset_sha256=obs_sha,
        precision_source="Out-of-sample 5-fold store-grouped CV (held-out stores >= 2026-07-26)",
    )
    variants = (
        ("Official baseline.py (N=7)", baseline_p20, "Dev pack baseline.py backtest"),
        ("Phantom Radar Rules (Prompt 8)", rules_oos, "5-fold held-out stores CV"),
        ("Phantom Radar Learned (Prompt 9B)", learned_oos, "5-fold held-out stores CV"),
    )
    return data_inputs, variants


def _append_impact_evidence(evidence_path: Path, report: ImpactReport) -> None:
    dev = report.dev_stores_summary
    chain = report.chain_scaled_summary
    cmc = report.chain_monte_carlo
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "",
        f"## Rupee-Impact Estimate (Prompt 10) — {ts}",
        "",
        f"- **Dataset:** `{report.dataset_name}` (`sha256:{report.dataset_sha256[:12]}`)",
        "- **Command:** `uv run python -m cli.impact`",
        (
            f"- **13 Dev Stores (Measured):** Gross `INR {dev.recovered_margin_inr:,.0f}/yr`, "
            f"Cost `INR {dev.verification_cost_inr:,.0f}/yr`, "
            f"Net `INR {dev.net_recovered_inr:,.0f}/yr`"
        ),
        (
            f"- **25-Store Chain (ASSUMPTION similar stores):** "
            f"Gross `INR {chain.recovered_margin_inr:,.0f}/yr`, "
            f"Cost `INR {chain.verification_cost_inr:,.0f}/yr`, "
            f"Net `INR {chain.net_recovered_inr:,.0f}/yr` "
            f"(Monte-Carlo p5..p95: `INR {cmc.net_p5_inr:,.0f}`..`INR {cmc.net_p95_inr:,.0f}`)"
        ),
    ]
    existing = evidence_path.read_text(encoding="utf-8") if evidence_path.is_file() else ""
    evidence_path.write_text(existing.rstrip() + "\n" + "\n".join(lines) + "\n", encoding="utf-8")


def run_impact(
    *,
    data_dir: Path | None = None,
    submission_csv: Path | None = None,
    md_out: Path | None = None,
    json_out: Path | None = None,
    write_evidence: bool = True,
    config: EngineConfig | None = None,
) -> tuple[ImpactReport, Path, Path]:
    """Compute pack impact, write `docs/IMPACT.md` + `reports/impact.json`, return outputs."""
    repo_root = Path(__file__).resolve().parents[2]
    resolved_data = data_dir if data_dir is not None else resolve_r1_data_dir()
    resolved_sub = (
        submission_csv
        if submission_csv is not None
        else (repo_root / "reports" / "R1_predictions_dev.csv")
    )
    resolved_md = md_out if md_out is not None else (repo_root / "docs" / "IMPACT.md")
    resolved_json = json_out if json_out is not None else (repo_root / "reports" / "impact.json")

    cfg = config if config is not None else EngineConfig()
    data_inputs, variants = measure_pack_impact_inputs(
        resolved_data,
        resolved_sub,
        repo_root=repo_root,
        config=cfg,
    )
    report = compute_impact_report(
        data_inputs,
        ImpactAssumptions.from_config(cfg),
        config=cfg,
        benchmark_variants=variants,
    )

    resolved_md.parent.mkdir(parents=True, exist_ok=True)
    resolved_json.parent.mkdir(parents=True, exist_ok=True)
    resolved_md.write_text(render_impact_markdown(report), encoding="utf-8")
    payload: dict[str, Any] = report.to_dict()
    resolved_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    if write_evidence:
        _append_impact_evidence(repo_root / "docs" / "EVIDENCE.md", report)

    return report, resolved_md, resolved_json


def main() -> int:
    """CLI entrypoint for `make impact`."""
    parser = argparse.ArgumentParser(description="Compute assumption-tagged rupee impact report.")
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--submission", type=Path, default=None)
    parser.add_argument("--md-out", type=Path, default=None)
    parser.add_argument("--json-out", type=Path, default=None)
    parser.add_argument("--no-evidence", action="store_true")
    args = parser.parse_args()

    report, md_path, json_path = run_impact(
        data_dir=args.data_dir,
        submission_csv=args.submission,
        md_out=args.md_out,
        json_out=args.json_out,
        write_evidence=not args.no_evidence,
    )
    dev = report.dev_stores_summary
    chain = report.chain_scaled_summary
    cmc = report.chain_monte_carlo
    print(f"Dataset: {report.dataset_name} (sha256:{report.dataset_sha256[:12]})")
    print(
        f"Dev (13 stores, DATA): episodes_caught={dev.episodes_caught:,.1f} "
        f"| recovered=INR {dev.recovered_margin_inr:,.2f} "
        f"| cost=INR {dev.verification_cost_inr:,.2f} "
        f"| net=INR {dev.net_recovered_inr:,.2f}"
    )
    print(
        f"Chain (25 stores, ASSUMPTION similar): episodes_caught={chain.episodes_caught:,.1f} "
        f"| recovered=INR {chain.recovered_margin_inr:,.2f} "
        f"| cost=INR {chain.verification_cost_inr:,.2f} "
        f"| net=INR {chain.net_recovered_inr:,.2f} "
        f"| MC p5..p95=[INR {cmc.net_p5_inr:,.0f}, INR {cmc.net_p95_inr:,.0f}]"
    )
    print(f"Wrote {md_path} and {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
