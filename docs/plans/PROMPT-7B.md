# PROMPT 7B Plan — Onset and Cause Hypotheses (Pillar P2)

1. Read `filter.py`, `features.py`, `pipeline.py`, `domain/models.py`, `repositories/orm.py`, `sqlite.py`, `cli/detect_basic.py`.
2. Create `server/engine/onset.py` (pure): causal change-point / onset window (`onset_earliest`, `onset_most_likely`, confidence mass, expected units lost since onset) from pre-`D` posterior & silent-run trajectory.
3. Create `server/engine/causes.py` (pure): ranked cause hypotheses with measured evidence (`receiving_or_putaway`, `transposition_or_misshelf`, `record_frozen`, `unexplained_loss_or_damage`), auto-disabling receiving if deliveries are invisible and transposition if category is missing.
4. Add `onset_*` and `cause_hypotheses` config knobs to `EngineConfig` (`server/engine/config.py`).
5. Populate onset and cause hypotheses on `EngineCandidate` in `server/engine/pipeline.py` (both rule and learned paths) without changing benchmark ranking or `precision@20`.
6. Persist `onset_earliest`, `onset_most_likely`, and `cause_hypotheses` in `server/cli/detect_basic.py` to `candidates`.
7. Add `server/tests/unit/test_onset_causes.py` (cause classification, delivery-hidden guard, category-missing guard, synthetic onset interval hit rate reported as synthetic-only, ranking invariance).
8. Update `docs/ENGINE.md` & run `pytest tests/unit/test_onset_causes.py`, full local `ci` checks, and `cli.submit --sample` cleanly.
