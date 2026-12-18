# Plan: PROMPT 7A — Systemic Router (Pillar P1)

1. Read `orm.py`, `models.py`, `base.py`, `sqlite.py`, `optimise.py`, `pipeline.py`, `detect_basic.py`, `submit.py`, `backtest.py`.
2. Add `systemic_*` config thresholds & `systemic_router_enabled` switch to `server/engine/config.py`.
3. Create pure causal `server/engine/systemic.py`: track stocking stores per `(day, sku)` strictly `< D`, high-suspicion share among stocking stores, streak duration, early-window threshold calibration (`< cutoff_date`, no dev labels), and `SystemicIssueCandidate` construction with affected stores, onset date, and combined lost units.
4. Update `optimise.py`, `pipeline.py`, and `learned.py` filtering so `systemic_router_enabled=True` excludes systemic SKUs from store lists cleanly.
5. Add `replace_systemic_issues_for_source` to `base.py`/`sqlite.py` and wire `detect_basic.py`, `submit.py`, and `backtest.py` (including on/off ablation in backtest report; default `systemic_router_enabled` from earlier-window ablation).
6. Add `server/tests/unit/test_systemic.py` verifying exclusion from store lists, single-store immunity, and few-store stocking denominator; run `pytest`, `make backtest`, and full `make ci` gate.
