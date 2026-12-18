"""Deterministic synthetic R1 retail dataset generator and DB seeder (`source=synthetic`)."""

from __future__ import annotations

import argparse
import csv
import hashlib
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from alembic import command
from alembic.config import Config
from app.domain.models import IngestRun, Sku, SourceKind, Store
from app.repositories.sqlite import SQLAlchemySystemMetadataRepository, create_session_factory
from app.settings import get_database_url

SYNTHETIC_OBS_SCHEMA = pa.schema(
    [
        ("date", pa.date32()),
        ("store_id", pa.string()),
        ("sku_id", pa.string()),
        ("units_sold", pa.float64()),
        ("on_hand_eod", pa.float64()),
        ("on_promo", pa.bool_()),
        ("source", pa.string()),
        ("ingest_run_id", pa.string()),
    ]
)

TRUTH_ARROW_SCHEMA = pa.schema(
    [
        ("date", pa.date32()),
        ("store_id", pa.string()),
        ("sku_id", pa.string()),
        ("label_type", pa.string()),
        ("episode_id", pa.string()),
        ("source", pa.string()),
    ]
)

CATEGORIES = ("Dairy", "Beverages", "Snacks", "Staples", "Bakery", "Personal Care", "Household")
STORE_FORMATS = ("Hyper", "Market", "Express")
REGIONS = ("South", "West", "North", "East")


@dataclass(frozen=True)
class SyntheticConfig:
    """Parameters for generating synthetic R1 retail history matching real shapes."""

    seed: int = 42
    num_stores: int = 25
    num_skus: int = 800
    num_days: int = 548
    end_date: date = date(2026, 9, 30)
    sample_stores: int = 3
    sample_skus: int = 40
    sample_days: int = 120


