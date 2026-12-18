"""Verify as-of parity across truncated copies of the observation table (Prompt 10B T3)."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from validate_submission import validate_submission_file  # noqa: E402

DEFAULT_TEST_CUTOFFS = ("2026-09-10", "2026-09-17", "2026-09-24")
DEFAULT_DEV_CUTOFF = "2026-07-15"
SAMPLE_CUTOFFS = ("2026-07-15", "2026-08-01", "2026-08-15")


def _run_submit_subprocess(
    *,
    repo_root: Path,
    data_dir: Path,
    out_dir: Path,
    dev_out_path: Path,
    use_sample: bool,
) -> None:
    cmd = [
        sys.executable,
        "-m",
        "cli.submit",
        "--data-dir",
        str(data_dir),
        "--out-dir",
        str(out_dir),
        "--no-eval",
    ]
    if use_sample:
        cmd.append("--sample")

    # cli.submit writes reports/R1_predictions_dev.csv by default unless isolated via
    # temporary wrapper invocation, keeping tracked reports/ untouched.
    if use_sample:
        proc = subprocess.run(  # noqa: S603
            cmd,
            cwd=str(repo_root / "server"),
            capture_output=True,
            text=True,
            check=False,
        )
    else:
        inline = (
            "from pathlib import Path; from cli.submit import run_submit; "
            f"run_submit(data_dir=Path({str(data_dir)!r}), "
            f"out_dir=Path({str(out_dir)!r}), "
            f"dev_output_path=Path({str(dev_out_path)!r}), "
            "run_official_eval=False)"
        )
        proc = subprocess.run(  # noqa: S603
            [sys.executable, "-c", inline],
            cwd=str(repo_root / "server"),
            capture_output=True,
            text=True,
            check=False,
        )
    if proc.returncode != 0:
        raise RuntimeError(f"cli.submit failed ({proc.returncode}):\n{proc.stdout}\n{proc.stderr}")


def _compare_csv_overlap(
    full_csv: Path,
    trunc_csv: Path,
    *,
    max_date_inclusive: str,
) -> tuple[int, int, list[dict[str, str]]]:
    """Compare overlapping rows on `date <= max_date_inclusive` cleanly."""
    full_df = pd.read_csv(full_csv, dtype=str, keep_default_na=False)
    trunc_df = pd.read_csv(trunc_csv, dtype=str, keep_default_na=False)

    f_sub = (
        full_df.loc[full_df["date"] <= max_date_inclusive]
        .sort_values(["date", "store_id", "rank", "sku_id"])
        .reset_index(drop=True)
    )
    t_sub = (
        trunc_df.loc[trunc_df["date"] <= max_date_inclusive]
        .sort_values(["date", "store_id", "rank", "sku_id"])
        .reset_index(drop=True)
    )

    if len(f_sub) != len(t_sub):
        return (
            len(t_sub),
            abs(len(f_sub) - len(t_sub))
            + max(len(f_sub), len(t_sub))
            - min(len(f_sub), len(t_sub)),
            [{"reason": f"Row count mismatch full={len(f_sub)} vs trunc={len(t_sub)}"}],
        )
    if list(f_sub.columns) != list(t_sub.columns):
        return len(t_sub), len(t_sub), [{"reason": "Column header mismatch"}]

    diff_mask = (f_sub != t_sub).any(axis=1)
    n_diff = int(diff_mask.sum())
    samples: list[dict[str, str]] = []
    if n_diff > 0:
        for idx in f_sub.index[diff_mask][:5]:
            samples.append(
                {
                    "date": str(f_sub.loc[idx, "date"]),
                    "store_id": str(f_sub.loc[idx, "store_id"]),
                    "full_sku": str(f_sub.loc[idx, "sku_id"]),
                    "trunc_sku": str(t_sub.loc[idx, "sku_id"]),
                }
            )
    return len(t_sub), n_diff, samples


def verify_asof_real(
    *,
    repo_root: Path,
    data_dir: Path,
    test_cutoffs: tuple[str, ...] = DEFAULT_TEST_CUTOFFS,
    dev_cutoff: str = DEFAULT_DEV_CUTOFF,
    out_json: Path | None = None,
) -> dict[str, Any]:
    """Run full-pack as-of verification on three test cutoffs + one dev cutoff."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    obs_pq = data_dir / "daily_sales_inventory.parquet"
    dev_truth_csv = data_dir / "dev_truth.csv"
    if not obs_pq.is_file():
        raise FileNotFoundError(f"Missing real observations parquet: {obs_pq}")

    full_test_csv = repo_root / "submission" / "R1_predictions.csv"
    full_dev_csv = repo_root / "reports" / "R1_predictions_dev.csv"
    if not full_test_csv.is_file() or not full_dev_csv.is_file():
        with tempfile.TemporaryDirectory() as full_tmp:
            _run_submit_subprocess(
                repo_root=repo_root,
                data_dir=data_dir,
                out_dir=Path(full_tmp),
                dev_out_path=Path(full_tmp) / "R1_predictions_dev.csv",
                use_sample=False,
            )
            full_test_csv = Path(full_tmp) / "R1_predictions.csv"
            full_dev_csv = Path(full_tmp) / "R1_predictions_dev.csv"
            return _execute_real_cutoffs(
                repo_root=repo_root,
                data_dir=data_dir,
                full_test_csv=full_test_csv,
                full_dev_csv=full_dev_csv,
                obs_pq=obs_pq,
                dev_truth_csv=dev_truth_csv,
                test_cutoffs=test_cutoffs,
                dev_cutoff=dev_cutoff,
                out_json=out_json,
                pq=pq,
                pc=pc,
            )

    return _execute_real_cutoffs(
        repo_root=repo_root,
        data_dir=data_dir,
        full_test_csv=full_test_csv,
        full_dev_csv=full_dev_csv,
        obs_pq=obs_pq,
        dev_truth_csv=dev_truth_csv,
        test_cutoffs=test_cutoffs,
        dev_cutoff=dev_cutoff,
        out_json=out_json,
        pq=pq,
        pc=pc,
    )


