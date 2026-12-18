"""Two-pass CLI runner for causal demand + baseline phantom detection."""

from __future__ import annotations

import argparse
from pathlib import Path

from app.services.detect_service import run_detect_basic
from app.settings import get_database_url

__all__ = ["main", "run_detect_basic"]


def main() -> int:
    """CLI entrypoint for running `detect_basic`."""
    parser = argparse.ArgumentParser(description="Run baseline phantom detection into candidates.")
    parser.add_argument(
        "--sample",
        action="store_true",
        help="Run against committed synthetic sample in data/samples/ (used in CI).",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    database_url = get_database_url()
    source_kind, candidates = run_detect_basic(
        database_url=database_url,
        parquet_dir=repo_root / "data" / "parquet",
        samples_dir=repo_root / "data" / "samples",
        use_sample=bool(args.sample),
    )
    print(f"detect_basic ({source_kind}): wrote {len(candidates):,} candidates.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