def _run_migrations(database_url: str) -> None:
    server_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(server_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(server_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def generate_synthetic_dataset(
    *,
    parquet_dir: Path,
    samples_dir: Path,
    database_url: str,
    cfg: SyntheticConfig | None = None,
) -> dict[str, int | str]:
    """Generate full-panel synthetic R1 Parquet (`on_hand_eod`), truth, DB catalog, and sample."""
    conf = cfg if cfg is not None else SyntheticConfig()
    rng = np.random.default_rng(conf.seed)
    now = datetime.now(UTC)

    parquet_dir.mkdir(parents=True, exist_ok=True)
    samples_dir.mkdir(parents=True, exist_ok=True)

    obs_path = parquet_dir / "observations_synthetic.parquet"
    truth_path = parquet_dir / "synthetic_truth.parquet"

    start_date = conf.end_date - timedelta(days=conf.num_days - 1)
    all_dates = np.array(
        [start_date + timedelta(days=i) for i in range(conf.num_days)],
        dtype=object,
    )
    weekdays = np.array([(start_date + timedelta(days=i)).weekday() for i in range(conf.num_days)])
    weekday_mult = np.where(weekdays >= 5, 1.25, 0.95)

    store_ids = [f"S{i + 1:03d}" for i in range(conf.num_stores)]
    sku_ids = [f"SKU{j + 1:04d}" for j in range(conf.num_skus)]

    stores: list[Store] = []
    store_scale = np.empty(conf.num_stores, dtype=np.float64)
    closed_mask = np.zeros((conf.num_stores, conf.num_days), dtype=bool)
    outage_mask = np.zeros((conf.num_stores, conf.num_days), dtype=bool)
    for s_idx, sid in enumerate(store_ids):
        fmt = STORE_FORMATS[s_idx % len(STORE_FORMATS)]
        reg = REGIONS[s_idx % len(REGIONS)]
        split = "dev_labelled" if s_idx < (conf.num_stores // 2 + 1) else "test_hidden"
        stores.append(
            Store(
                store_id=sid,
                name=f"Synthetic Saffron {fmt} {sid}",
                store_format=fmt,
                region=reg,
                timezone="Asia/Kolkata",
                source=SourceKind.SYNTHETIC,
                created_at=now,
                city_tier=(s_idx % 3) + 1,
                label_split=split,
            )
        )
        store_scale[s_idx] = {"Express": 0.75, "Market": 1.0, "Hyper": 1.35}[fmt]
        # Plant closed store-days in the full panel (0 sales across entire store)
        closure_days = rng.choice(conf.num_days, size=int(rng.integers(3, 6)), replace=False)
        closed_mask[s_idx, closure_days] = True
        # Plant occasional whole-store on_hand_eod feed outages (NaN stock)
        outage_days = rng.choice(conf.num_days, size=2, replace=False)
        outage_mask[s_idx, outage_days] = True

    skus: list[Sku] = []
    sku_base_rate = np.empty(conf.num_skus, dtype=np.float64)
    sku_delist_day = np.full(conf.num_skus, conf.num_days + 10, dtype=np.int64)

    for k_idx, kid in enumerate(sku_ids):
        cat = CATEGORIES[k_idx % len(CATEGORIES)]
        price = float(np.round(rng.uniform(25.0, 450.0), 2))
        cost = float(np.round(price * rng.uniform(0.65, 0.85), 2))
        margin = float(np.round(price - cost, 2))
        skus.append(
            Sku(
                sku_id=kid,
                name=f"Synthetic {cat} {kid}",
                category=cat,
                unit_price=price,
                unit_margin=margin,
                source=SourceKind.SYNTHETIC,
                created_at=now,
                sub_category=f"{cat} Core",
                brand="Saffron Select",
                pack_size="1 pc",
                unit_cost=cost,
                shelf_life_class="long",
                case_pack=int(rng.choice([4, 6, 12])),
            )
        )
        if k_idx < int(0.18 * conf.num_skus):
            sku_base_rate[k_idx] = float(rng.uniform(0.04, 0.14))
        elif k_idx < int(0.85 * conf.num_skus):
            sku_base_rate[k_idx] = float(rng.uniform(0.5, 4.0))
        else:
            sku_base_rate[k_idx] = float(rng.uniform(4.5, 14.0))

        if k_idx % 33 == 1:
            sku_delist_day[k_idx] = int(rng.integers(conf.num_days // 2, conf.num_days - 35))

    systemic_skus = [10, 45, 120]
    systemic_start_day = {10: conf.num_days - 40, 45: conf.num_days - 90, 120: conf.num_days - 22}
    systemic_duration = 16

    sample_obs_rows: list[list[object]] = []
    sample_truth_rows: list[list[object]] = []
    sample_day_cutoff = conf.num_days - conf.sample_days

    run_id = f"syn_{now.strftime('%Y%m%d_%H%M%S')}_seed{conf.seed}"
    total_obs_rows = 0
    total_pos_rows = 0
    episode_seq = 0

    obs_writer = pq.ParquetWriter(obs_path, SYNTHETIC_OBS_SCHEMA, compression="zstd")
    truth_writer = pq.ParquetWriter(truth_path, TRUTH_ARROW_SCHEMA, compression="zstd")
    try:
        for s_idx, sid in enumerate(store_ids):
            promo_mask = rng.random((conf.num_skus, conf.num_days)) < 0.08
            rates = (
                sku_base_rate[:, None]
                * store_scale[s_idx]
                * weekday_mult[None, :]
                * np.where(promo_mask, 1.55, 1.0)
            )
            sales = rng.poisson(rates).astype(np.float64)

            stockout_mask = rng.random((conf.num_skus, conf.num_days)) < 0.04
            on_hand = np.maximum(
                1.0,
                np.round(rates * rng.uniform(3.0, 9.0, size=(conf.num_skus, conf.num_days))),
            )
            on_hand[stockout_mask] = 0.0
            sales[stockout_mask] = 0.0

            label_type = np.full((conf.num_skus, conf.num_days), "", dtype=object)
            episode_id = np.full((conf.num_skus, conf.num_days), "", dtype=object)

            # Plant phantom (~2%), misplaced (~1%), and delisted decoys in full panel
            for k_idx in range(conf.num_skus):
                delist_d = int(sku_delist_day[k_idx])
                if delist_d < conf.num_days:
                    sales[k_idx, delist_d:] = 0.0
                    on_hand[k_idx, delist_d:] = 5.0
                    episode_seq += 1
                    label_type[k_idx, delist_d:] = "delisted"
                    episode_id[k_idx, delist_d:] = f"EP-SYN-{episode_seq:06d}"

            chosen = rng.choice(
                conf.num_skus, size=max(3, int(0.03 * conf.num_skus)), replace=False
            )
            for idx_pos, k_idx in enumerate(chosen):
                if k_idx in systemic_skus or int(sku_delist_day[k_idx]) < conf.num_days:
                    continue
                ep_start = int(rng.integers(30, conf.num_days - 25))
                ep_end = min(ep_start + int(rng.integers(7, 20)), conf.num_days)
                kind = "misplaced" if idx_pos % 3 == 0 else "phantom"
                sales[k_idx, ep_start:ep_end] = 0.0
                on_hand[k_idx, ep_start:ep_end] = float(rng.integers(3, 15))
                episode_seq += 1
                label_type[k_idx, ep_start:ep_end] = kind
                episode_id[k_idx, ep_start:ep_end] = f"EP-SYN-{episode_seq:06d}"

            if s_idx < 18:
                for k_idx in systemic_skus:
                    ep_start = systemic_start_day[k_idx]
                    ep_end = min(ep_start + systemic_duration, conf.num_days)
                    sales[k_idx, ep_start:ep_end] = 0.0
                    on_hand[k_idx, ep_start:ep_end] = 8.0
                    episode_seq += 1
                    label_type[k_idx, ep_start:ep_end] = "phantom"
                    episode_id[k_idx, ep_start:ep_end] = f"EP-SYN-SYS-{k_idx}-{s_idx}"

            # Full panel: closed store days (0 total sales) & outages (NaN on_hand_eod)
            sales[:, closed_mask[s_idx]] = 0.0
            on_hand[:, outage_mask[s_idx]] = np.nan

            # Build full-panel row index arrays cleanly
            k_pos = np.repeat(np.arange(conf.num_skus, dtype=np.int64), conf.num_days)
            d_pos = np.tile(np.arange(conf.num_days, dtype=np.int64), conf.num_skus)
            n_rows = len(k_pos)
            total_obs_rows += n_rows

            is_labelled = label_type[k_pos, d_pos] != ""
            is_pos = (label_type[k_pos, d_pos] == "phantom") | (
                label_type[k_pos, d_pos] == "misplaced"
            )
            total_pos_rows += int(is_pos.sum())

            sku_arr = np.array(sku_ids, dtype=object)[k_pos]
            date_arr = all_dates[d_pos]
            store_arr = np.full(n_rows, sid, dtype=object)
            source_arr = np.full(n_rows, str(SourceKind.SYNTHETIC), dtype=object)
            run_arr = np.full(n_rows, run_id, dtype=object)

            obs_batch = pa.table(
                {
                    "date": pa.array(date_arr, type=pa.date32()),
                    "store_id": pa.array(store_arr, type=pa.string()),
                    "sku_id": pa.array(sku_arr, type=pa.string()),
                    "units_sold": pa.array(sales[k_pos, d_pos], type=pa.float64()),
                    "on_hand_eod": pa.array(on_hand[k_pos, d_pos], type=pa.float64()),
                    "on_promo": pa.array(promo_mask[k_pos, d_pos], type=pa.bool_()),
                    "source": pa.array(source_arr, type=pa.string()),
                    "ingest_run_id": pa.array(run_arr, type=pa.string()),
                },
                schema=SYNTHETIC_OBS_SCHEMA,
            )
            obs_writer.write_batch(obs_batch.to_batches()[0])

            if is_labelled.any():
                truth_batch = pa.table(
                    {
                        "date": pa.array(date_arr[is_labelled], type=pa.date32()),
                        "store_id": pa.array(store_arr[is_labelled], type=pa.string()),
                        "sku_id": pa.array(sku_arr[is_labelled], type=pa.string()),
                        "label_type": pa.array(
                            label_type[k_pos[is_labelled], d_pos[is_labelled]], type=pa.string()
                        ),
                        "episode_id": pa.array(
                            episode_id[k_pos[is_labelled], d_pos[is_labelled]], type=pa.string()
                        ),
                        "source": pa.array(source_arr[is_labelled], type=pa.string()),
                    },
                    schema=TRUTH_ARROW_SCHEMA,
                )
                truth_writer.write_batch(truth_batch.to_batches()[0])

            if s_idx < conf.sample_stores:
                sample_mask = (k_pos < conf.sample_skus) & (d_pos >= sample_day_cutoff)
                for idx in np.nonzero(sample_mask)[0]:
                    k_i = int(k_pos[idx])
                    d_i = int(d_pos[idx])
                    d_iso = all_dates[d_i].isoformat()
                    oh_val = on_hand[k_i, d_i]
                    oh_out: object = "" if np.isnan(oh_val) else int(oh_val)
                    sample_obs_rows.append(
                        [
                            d_iso,
                            sid,
                            sku_ids[k_i],
                            int(sales[k_i, d_i]),
                            oh_out,
                            int(bool(promo_mask[k_i, d_i])),
                            str(SourceKind.SYNTHETIC),
                        ]
                    )
                    lbl = str(label_type[k_i, d_i])
                    if lbl:
                        sample_truth_rows.append(
                            [
                                d_iso,
                                sid,
                                sku_ids[k_i],
                                lbl,
                                str(episode_id[k_i, d_i]),
                                str(SourceKind.SYNTHETIC),
                            ]
                        )
    finally:
        obs_writer.close()
        truth_writer.close()

    _write_csv(
        samples_dir / "observations_sample.csv",
        ["date", "store_id", "sku_id", "units_sold", "on_hand_eod", "on_promo", "source"],
        sample_obs_rows,
    )
    _write_csv(
        samples_dir / "stores_sample.csv",
        ["store_id", "name", "store_format", "region", "timezone", "label_split", "source"],
        [
            [
                s.store_id,
                s.name,
                s.store_format,
                s.region,
                s.timezone,
                s.label_split or "",
                str(s.source),
            ]
            for s in stores[: conf.sample_stores]
        ],
    )
    _write_csv(
        samples_dir / "skus_sample.csv",
        ["sku_id", "name", "category", "sub_category", "unit_price", "unit_margin", "source"],
        [
            [
                sk.sku_id,
                sk.name,
                sk.category,
                sk.sub_category or "",
                sk.unit_price,
                sk.unit_margin,
                str(sk.source),
            ]
            for sk in skus[: conf.sample_skus]
        ],
    )
    _write_csv(
        samples_dir / "truth_sample.csv",
        ["date", "store_id", "sku_id", "label_type", "episode_id", "source"],
        sample_truth_rows,
    )

    _run_migrations(database_url)
    meta_repo = SQLAlchemySystemMetadataRepository(create_session_factory(database_url))
    meta_repo.upsert_stores_and_skus(stores, skus)
    obs_sha = _sha256_file(obs_path)
    meta_repo.record_ingest_run(
        IngestRun(
            run_id=run_id,
            adapter_name="synthetic_generator_r1_v2",
            file_sha256=obs_sha,
            rows_in=total_obs_rows,
            rows_out=total_obs_rows,
            rows_quarantined=0,
            status="completed",
            report_path=str(obs_path),
            source=SourceKind.SYNTHETIC,
            started_at=now,
            finished_at=datetime.now(UTC),
        ),
        [],
    )

    return {
        "run_id": run_id,
        "seed": conf.seed,
        "stores": conf.num_stores,
        "skus": conf.num_skus,
        "days": conf.num_days,
        "total_obs_rows": total_obs_rows,
        "total_phantom_rows": total_pos_rows,
        "sample_rows": len(sample_obs_rows),
        "obs_parquet": str(obs_path),
        "obs_sha256": obs_sha,
    }


def _write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def main() -> int:
    """CLI entrypoint for `make seed-synthetic`."""
    parser = argparse.ArgumentParser(description="Generate synthetic R1 dataset and sample.")
    parser.add_argument("--seed", type=int, default=42, help="Explicit PRNG seed (default: 42)")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    database_url = get_database_url()
    summary = generate_synthetic_dataset(
        parquet_dir=repo_root / "data" / "parquet",
        samples_dir=repo_root / "data" / "samples",
        database_url=database_url,
        cfg=SyntheticConfig(seed=args.seed),
    )
    print(
        f"Seeded synthetic dataset (source=synthetic, seed={summary['seed']}): "
        f"{summary['stores']} stores x {summary['skus']} SKUs x {summary['days']} days -> "
        f"{summary['total_obs_rows']:,} rows "
        f"({summary['total_phantom_rows']:,} planted positive rows), "
        f"sample={summary['sample_rows']:,} rows in data/samples/."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
