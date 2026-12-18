"""Subprocess wrapper around unmodified `data/raw/evaluate.py` (Prompt 9 T1)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class OfficialEvalReport:
    """Structured output parsed from official `evaluate.py` JSON and stdout."""

    primary_score: float
    ceiling_precision_at_20: float
    row_recall: float
    episode_recall: float
    share_of_flags_on_delisted: float
    type_accuracy: float | None
    type_accuracy_n_rows: int
    n_store_days_scored: int
    n_dates: int
    n_stores: int
    n_store_days_missing: int
    n_hits: int
    n_positive_rows_in_truth: int
    n_positive_episodes_in_truth: int
    n_submitted_rows_scored: int
    n_submitted_rows_ignored: int
    precision_at_20_by_date: dict[str, float]
    precision_at_20_by_store: dict[str, float]
    type_accuracy_by_true_type: dict[str, float]
    stdout: str
    raw_json: dict[str, Any]


def parse_official_stdout(stdout: str) -> dict[str, Any]:
    """Parse printed metrics from unmodified `evaluate.py` stdout."""
    parsed: dict[str, Any] = {}
    sd_m = re.search(
        r"Scored store-days\s*:\s*(\d+)\s*\((\d+)\s+dates\s+x\s+(\d+)\s+stores\)", stdout
    )
    if sd_m:
        parsed["n_store_days_scored"] = int(sd_m.group(1))
        parsed["n_dates"] = int(sd_m.group(2))
        parsed["n_stores"] = int(sd_m.group(3))
    p_m = re.search(r"PRIMARY\s+precision@\d+\s*:\s*([0-9.]+)", stdout)
    if p_m:
        parsed["primary_score"] = float(p_m.group(1))
    c_m = re.search(r"best possible \(ceiling\)\s*:\s*([0-9.]+)", stdout)
    if c_m:
        parsed["ceiling_precision_at_20"] = float(c_m.group(1))
    rr_m = re.search(r"Row recall\s*:\s*([0-9.]+)\s*\((\d+)\s+of\s+(\d+)\s+positive rows\)", stdout)
    if rr_m:
        parsed["row_recall"] = float(rr_m.group(1))
        parsed["n_hits"] = int(rr_m.group(2))
        parsed["n_positive_rows_in_truth"] = int(rr_m.group(3))
    er_m = re.search(r"Episode recall\s*:\s*([0-9.]+)\s*\(of\s+(\d+)\s+positive episodes\)", stdout)
    if er_m:
        parsed["episode_recall"] = float(er_m.group(1))
        parsed["n_positive_episodes_in_truth"] = int(er_m.group(2))
    dl_m = re.search(r"Flags spent on delisted\s*:\s*([0-9.]+)", stdout)
    if dl_m:
        parsed["share_of_flags_on_delisted_decoys"] = float(dl_m.group(1))
    ta_m = re.search(r"Stretch type accuracy\s*:\s*([0-9.]+|None)\s*\(n=(\d+)\)", stdout)
    if ta_m:
        parsed["type_accuracy"] = None if ta_m.group(1) == "None" else float(ta_m.group(1))
        parsed["type_accuracy_n_rows"] = int(ta_m.group(2))
    return parsed


def run_official_evaluate(
    *,
    submission_path: Path,
    truth_path: Path,
    evaluate_script: Path,
    out_json_path: Path | None = None,
) -> OfficialEvalReport:
    """Invoke `data/raw/evaluate.py` unmodified via subprocess and parse stdout + score JSON."""
    if not evaluate_script.is_file():
        raise FileNotFoundError(f"Official evaluate.py not found: {evaluate_script}")
    if not submission_path.is_file():
        raise FileNotFoundError(f"Submission CSV not found: {submission_path}")
    if not truth_path.is_file():
        raise FileNotFoundError(f"Truth CSV not found: {truth_path}")

    if out_json_path is not None:
        out_json_path.parent.mkdir(parents=True, exist_ok=True)
        return _invoke_eval(submission_path, truth_path, evaluate_script, out_json_path)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_json = Path(tmp_dir) / "score.json"
        return _invoke_eval(submission_path, truth_path, evaluate_script, tmp_json)


def _invoke_eval(
    submission_path: Path,
    truth_path: Path,
    evaluate_script: Path,
    out_json_path: Path,
) -> OfficialEvalReport:
    proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(evaluate_script),
            "--submission",
            str(submission_path),
            "--truth",
            str(truth_path),
            "--out",
            str(out_json_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Official evaluate.py exited {proc.returncode}: {proc.stdout}\n{proc.stderr}"
        )

    raw_json: dict[str, Any] = json.loads(out_json_path.read_text(encoding="utf-8"))
    stdout_parsed = parse_official_stdout(proc.stdout)
    # Verify stdout summary agrees with JSON headline to rounding precision
    if "primary_score" in stdout_parsed:
        diff = abs(float(stdout_parsed["primary_score"]) - float(raw_json["primary_score"]))
        if diff > 1e-3:
            raise RuntimeError(
                f"Official evaluate.py stdout/JSON mismatch: {stdout_parsed['primary_score']} "
                f"vs {raw_json['primary_score']}"
            )

    raw_ta = raw_json.get("type_accuracy")
    return OfficialEvalReport(
        primary_score=float(raw_json["primary_score"]),
        ceiling_precision_at_20=float(raw_json["ceiling_precision_at_20"]),
        row_recall=float(raw_json.get("row_recall") or 0.0),
        episode_recall=float(raw_json.get("episode_recall") or 0.0),
        share_of_flags_on_delisted=float(raw_json.get("share_of_flags_on_delisted_decoys") or 0.0),
        type_accuracy=float(raw_ta) if raw_ta is not None else None,
        type_accuracy_n_rows=int(raw_json.get("type_accuracy_n_rows", 0)),
        n_store_days_scored=int(raw_json["n_store_days_scored"]),
        n_dates=int(raw_json["n_dates"]),
        n_stores=int(raw_json["n_stores"]),
        n_store_days_missing=int(raw_json["n_store_days_missing"]),
        n_hits=int(raw_json["n_hits"]),
        n_positive_rows_in_truth=int(raw_json["n_positive_rows_in_truth"]),
        n_positive_episodes_in_truth=int(raw_json["n_positive_episodes_in_truth"]),
        n_submitted_rows_scored=int(raw_json["n_submitted_rows_scored"]),
        n_submitted_rows_ignored=int(raw_json["n_submitted_rows_ignored_out_of_scope"]),
        precision_at_20_by_date={
            str(k): float(v) for k, v in raw_json.get("precision_at_20_by_date", {}).items()
        },
        precision_at_20_by_store={
            str(k): float(v) for k, v in raw_json.get("precision_at_20_by_store", {}).items()
        },
        type_accuracy_by_true_type={
            str(k): float(v) for k, v in raw_json.get("type_accuracy_by_true_type", {}).items()
        },
        stdout=proc.stdout,
        raw_json=raw_json,
    )
