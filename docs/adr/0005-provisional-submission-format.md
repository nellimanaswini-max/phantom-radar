# ADR 0005: Provisional Submission Format (`reports/submission.csv`)

- **Status:** Provisional (pending `data/raw/evaluate.py` and official dataset release)
- **Date:** 2026-12-17
- **Context:** `docs/problem_statement.md` specifies the expected ranked daily output conceptually (*store, SKU, confidence, and a one-line reason in plain English*, evaluated by `precision@20` per store-day plus `recall`, with a stretch goal to distinguish `phantom` / `misplaced` / `delisted`). However, `data/raw/evaluate.py` is not yet present, so exact CSV header names and CLI flags remain `UNKNOWN` (`docs/SCORER.md`).

## Decision

1. Use CSV (`reports/submission.csv`, UTF-8, LF) as the provisional submission format with configurable column mapping defined in `server/config/submission_format.yaml`.
2. Provisional column order and names:
   - `date` (ISO `YYYY-MM-DD`)
   - `store_id` (store identifier)
   - `sku_id` (SKU identifier)
   - `rank` (1-based integer rank within `(date, store_id)`, `1 <= rank <= 20`)
   - `confidence` (float suspicion score in `[0.0, 1.0]`, 6 decimal places)
   - `reason` (one-line plain-English template explanation, CSV-formula-neutralised)
   - `type` (`phantom` / `misplaced` / `delisted_or_range` / `demand_drop` / `data_gap` / `insufficient_evidence`)
3. Never treat these provisional column names as officially verified. Update `server/config/submission_format.yaml` and `docs/SCORER.md` once `data/raw/evaluate.py` arrives.

## Consequences

- `make submit` and CI (`make submit-sample`) run end-to-end immediately on synthetic data and `server/engine/evaluation/local_scorer.py`.
- Adjusting exported column names, order, or inclusion for `evaluate.py` requires editing `server/config/submission_format.yaml` only, not engine or API code.
