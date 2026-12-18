"""CLI entrypoint (`make seed-real`) to ingest official R1 pack or tabular raw files by role."""

from __future__ import annotations

import argparse
from pathlib import Path

from alembic import command
from alembic.config import Config
from app.domain.models import SourceKind
from app.repositories.sqlite import (
    SQLAlchemyAuditRepository,
    SQLAlchemySystemMetadataRepository,
    create_session_factory,
)
from app.services.ingest.pipeline import ingest_file, ingest_r1_pack
from app.settings import get_database_url, resolve_r1_data_dir

TABULAR_EXTENSIONS = {".csv", ".tsv", ".parquet", ".pq"}
IGNORED_RAW_FILES = {
    "daily_sales_inventory_sample_2stores.csv",
    "sample_submission.csv",
    "dev_labels.csv",
    "dev_truth.csv",
    "store_master.csv",
    "sku_master.csv",
    "promotion_calendar.csv",
    "holiday_calendar.csv",
}


def _run_migrations(database_url: str) -> None:
    server_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(server_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(server_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


def main() -> int:
    """Ingest official R1 files by role via `RAW_DATA_DIR`, never duplicating samples/labels."""
    parser = argparse.ArgumentParser(description="Ingest real R1 files from RAW_DATA_DIR.")
    parser.add_argument(
        "--admin-override",
        action="store_true",
        help="Allow admin quality-gate override (requires --actor-user-id).",
    )
    parser.add_argument("--actor-user-id", type=str, default=None, help="Admin user id for audit.")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    data_dir = resolve_r1_data_dir()
    if not data_dir.is_dir():
        print(f"Raw data directory not found: {data_dir}")
        return 1

    database_url = get_database_url()
    _run_migrations(database_url)
    session_factory = create_session_factory(database_url)
    meta_repo = SQLAlchemySystemMetadataRepository(session_factory)
    audit_repo = SQLAlchemyAuditRepository(session_factory)

    if (data_dir / "daily_sales_inventory.parquet").is_file():
        summary = ingest_r1_pack(
            data_dir,
            metadata_repo=meta_repo,
            audit_repo=audit_repo,
            raw_store_dir=repo_root / "data" / "raw_store",
            parquet_dir=repo_root / "data" / "parquet",
            reports_dir=repo_root / "reports",
            source_kind=SourceKind.REAL,
            admin_override=bool(args.admin_override),
            override_actor_user_id=args.actor_user_id,
        )
        for role_name, detail in summary.items():
            print(f"{role_name}: {detail}")
        return 0

    files = sorted(
        p
        for p in data_dir.iterdir()
        if p.is_file()
        and p.name != ".gitkeep"
        and p.name not in IGNORED_RAW_FILES
        and p.suffix.lower() in TABULAR_EXTENSIONS
    )
    if not files:
        print(f"No ingestible observation files found in {data_dir}.")
        return 1

    for file_path in files:
        outcome = ingest_file(
            file_path,
            metadata_repo=meta_repo,
            audit_repo=audit_repo,
            raw_store_dir=repo_root / "data" / "raw_store",
            parquet_dir=repo_root / "data" / "parquet",
            reports_dir=repo_root / "reports",
            source_kind=SourceKind.REAL,
            admin_override=bool(args.admin_override),
            override_actor_user_id=args.actor_user_id,
        )
        print(f"{file_path.name}: {outcome.status} - {outcome.message}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
