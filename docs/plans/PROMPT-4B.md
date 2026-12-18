# Plan — Prompt 4B: Walking skeleton

1. Record the provisional submission schema in `docs/adr/0005-provisional-submission-format.md` and `server/config/submission_format.yaml` so export columns are config-driven (`T1`).
2. Implement pure, causal `server/engine/baseline.py` (past-only rate with weekday factor, recorded silent days, stock-out immunity, missing != zero, <= 20 per store-day) (`T2`).
3. Implement `server/engine/evaluation/local_scorer.py` computing `precision@20` per store-day and `recall` (`T7`).
4. Add `save_candidates` / `list_candidate_dates` to repository layer (`base.py`, `sqlite.py`) and implement `server/cli/detect_basic.py` (`T3`).
5. Implement `server/cli/submit.py` (`make submit` and `make submit-sample`) writing `reports/submission.csv` and invoking `data/raw/evaluate.py` if present or `local_scorer.py` (`T6`, `T7`).
6. Add `GET /v1/stores/{store_id}/daily-list` behind a stub auth dependency (`stub_auth.py`), `daily_list_service.py`, `daily_list.py` router, `/api` rewrite in `web/next.config.ts`, and plain `web/app/skeleton/page.tsx` (`T4`, `T5`).
7. Wire `Makefile`, add `make submit-sample` to `.github/workflows/ci.yml`, add `server/tests/integration/test_skeleton.py`, and run all lint, typecheck, and test gates (`T8`, `T9`).