def _execute_real_cutoffs(
    *,
    repo_root: Path,
    data_dir: Path,
    full_test_csv: Path,
    full_dev_csv: Path,
    obs_pq: Path,
    dev_truth_csv: Path,
    test_cutoffs: tuple[str, ...],
    dev_cutoff: str,
    out_json: Path | None,
    pq: Any,
    pc: Any,
) -> dict[str, Any]:
    table = pq.read_table(obs_pq)
    date_strs = pc.strftime(table["date"], format="%Y-%m-%d")

    truth_df = (
        pd.read_csv(dev_truth_csv, dtype=str, keep_default_na=False)
        if dev_truth_csv.is_file()
        else pd.DataFrame()
    )
    static_files = (
        "store_master.csv",
        "sku_master.csv",
        "promotion_calendar.csv",
        "holiday_calendar.csv",
        "dev_labels.csv",
    )

    checks: list[dict[str, Any]] = []
    all_specs: list[tuple[str, str]] = [("test", c) for c in test_cutoffs] + [("dev", dev_cutoff)]

    for window_kind, cutoff_str in all_specs:
        cutoff_d = date.fromisoformat(cutoff_str)
        expected_max_d = (cutoff_d + timedelta(days=1)).isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            trunc_data = tmp_path / "data"
            trunc_out = tmp_path / "out"
            trunc_data.mkdir(parents=True, exist_ok=True)
            trunc_out.mkdir(parents=True, exist_ok=True)

            for fname in static_files:
                src = data_dir / fname
                if src.is_file():
                    shutil.copy2(src, trunc_data / fname)

            if not truth_df.empty:
                truth_cut = (cutoff_d - timedelta(days=1)).isoformat()
                t_trunc = truth_df.loc[truth_df["date"] <= truth_cut]
                t_trunc.to_csv(trunc_data / "dev_truth.csv", index=False)

            mask = pc.less_equal(date_strs, cutoff_str)
            pq.write_table(table.filter(mask), trunc_data / "daily_sales_inventory.parquet")

            trunc_dev_csv = tmp_path / "R1_predictions_dev.csv"
            _run_submit_subprocess(
                repo_root=repo_root,
                data_dir=trunc_data,
                out_dir=trunc_out,
                dev_out_path=trunc_dev_csv,
                use_sample=False,
            )

            if window_kind == "dev":
                full_asof_csv = tmp_path / "full_asof_dev.csv"
                inline_asof = (
                    "from datetime import date; from pathlib import Path; "
                    "from cli.submit import run_submit; "
                    f"run_submit(data_dir=Path({str(data_dir)!r}), "
                    f"out_dir=Path({str(tmp_path)!r}), "
                    f"dev_output_path=Path({str(full_asof_csv)!r}), "
                    f"as_of_date=date.fromisoformat({cutoff_str!r}), "
                    "run_official_eval=False)"
                )
                proc_f = subprocess.run(  # noqa: S603
                    [sys.executable, "-c", inline_asof],
                    cwd=str(repo_root / "server"),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if proc_f.returncode != 0:
                    raise RuntimeError(f"as_of reference failed: {proc_f.stderr}")
                full_csv = full_asof_csv
            else:
                full_csv = full_test_csv

            trunc_csv = trunc_out / "R1_predictions.csv" if window_kind == "test" else trunc_dev_csv

            ok_fmt, errs, _stats = validate_submission_file(trunc_csv, allow_partial=True)
            checked_rows, diff_rows, sample_diffs = _compare_csv_overlap(
                full_csv, trunc_csv, max_date_inclusive=expected_max_d
            )
            checks.append(
                {
                    "window": window_kind,
                    "data_cutoff_date": cutoff_str,
                    "expected_emitted_through": expected_max_d,
                    "format_valid": ok_fmt,
                    "format_errors": errs,
                    "rows_compared": checked_rows,
                    "differing_rows": diff_rows,
                    "sample_diffs": sample_diffs,
                    "passed": ok_fmt and checked_rows > 0 and diff_rows == 0,
                }
            )

    total_diff = sum(int(c["differing_rows"]) for c in checks)
    all_passed = all(bool(c["passed"]) for c in checks)
    payload: dict[str, Any] = {
        "dataset": "R1 official synthetic pack",
        "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "PASSED" if all_passed else "FAILED",
        "total_differing_rows": total_diff,
        "checks": checks,
    }
    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def verify_asof_sample(
    *,
    repo_root: Path,
    samples_dir: Path | None = None,
    cutoffs: tuple[str, ...] = SAMPLE_CUTOFFS,
    out_json: Path | None = None,
) -> dict[str, Any]:
    """Run CI-safe fast as-of verification on the committed synthetic sample."""
    resolved_samples = samples_dir if samples_dir is not None else repo_root / "data" / "samples"
    obs_df = pd.read_csv(
        resolved_samples / "observations_sample.csv", dtype=str, keep_default_na=False
    )
    truth_df = pd.read_csv(resolved_samples / "truth_sample.csv", dtype=str, keep_default_na=False)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        checks: list[dict[str, Any]] = []
        for idx, cutoff_str in enumerate(cutoffs):
            cutoff_d = date.fromisoformat(cutoff_str)
            expected_max_d = (cutoff_d + timedelta(days=1)).isoformat()
            full_asof_out = tmp_path / f"full_asof_{idx}"
            full_asof_out.mkdir(parents=True, exist_ok=True)
            inline_asof = (
                "from datetime import date; from pathlib import Path; "
                "from cli.submit import run_submit; "
                f"run_submit(data_dir=Path({str(resolved_samples)!r}), "
                f"samples_dir=Path({str(resolved_samples)!r}), "
                f"out_dir=Path({str(full_asof_out)!r}), "
                "use_sample=True, "
                f"as_of_date=date.fromisoformat({cutoff_str!r}), "
                "run_official_eval=False)"
            )
            proc_f = subprocess.run(  # noqa: S603
                [sys.executable, "-c", inline_asof],
                cwd=str(repo_root / "server"),
                capture_output=True,
                text=True,
                check=False,
            )
            if proc_f.returncode != 0:
                raise RuntimeError(f"sample as_of reference failed: {proc_f.stderr}")
            full_csv = full_asof_out / "submission_sample.csv"
            t_dir = tmp_path / f"trunc_{idx}"
            t_out = tmp_path / f"out_{idx}"
            t_dir.mkdir(parents=True, exist_ok=True)
            t_out.mkdir(parents=True, exist_ok=True)
            for fname in ("stores_sample.csv", "skus_sample.csv"):
                src = resolved_samples / fname
                if src.is_file():
                    shutil.copy2(src, t_dir / fname)

            obs_df.loc[obs_df["date"] <= cutoff_str].to_csv(
                t_dir / "observations_sample.csv", index=False
            )
            truth_cut = (cutoff_d - timedelta(days=1)).isoformat()
            truth_df.loc[truth_df["date"] <= truth_cut].to_csv(
                t_dir / "truth_sample.csv", index=False
            )

            _run_submit_subprocess(
                repo_root=repo_root,
                data_dir=t_dir,
                out_dir=t_out,
                dev_out_path=tmp_path / "unused_dev.csv",
                use_sample=True,
            )
            trunc_csv = t_out / "submission_sample.csv"
            ok_fmt, errs, _stats = validate_submission_file(
                trunc_csv, expected_n_stores=3, allow_partial=True
            )
            checked_rows, diff_rows, sample_diffs = _compare_csv_overlap(
                full_csv, trunc_csv, max_date_inclusive=expected_max_d
            )
            checks.append(
                {
                    "window": "synthetic_sample",
                    "data_cutoff_date": cutoff_str,
                    "expected_emitted_through": expected_max_d,
                    "format_valid": ok_fmt,
                    "format_errors": errs,
                    "rows_compared": checked_rows,
                    "differing_rows": diff_rows,
                    "sample_diffs": sample_diffs,
                    "passed": ok_fmt and checked_rows > 0 and diff_rows == 0,
                }
            )

    total_diff = sum(int(c["differing_rows"]) for c in checks)
    all_passed = all(bool(c["passed"]) for c in checks)
    payload: dict[str, Any] = {
        "dataset": "committed synthetic CI sample",
        "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "PASSED" if all_passed else "FAILED",
        "total_differing_rows": total_diff,
        "checks": checks,
    }
    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> int:
    """CLI entrypoint for `verify_asof.py`."""
    parser = argparse.ArgumentParser(description="Verify strict as-of submission invariance.")
    parser.add_argument(
        "--sample", action="store_true", help="Run fast CI check on synthetic sample."
    )
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    if args.sample:
        out_p = (
            args.out if args.out is not None else REPO_ROOT / "reports" / "asof_check_sample.json"
        )
        res = verify_asof_sample(repo_root=REPO_ROOT, samples_dir=args.data_dir, out_json=out_p)
    else:
        sys.path.insert(0, str(REPO_ROOT / "server"))
        from app.settings import resolve_r1_data_dir

        d_dir = args.data_dir if args.data_dir is not None else resolve_r1_data_dir()
        out_p = args.out if args.out is not None else REPO_ROOT / "reports" / "asof_check.json"
        res = verify_asof_real(repo_root=REPO_ROOT, data_dir=d_dir, out_json=out_p)

    print(
        f"AS-OF VERIFICATION {res['status']} ({res['dataset']}): "
        f"total_differing_rows={res['total_differing_rows']}"
    )
    for chk in res["checks"]:
        print(
            f"  - [{chk['window']}] cutoff={chk['data_cutoff_date']} "
            f"through={chk['expected_emitted_through']} "
            f"rows={chk['rows_compared']} diff={chk['differing_rows']} "
            f"passed={chk['passed']}"
        )
    return 0 if res["status"] == "PASSED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
