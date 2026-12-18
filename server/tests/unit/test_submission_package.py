"""Tests for Prompt 10B submission validator, as-of verifier, and packager scripts."""

from __future__ import annotations

import csv
import importlib.util
import shutil
import subprocess
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pytest


def _load_script_module(script_name: str):  # type: ignore[no-untyped-def]
    repo_root = Path(__file__).resolve().parents[3]
    script_path = repo_root / "scripts" / script_name
    spec = importlib.util.spec_from_file_location(script_path.stem, script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[script_path.stem] = mod
    spec.loader.exec_module(mod)
    return mod


def _write_valid_submission(csv_path: Path, *, n_stores: int = 25, n_days: int = 28) -> None:
    start = date(2026, 9, 3)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        w = csv.writer(handle)
        w.writerow(["date", "store_id", "sku_id", "rank", "confidence", "reason", "predicted_type"])
        for d_off in range(n_days):
            d_str = (start + timedelta(days=d_off)).isoformat()
            for s_idx in range(n_stores):
                sid = f"STR-{s_idx:03d}"
                for r in range(1, 21):
                    w.writerow(
                        [
                            d_str,
                            sid,
                            f"SKU-{r:04d}",
                            str(r),
                            "0.5000",
                            f"No sales for {r + 1} days; system shows 5 units",
                            "phantom" if r <= 5 else "",
                        ]
                    )


def test_validate_submission_accepts_valid_and_rejects_violations(tmp_path: Path) -> None:
    """Validator passes full 25x28 fixture and catches blanks, duplicates, rank gaps, and bounds."""
    val_mod = _load_script_module("validate_submission.py")
    valid_csv = tmp_path / "valid.csv"
    _write_valid_submission(valid_csv)

    ok, errs, stats = val_mod.validate_submission_file(valid_csv)
    assert ok, errs
    assert stats["rows"] == 25 * 28 * 20
    assert stats["store_days"] == 25 * 28

    # Missing store-day / incomplete coverage fails
    short_csv = tmp_path / "short.csv"
    _write_valid_submission(short_csv, n_stores=24)
    ok_s, errs_s, _ = val_mod.validate_submission_file(short_csv)
    assert not ok_s
    assert any("Expected 25 stores" in e for e in errs_s)

    # Duplicate SKU + blank reason + confidence out of bounds + invalid type + rank gap
    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text(
        "date,store_id,sku_id,rank,confidence,reason,predicted_type\n"
        "2026-09-03,STR-000,SKU-0001,1,1.25,,bogus_type\n"
        "2026-09-03,STR-000,SKU-0001,3,0.40,Valid reason,phantom\n",
        encoding="utf-8",
    )
    ok_b, errs_b, _ = val_mod.validate_submission_file(bad_csv, allow_partial=True)
    assert not ok_b
    joined = "\n".join(errs_b)
    assert "blank reason" in joined
    assert "confidence" in joined
    assert "Invalid predicted_type" in joined
    assert "duplicate" in joined
    assert "gap-free ranks" in joined


def _git_init_and_commit(repo_dir: Path) -> None:
    git_bin = shutil.which("git") or "git"
    subprocess.run([git_bin, "init"], cwd=str(repo_dir), check=True, capture_output=True)  # noqa: S603
    subprocess.run(  # noqa: S603
        [git_bin, "config", "user.email", "ci@example.com"],
        cwd=str(repo_dir),
        check=True,
        capture_output=True,
    )
    subprocess.run(  # noqa: S603
        [git_bin, "config", "user.name", "CI"],
        cwd=str(repo_dir),
        check=True,
        capture_output=True,
    )
    subprocess.run(  # noqa: S603
        [git_bin, "add", "-f", "."], cwd=str(repo_dir), check=True, capture_output=True
    )
    subprocess.run(  # noqa: S603
        [git_bin, "commit", "-m", "fixture"],
        cwd=str(repo_dir),
        check=True,
        capture_output=True,
    )


def test_package_submission_layout_and_safety_guards(tmp_path: Path) -> None:
    """Packager builds compliant zip under FULL_CODE/ and rejects forbidden files or missing CSV."""
    pkg_mod = _load_script_module("package_submission.py")

    # 1. Valid committed repo -> clean zip layout with README, submission/, .gitignore, FULL_CODE/
    ok_repo = tmp_path / "ok_repo"
    ok_repo.mkdir()
    (ok_repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    (ok_repo / ".gitignore").write_text("data/raw/*\nmodels/\n.env\n", encoding="utf-8")
    (ok_repo / "server" / "cli").mkdir(parents=True)
    (ok_repo / "server" / "cli" / "submit.py").write_text("# code\n", encoding="utf-8")
    _write_valid_submission(ok_repo / "submission" / "R1_predictions.csv")
    _git_init_and_commit(ok_repo)

    # Create untracked forbidden files locally; git archive MUST exclude them
    (ok_repo / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (ok_repo / "models").mkdir()
    (ok_repo / "models" / "m.json").write_text("{}\n", encoding="utf-8")

    zip_path, entries, size_b = pkg_mod.build_submission_zip(repo_root=ok_repo, team_id="TeamX")
    assert zip_path.name == "TeamX_R1.zip"
    assert size_b > 0
    top_roots = {e.split("/", 1)[0] for e in entries}
    assert top_roots == {"README.md", ".gitignore", "submission", "FULL_CODE"}
    assert "FULL_CODE/server/cli/submit.py" in entries
    assert not any(".env" in e or "models/" in e for e in entries)
    with zipfile.ZipFile(zip_path, "r") as zf:
        assert "submission/R1_predictions.csv" in zf.namelist()

    # 2. Forbidden committed file (.env) must be refused
    bad_repo = tmp_path / "bad_repo"
    bad_repo.mkdir()
    (bad_repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    (bad_repo / ".env").write_text("LEAK=1\n", encoding="utf-8")
    _write_valid_submission(bad_repo / "submission" / "R1_predictions.csv")
    _git_init_and_commit(bad_repo)
    with pytest.raises(ValueError, match="forbidden committed files"):
        pkg_mod.build_submission_zip(repo_root=bad_repo, team_id="TeamX")

    # 3. Missing submission file must be refused
    no_sub_repo = tmp_path / "no_sub_repo"
    no_sub_repo.mkdir()
    (no_sub_repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    _git_init_and_commit(no_sub_repo)
    with pytest.raises(FileNotFoundError, match="missing in HEAD"):
        pkg_mod.build_submission_zip(repo_root=no_sub_repo, team_id="TeamX")


def test_verify_asof_sample_reports_zero_diff(tmp_path: Path) -> None:
    """Fast CI sample as-of verifier passes with 0 differing rows."""
    asof_mod = _load_script_module("verify_asof.py")
    repo_root = Path(__file__).resolve().parents[3]
    out_json = tmp_path / "asof_sample.json"
    res = asof_mod.verify_asof_sample(
        repo_root=repo_root,
        cutoffs=("2026-07-15", "2026-08-15"),
        out_json=out_json,
    )
    assert out_json.is_file()
    assert res["status"] == "PASSED"
    assert res["total_differing_rows"] == 0
