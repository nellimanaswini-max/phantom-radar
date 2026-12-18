"""Two-pass causal detection runner shared by CLI jobs and admin run-now."""

from __future__ import annotations

import csv
import hashlib
import uuid
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import numpy as np
from alembic import command
from alembic.config import Config
from engine.config import EngineConfig
from engine.demand import ChainSignalAccumulator
from engine.detectability import assess_store_detectability
from engine.pipeline import run_store_pipeline
from engine.systemic import (
    SystemicSignalAccumulator,
    collect_store_morning_systemic_inputs,
)
from numpy.typing import NDArray
from sqlalchemy.orm import Session, sessionmaker

from app.domain.models import (
    Candidate,
    CandidateScopeFlag,
    CandidateType,
    DetectabilityRecord,
    FilterState,
    Sku,
    SourceKind,
    Store,
    SystemicIssue,
)
from app.repositories.sqlite import SQLAlchemySystemMetadataRepository, create_session_factory


def _run_migrations(database_url: str) -> None:
    server_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(server_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(server_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


def _load_sample_catalog(
    samples_dir: Path,
    meta_repo: SQLAlchemySystemMetadataRepository,
    now: datetime,
) -> None:
    stores: list[Store] = []
    with (samples_dir / "stores_sample.csv").open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            stores.append(
                Store(
                    store_id=row["store_id"],
                    name=row["name"],
                    store_format=row["store_format"],
                    region=row["region"],
                    timezone=row["timezone"],
                    source=SourceKind.SYNTHETIC,
                    created_at=now,
                )
            )
    skus: list[Sku] = []
    with (samples_dir / "skus_sample.csv").open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            skus.append(
                Sku(
                    sku_id=row["sku_id"],
                    name=row["name"],
                    category=row["category"] or None,
                    unit_price=float(row["unit_price"]) if row["unit_price"] else None,
                    unit_margin=float(row["unit_margin"]) if row["unit_margin"] else None,
                    source=SourceKind.SYNTHETIC,
                    created_at=now,
                )
            )
    meta_repo.upsert_stores_and_skus(stores, skus)


def _load_store_arrays(
    con: duckdb.DuckDBPyConnection,
    store_id: str,
    dates_d64: NDArray[np.datetime64],
    skus_arr: NDArray[np.str_],
    *,
    stock_col: str = "on_hand",
) -> tuple[
    NDArray[np.float64],
    NDArray[np.float64],
    NDArray[np.bool_],
    NDArray[np.bool_],
]:
    n_skus = len(skus_arr)
    n_days = len(dates_d64)
    units_sold = np.full((n_skus, n_days), np.nan, dtype=np.float64)
    on_hand = np.full((n_skus, n_days), np.nan, dtype=np.float64)
    on_promo = np.zeros((n_skus, n_days), dtype=bool)
    recorded = np.zeros((n_skus, n_days), dtype=bool)

    query = (
        "SELECT CAST(date AS DATE) AS d, sku_id, CAST(units_sold AS DOUBLE) AS sold, "
        "CAST(on_hand_eod AS DOUBLE) AS stock, on_promo FROM obs_source WHERE store_id = ?"
        if stock_col == "on_hand_eod"
        else "SELECT CAST(date AS DATE) AS d, sku_id, CAST(units_sold AS DOUBLE) AS sold, "
        "CAST(on_hand AS DOUBLE) AS stock, on_promo FROM obs_source WHERE store_id = ?"
    )
    arrs = con.execute(query, [store_id]).fetchnumpy()
    if len(arrs["d"]) == 0:
        return units_sold, on_hand, on_promo, recorded

    d_pos = np.searchsorted(dates_d64, arrs["d"].astype("datetime64[D]"))
    k_pos = np.searchsorted(skus_arr, arrs["sku_id"].astype(str))
    recorded[k_pos, d_pos] = True
    units_sold[k_pos, d_pos] = np.ma.filled(arrs["sold"].astype(np.float64), np.nan)
    on_hand[k_pos, d_pos] = np.ma.filled(arrs["stock"].astype(np.float64), np.nan)
    on_promo[k_pos, d_pos] = np.ma.filled(arrs["on_promo"].astype(bool), False)

    return units_sold, on_hand, on_promo, recorded


def run_detect_basic(
    *,
    database_url: str | None = None,
    session_factory: sessionmaker[Session] | None = None,
    parquet_dir: Path,
    samples_dir: Path,
    use_sample: bool = False,
    config: EngineConfig | None = None,
) -> tuple[SourceKind, list[Candidate]]:
    """Run two-pass causal demand + detection one store at a time and persist candidates."""
    if session_factory is None:
        if not database_url:
            raise ValueError("Either database_url or session_factory must be provided.")
        _run_migrations(database_url)
        session_factory = create_session_factory(database_url)

    meta_repo = SQLAlchemySystemMetadataRepository(session_factory)
    now = datetime.now(UTC)
    cfg = config if config is not None else EngineConfig()

    con = duckdb.connect(":memory:")
    try:
        if use_sample:
            _load_sample_catalog(samples_dir, meta_repo, now)
            sample_csv = samples_dir / "observations_sample.csv"
            if not sample_csv.is_file():
                raise FileNotFoundError(f"Sample dataset not found: {sample_csv}")
            rel = con.read_csv(str(sample_csv), header=True)
            rel.create_view("obs_source")
            stock_col = "on_hand_eod" if "on_hand_eod" in rel.columns else "on_hand"
            source_kind = SourceKind.SYNTHETIC
        else:
            real_files = sorted(
                p
                for p in parquet_dir.glob("observations_*.parquet")
                if p.is_file() and p.name != "observations_synthetic.parquet"
            )
            syn_file = parquet_dir / "observations_synthetic.parquet"
            if real_files:
                file_list = [str(p) for p in real_files]
                source_kind = SourceKind.REAL
            elif syn_file.is_file():
                file_list = [str(syn_file)]
                source_kind = SourceKind.SYNTHETIC
            else:
                raise FileNotFoundError(
                    f"No Parquet observations found in {parquet_dir}. "
                    "Run seed-synthetic or seed-real first."
                )
            rel = con.read_parquet(file_list)
            rel.create_view("obs_source")
            stock_col = "on_hand_eod" if "on_hand_eod" in rel.columns else "on_hand"

        store_formats = meta_repo.list_store_formats()
        sku_categories = {
            s.sku_id: s.category for s in meta_repo.list_skus() if s.category is not None
        }
        store_rows = con.execute(
            "SELECT DISTINCT store_id FROM obs_source ORDER BY store_id"
        ).fetchall()
        store_ids = [str(r[0]) for r in store_rows]
        date_rows = con.execute(
            "SELECT DISTINCT CAST(date AS DATE) AS d FROM obs_source ORDER BY d"
        ).fetchall()
        dates: list[date] = [r[0] for r in date_rows]
        sku_rows = con.execute("SELECT DISTINCT sku_id FROM obs_source ORDER BY sku_id").fetchall()
        sku_ids = [str(r[0]) for r in sku_rows]

        dates_d64 = np.array([d.isoformat() for d in dates], dtype="datetime64[D]")
        skus_arr = np.array(sku_ids, dtype=str)

        accumulator = ChainSignalAccumulator(dates=dates, sku_ids=sku_ids, config=cfg)
        for sid in store_ids:
            u_sold, on_h, _on_p, rec = _load_store_arrays(
                con, sid, dates_d64, skus_arr, stock_col=stock_col
            )
            accumulator.add_store(
                store_format=store_formats.get(sid, "standard"),
                units_sold=u_sold,
                on_hand=on_h,
                recorded=rec,
            )
        chain_signals = accumulator.build()

        sys_acc = SystemicSignalAccumulator(dates=dates, sku_ids=sku_ids, config=cfg)
        for sid in store_ids:
            u_sold, on_h, on_p, rec = _load_store_arrays(
                con, sid, dates_d64, skus_arr, stock_col=stock_col
            )
            post_b, sil_b, oh_b, lost_b, elig_b = collect_store_morning_systemic_inputs(
                dates=dates,
                sku_ids=sku_ids,
                store_format=store_formats.get(sid, "standard"),
                units_sold=u_sold,
                on_hand=on_h,
                recorded=rec,
                on_promo=on_p,
                chain_signals=chain_signals,
                config=cfg,
            )
            sys_acc.add_store(
                store_id=sid,
                recorded=rec,
                units_sold=u_sold,
                on_hand=on_h,
                posterior_before_day=post_b,
                silent_days_before_day=sil_b,
                last_on_hand_before_day=oh_b,
                expected_lost_before_day=lost_b,
                eligible_mask=elig_b,
            )
        sys_res = sys_acc.build()
        sys_entities = [
            SystemicIssue(
                issue_id=f"sys_{iss.issue_date.isoformat()}_{iss.sku_id}",
                issue_date=iss.issue_date,
                sku_id=iss.sku_id,
                affected_store_ids=iss.affected_store_ids,
                affected_store_count=iss.affected_store_count,
                onset_date=iss.onset_date,
                estimated_lost_units=iss.estimated_lost_units,
                summary=iss.summary,
                source=source_kind,
                created_at=now,
            )
            for iss in sys_res.issues
        ]

        all_candidates: list[Candidate] = []
        all_filter_states: list[FilterState] = []
        all_detectability: list[DetectabilityRecord] = []
        for store_idx, sid in enumerate(store_ids):
            u_sold, on_h, on_p, rec = _load_store_arrays(
                con, sid, dates_d64, skus_arr, stock_col=stock_col
            )
            pipeline_res = run_store_pipeline(
                store_id=sid,
                dates=dates,
                sku_ids=sku_ids,
                units_sold=u_sold,
                on_hand=on_h,
                recorded=rec,
                on_promo=on_p,
                store_format=store_formats.get(sid, "standard"),
                chain_signals=chain_signals,
                sku_categories=sku_categories if sku_categories else None,
                systemic_skus_by_date=sys_res.systemic_skus_by_date,
                config=cfg,
                log_disabled_features=(store_idx == 0),
            )
            for cand in pipeline_res.candidates:
                evidence_payload = (
                    dict(cand.evidence)
                    if cand.evidence
                    else {
                        "rank": cand.rank,
                        "silent_days": cand.silent_days,
                        "expected_daily": cand.expected_daily,
                        "expected_lost_units": cand.expected_lost_units,
                        "last_on_hand": cand.last_on_hand,
                    }
                )
                all_candidates.append(
                    Candidate(
                        candidate_id=f"cand_{uuid.uuid4().hex[:16]}",
                        candidate_date=cand.candidate_date,
                        store_id=cand.store_id,
                        sku_id=cand.sku_id,
                        score=cand.score,
                        candidate_type=CandidateType(cand.candidate_type),
                        reason=cand.reason,
                        evidence=evidence_payload,
                        onset_earliest=cand.onset_earliest,
                        onset_most_likely=cand.onset_most_likely,
                        cause_hypotheses=list(cand.cause_hypotheses),
                        scope_flag=CandidateScopeFlag(cand.scope_flag),
                        source=source_kind,
                        created_at=now,
                    )
                )
            final_state = pipeline_res.final_state
            if final_state.last_date is not None:
                sku_payloads = final_state.to_sku_payloads(cfg)
                for sku_id, payload in sku_payloads.items():
                    all_filter_states.append(
                        FilterState(
                            store_id=sid,
                            sku_id=sku_id,
                            last_date=final_state.last_date,
                            posterior_phantom=float(payload["posterior_phantom"]),
                            expected_demand=float(payload["expected_demand"]),
                            silent_days=int(payload["silent_days"]),
                            state_payload=payload,
                            source=source_kind,
                            updated_at=now,
                        )
                    )
            if dates and sku_ids:
                dem = pipeline_res.demand_estimate
                assessments = assess_store_detectability(
                    store_id=sid,
                    sku_ids=sku_ids,
                    expected_daily_demand=dem.expected_demand[:, -1],
                    dispersion=dem.dispersion[:, -1],
                    abstain=dem.abstain[:, -1],
                    config=cfg,
                )
                for a in assessments:
                    digest = hashlib.sha256(f"{a.store_id}||{a.sku_id}".encode()).hexdigest()[:24]
                    all_detectability.append(
                        DetectabilityRecord(
                            record_id=f"det_{digest}",
                            store_id=a.store_id,
                            sku_id=a.sku_id,
                            expected_daily_demand=a.expected_daily_demand,
                            days_to_detect=a.days_to_detect,
                            is_blind_spot=a.is_blind_spot,
                            cycle_count_cadence_days=a.cycle_count_cadence_days,
                            source=source_kind,
                            updated_at=now,
                        )
                    )
    finally:
        con.close()

    meta_repo.replace_candidates_for_source(str(source_kind), all_candidates)
    meta_repo.replace_filter_states_for_source(str(source_kind), all_filter_states)
    meta_repo.replace_systemic_issues_for_source(str(source_kind), sys_entities)
    meta_repo.replace_detectability_for_source(str(source_kind), all_detectability)
    return source_kind, all_candidates
