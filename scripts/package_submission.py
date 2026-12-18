"""Package the official submission zip (`dist/<team-id>_R1.zip`) from committed git HEAD."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from validate_submission import validate_submission_file  # noqa: E402

TOP_LEVEL_KEEP = {"README.md", "submission", ".gitignore", "LICENSE"}
FORBIDDEN_PREFIXES = (".env", "models/", ".venv/", "node_modules/", "dist/")
MAX_ZIP_BYTES = 100 * 1024 * 1024  # 100 MB limit


def _find_forbidden_entries(rel_paths: list[str]) -> list[str]:
    bad: list[str] = []
    for raw in rel_paths:
        norm = raw.replace("\\", "/").removeprefix("./")
        if not norm:
            continue
        parts = norm.split("/")
        if (
            parts[0] in {"models", ".venv", "node_modules", "dist"}
            or (parts[0].startswith(".env") and parts[0] != ".env.example")
            or any(seg in {"node_modules", ".venv"} for seg in parts)
        ):
            bad.append(norm)
            continue
        if norm.startswith("data/raw/") and norm != "data/raw/.gitkeep":
            bad.append(norm)
            continue
        if norm.startswith("data/raw_store/") and norm != "data/raw_store/.gitkeep":
            bad.append(norm)
            continue
        if norm.startswith("data/parquet/") and norm != "data/parquet/.gitkeep":
            bad.append(norm)
            continue
        if any(norm == p.rstrip("/") for p in FORBIDDEN_PREFIXES):
            bad.append(norm)
    return sorted(set(bad))


def build_submission_zip(
    *,
    repo_root: Path,
    team_id: str,
    ref: str = "HEAD",
    out_dir: Path | None = None,
    n_stores: int = 25,
    expected_dates: list[str] | None = None,
) -> tuple[Path, list[str], int]:
    """Create `dist/<team-id>_R1.zip` strictly from `git archive <ref>` cleanly.

    Returns `(zip_path, zip_entries, zip_size_bytes)`.
    """
    clean_team = team_id.strip()
    if not clean_team:
        raise ValueError("team_id must be non-empty")

    dest_dir = out_dir if out_dir is not None else repo_root / "dist"
    dest_dir.mkdir(parents=True, exist_ok=True)
    zip_path = dest_dir / f"{clean_team}_R1.zip"

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        tar_path = tmp_path / "archive.tar"
        extract_dir = tmp_path / "extracted"
        pkg_dir = tmp_path / "package"
        extract_dir.mkdir(parents=True, exist_ok=True)
        pkg_dir.mkdir(parents=True, exist_ok=True)

        proc = subprocess.run(  # noqa: S603
            ["git", "archive", "--format=tar", f"--output={tar_path}", ref],  # noqa: S607
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"git archive failed ({proc.returncode}): {proc.stderr.strip()}")

        with tarfile.open(tar_path, "r") as tf:
            tf.extractall(extract_dir, filter="data")

        all_rel = [
            p.relative_to(extract_dir).as_posix() for p in extract_dir.rglob("*") if p.is_file()
        ]
        forbidden = _find_forbidden_entries(all_rel)
        if forbidden:
            raise ValueError(
                f"Refusing package: forbidden committed files present: {forbidden[:10]}"
            )

        sub_file = extract_dir / "submission" / "R1_predictions.csv"
        if not sub_file.is_file():
            raise FileNotFoundError(
                "Refusing package: submission/R1_predictions.csv missing in HEAD"
            )

        ok_sub, errs, _stats = validate_submission_file(
            sub_file,
            expected_dates=expected_dates,
            expected_n_stores=n_stores,
        )
        if not ok_sub:
            raise ValueError(
                "Refusing package: submission/R1_predictions.csv failed validation: "
                + "; ".join(errs)
            )

        full_code_dir = pkg_dir / "FULL_CODE"
        full_code_dir.mkdir(parents=True, exist_ok=True)
        for item in sorted(extract_dir.iterdir(), key=lambda p: p.name):
            target_parent = pkg_dir if item.name in TOP_LEVEL_KEEP else full_code_dir
            dest = target_parent / item.name
            if item.is_dir():
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)

        if zip_path.exists():
            zip_path.unlink()
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            files_sorted = sorted(p for p in pkg_dir.rglob("*") if p.is_file())
            for fp in files_sorted:
                arcname = fp.relative_to(pkg_dir).as_posix()
                zf.write(fp, arcname)

    zip_size = zip_path.stat().st_size
    if zip_size > MAX_ZIP_BYTES:
        zip_path.unlink(missing_ok=True)
        raise ValueError(f"Archive size {zip_size / (1024 * 1024):.2f} MB exceeds 100 MB limit.")

    with zipfile.ZipFile(zip_path, "r") as zf:
        entries = sorted(zf.namelist())
    return zip_path, entries, zip_size


def _format_zip_tree(entries: list[str]) -> str:
    top_files = [e for e in entries if "/" not in e]
    sub_files = [e for e in entries if e.startswith("submission/")]
    fc_subdirs = sorted(
        {e.split("/")[1] for e in entries if e.startswith("FULL_CODE/") and e.count("/") >= 2}
    )
    fc_files = [e for e in entries if e.startswith("FULL_CODE/") and e.count("/") == 1]

    lines = ["Archive root layout:"]
    for f in top_files:
        lines.append(f"  {f}")
    lines.append("  submission/")
    for f in sub_files:
        lines.append(f"    {f.split('/', 1)[1]}")
    lines.append("  FULL_CODE/")
    for f in fc_files:
        lines.append(f"    {f.split('/', 1)[1]}")
    for d in fc_subdirs:
        cnt = sum(1 for e in entries if e.startswith(f"FULL_CODE/{d}/"))
        lines.append(f"    {d}/ ({cnt} files)")
    return "\n".join(lines)


def main() -> int:
    """CLI entrypoint for official submission packaging."""
    parser = argparse.ArgumentParser(description="Build dist/<team-id>_R1.zip from git HEAD.")
    parser.add_argument(
        "--team-id", required=True, help="Official Team ID prefix for zip filename."
    )
    parser.add_argument("--ref", default="HEAD", help="Git ref to archive (default: HEAD).")
    parser.add_argument(
        "--out-dir", type=Path, default=None, help="Output directory (default: dist/)."
    )
    args = parser.parse_args()

    try:
        zip_path, entries, size_bytes = build_submission_zip(
            repo_root=REPO_ROOT,
            team_id=args.team_id,
            ref=args.ref,
            out_dir=args.out_dir,
        )
    except Exception as exc:
        print(f"PACKAGE FAILED: {exc}", file=sys.stderr)
        return 1

    print(f"PACKAGE BUILT: {zip_path} ({size_bytes / (1024 * 1024):.2f} MB, {len(entries)} files)")
    print(_format_zip_tree(entries))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
