# PROMPT 7 Plan — Evidence, typology and reasons

1. Add Prompt 7 feature & typology thresholds to `server/engine/config.py`; extend `ChainSignals` in `server/engine/demand.py` with causal all-observation prefix sums.
2. Create `server/engine/features.py`: formal registry of the 9 evidence features (silence, lost units, cover, peer ratio, chain trend, frozen stock, replenishment gap, promo overlap, category sibling uplift); log and omit missing-column features without faking values.
3. Create `server/engine/typology.py`: classify into `phantom`, `misplaced` (explicitly marked `is_hypothesis=True`), `delisted_or_range`, `demand_drop`, `data_gap`, or `insufficient_evidence`, returning only measured trigger evidence.
4. Create `server/engine/reasons.py`: strictly template-driven single-line reasons (`<= 160` chars) deterministic solely from `(candidate_type, evidence)`.
5. Wire features, typology, and template reasons into `server/engine/pipeline.py`, `server/cli/detect_basic.py`, and display/pass evidence details cleanly to `web/app/skeleton/page.tsx`.
6. Write `server/tests/unit/test_typology.py` verifying recomputable reasons, >= 3 cases per type, unknown -> `insufficient_evidence`, and disabled-feature logging.
7. Run `pytest tests/unit/test_typology.py`, full lint, typecheck, tests, and `cli.submit`.
