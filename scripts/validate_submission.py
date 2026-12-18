"""Validate R1 submission CSV against official formatting and content constraints."""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = ("date", "store_id", "sku_id", "rank", "confidence", "reason")
ALLOWED_PREDICTED_TYPES = {"", "phantom", "misplaced", "delisted"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

OFFICIAL_TEST_START = date(2026, 9, 3)
OFFICIAL_TEST_END = date(2026, 9, 30)
OFFICIAL_N_STORES = 25


def _expected_date_range(start: date, end: date) -> list[str]:
    days = (end - start).days + 1
    return [(start + timedelta(days=i)).isoformat() for i in range(days)]


def validate_submission_file(
    submission_path: Path,
    *,
    expected_dates: list[str] | None = None,
    expected_stores: set[str] | None = None,
    expected_n_stores: int | None = OFFICIAL_N_STORES,
    allow_partial: bool = False,
    require_predicted_type_valid: bool = True,
) -> tuple[bool, list[str], dict[str, object]]:
    """Validate an R1 submission CSV file and return `(ok, errors, stats)`."""
    errors: list[str] = []
    if not submission_path.is_file():
        return False, [f"Submission file does not exist: {submission_path}"], {}

    try:
        df = pd.read_csv(submission_path, dtype=str, keep_default_na=False)
    except Exception as exc:
        return False, [f"Failed to read CSV {submission_path}: {exc}"], {}

    if df.empty:
        return False, [f"Submission CSV has 0 rows: {submission_path}"], {}

    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        return False, [f"Missing required columns: {missing_cols}"], {}

    # Date format checks
    bad_dates = df.loc[~df["date"].str.match(DATE_RE), "date"].unique().tolist()
    if bad_dates:
        errors.append(f"Invalid YYYY-MM-DD dates found (sample): {bad_dates[:5]}")

    # Blank IDs or reasons
    if (df["store_id"].str.strip() == "").any():
        errors.append("Found blank store_id values.")
    if (df["sku_id"].str.strip() == "").any():
        errors.append("Found blank sku_id values.")
    blank_reasons = int((df["reason"].str.strip() == "").sum())
    if blank_reasons > 0:
        errors.append(f"Found {blank_reasons} row(s) with blank reason.")

    # Confidence in [0.0, 1.0]
    conf_num = pd.to_numeric(df["confidence"], errors="coerce")
    bad_conf = int((conf_num.isna() | (conf_num < 0.0) | (conf_num > 1.0)).sum())
    if bad_conf > 0:
        errors.append(f"Found {bad_conf} row(s) with non-numeric or out-of-[0,1] confidence.")

    # Optional predicted_type check
    if require_predicted_type_valid and "predicted_type" in df.columns:
        bad_types = sorted(set(df["predicted_type"].unique()) - ALLOWED_PREDICTED_TYPES)
        if bad_types:
            errors.append(f"Invalid predicted_type value(s): {bad_types}")

    # Rank numeric in 1..20
    rank_num = pd.to_numeric(df["rank"], errors="coerce")
    non_int_ranks = int((rank_num.isna() | (rank_num % 1 != 0)).sum())
    if non_int_ranks > 0:
        errors.append(f"Found {non_int_ranks} row(s) with non-integer rank.")
    else:
        ranks_int = rank_num.astype(int)
        if int(((ranks_int < 1) | (ranks_int > 20)).sum()) > 0:
            errors.append("Found rank outside [1, 20].")

    # Duplicate (date, store_id, sku_id)
    dup_keys = int(df.duplicated(subset=["date", "store_id", "sku_id"]).sum())
    if dup_keys > 0:
        errors.append(f"Found {dup_keys} duplicate (date, store_id, sku_id) row(s).")

    # Per-(date, store_id) checks: <= 20 rows, consecutive ranks 1..n without gaps
    if non_int_ranks == 0:
        df_r = df.assign(_rank=rank_num.astype(int))
        grouped = df_r.groupby(["date", "store_id"], sort=False)["_rank"]
        oversized = 0
        gapped = 0
        for _key, series in grouped:
            vals = sorted(series.tolist())
            n = len(vals)
            if n > 20:
                oversized += 1
            if vals != list(range(1, n + 1)):
                gapped += 1
        if oversized > 0:
            errors.append(f"{oversized} (date, store_id) group(s) exceed 20 rows.")
        if gapped > 0:
            errors.append(f"{gapped} (date, store_id) group(s) lack gap-free ranks 1..n.")

    unique_dates = sorted(df["date"].unique().tolist())
    unique_stores = sorted(df["store_id"].unique().tolist())

    if not allow_partial:
        req_dates = (
            expected_dates
            if expected_dates is not None
            else _expected_date_range(OFFICIAL_TEST_START, OFFICIAL_TEST_END)
        )
        missing_dates = sorted(set(req_dates) - set(unique_dates))
        if missing_dates:
            errors.append(
                f"Missing {len(missing_dates)} expected date(s), first 5: {missing_dates[:5]}"
            )

        if expected_stores is not None:
            missing_stores = sorted(expected_stores - set(unique_stores))
            if missing_stores:
                errors.append(f"Missing {len(missing_stores)} expected store(s): {missing_stores}")
        elif expected_n_stores is not None and len(unique_stores) != expected_n_stores:
            errors.append(
                f"Expected {expected_n_stores} stores, found {len(unique_stores)}: {unique_stores}"
            )

        if not missing_dates and expected_stores is None:
            store_set = set(unique_stores)
        elif expected_stores is not None:
            store_set = expected_stores
        else:
            store_set = set()

        if store_set:
            present_pairs = set(zip(df["date"], df["store_id"], strict=True))
            expected_pairs = {(d, s) for d in req_dates for s in store_set}
            missing_pairs = sorted(expected_pairs - present_pairs)
            if missing_pairs:
                errors.append(
                    f"Missing {len(missing_pairs)} (date, store_id) list(s), first 5: "
                    f"{missing_pairs[:5]}"
                )

    stats: dict[str, object] = {
        "rows": len(df),
        "dates": len(unique_dates),
        "stores": len(unique_stores),
        "store_days": int(df[["date", "store_id"]].drop_duplicates().shape[0]),
        "date_min": unique_dates[0],
        "date_max": unique_dates[-1],
        "predicted_type_present": "predicted_type" in df.columns,
    }
    return len(errors) == 0, errors, stats


def main() -> int:
    """CLI entrypoint for submission format validation."""
    parser = argparse.ArgumentParser(description="Validate an R1 submission CSV.")
    parser.add_argument(
        "submission",
        type=Path,
        nargs="?",
        default=Path("submission/R1_predictions.csv"),
        help="Path to submission CSV (default: submission/R1_predictions.csv).",
    )
    parser.add_argument(
        "--store-master",
        type=Path,
        default=None,
        help="Optional store_master.csv to verify exact store ID coverage.",
    )
    parser.add_argument(
        "--n-stores",
        type=int,
        default=OFFICIAL_N_STORES,
        help="Expected store count when store_master is omitted (default: 25).",
    )
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="Allow subset of dates/stores (e.g., as-of truncation or dev/sample checks).",
    )
    args = parser.parse_args()

    exp_stores: set[str] | None = None
    if args.store_master is not None and args.store_master.is_file():
        sm_df = pd.read_csv(args.store_master, dtype=str, keep_default_na=False)
        exp_stores = {str(s).strip() for s in sm_df["store_id"] if str(s).strip()}

    ok, errors, stats = validate_submission_file(
        args.submission,
        expected_stores=exp_stores,
        expected_n_stores=args.n_stores,
        allow_partial=bool(args.allow_partial),
    )
    if not ok:
        print(f"VALIDATION FAILED for {args.submission}:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"VALIDATION PASSED: {args.submission} "
        f"(rows={stats['rows']}, store_days={stats['store_days']}, "
        f"stores={stats['stores']}, dates={stats['date_min']}..{stats['date_max']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
