# Plan: PROMPT 10B — Official Submission Package, As-Of Proof & Judge README

1. Inspect `Makefile`, `cli/submit.py`, `docs/SCORER.md`, `CI.md`, `.gitignore`, `README.md`, and `data/raw/README.md`.
2. Add `--out-dir` to `server/cli/submit.py` (with `--data-dir` and `--as-of YYYY-MM-DD`, auto-resolving both `RAW_DATA_DIR` and `R1_predictions.csv` output) so the one-line reproduce command works from any fresh clone/unzip.
3. Write `scripts/validate_submission.py` (format, 25 stores x 28 dates coverage, non-blank reasons, `0..1` confidence, valid `predicted_type`, unique ranks `1..n` without gaps, zero duplicate keys) and verify both test and dev predictions via `evaluate.py`.
4. Write `scripts/verify_asof.py` testing cut-offs `2026-09-10`, `2026-09-17`, `2026-09-24` + dev cut-off cleanly -> `reports/asof_check.json` (plus fast CI `--sample` mode).
5. Write `scripts/package_submission.py --team-id ...` using `git archive` into `FULL_CODE/`, verifying forbidden paths absent, running validator, capping size `< 100 MB`, writing `dist/<team-id>_R1.zip`, and printing the zip tree.
6. Rewrite top-level `README.md` for judges (correct `FULL_CODE/` paths, Windows/Linux commands, measured dev numbers, list behaviour, limits, AI declaration).
7. Add CI target/job (`asof-sample` + validator/packager unit tests in `server/tests/unit/test_submission_package.py`), update `CI.md`, run fresh-clone dry-run + `verify-real` + full local CI gate.
