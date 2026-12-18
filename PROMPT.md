# PROMPT.md — Build prompts for Gemini Antigravity (R1 pack edition, from Prompt 8)

This file replaces the earlier PROMPT.md. Prompts 0 to 7 (and the extra Prompt 7R you ran) are **already done in your repository**, so they are not repeated here. Start at **Prompt 8**. README.md and RULES.md in your repository are the versions your Antigravity run already updated (Rule 31 slot filling, Rule 33 gated learner); **do not replace them** with older copies.

## State of the project (from your Prompt 7R report, Thu 17 Dec 21:46)

| Item | Status |
|---|---|
| Official R1 pack (Saffron Retail, 25 stores, 800 SKUs, 548 days, 7,970,112 rows) | in git-ignored `data/raw/`, `evaluate.py` unmodified, schema map and ingest done |
| Engine L1 to L7 (demand, suspicion filter, features, typology, pipeline) | done; causal `on_hand_eod` outage carry-forward and closed-store-day immunity done |
| Official export (`predicted_type`, slot fill to 20, `cli.submit` with `--as-of`) | done; `submission/R1_predictions.csv` has 14,000 rows (28 days x 25 stores x 20) |
| Local gate | 58 backend tests, mypy strict, ruff, import-linter 3 contracts, frontend lint and 1 Vitest test all passed |
| Dev score (13 dev stores, official `evaluate.py`) | precision@20 **0.3649**, ceiling 0.8656, row recall 0.3728, episode recall 0.1799, delisted share 0.0486 |
| Official baseline for comparison | precision@20 **0.3965** (N = 7 silent days, rank = rate x run) |
| GitHub Actions | **unverified**: the agent cannot push. You must push and look |
| Not done yet | optimiser (Prompt 8), backtest (9), learned ranker (9B), impact (10), submission package (10B), insight layers (7A to 7D), secure server, API, frontend, hardening, deployment, audit |

## Repository reality (every prompt box repeats this, because boxes are pasted alone)

- The **Python project root is `server/`** (its `pyproject.toml` is there). Modules are `app`, `engine`, `cli`. Commands run from `server/`: `uv run python -m cli.submit`, `uv run python -m cli.profile`, `uv run pytest`. Do not move the project to the repository root.
- Tests: `server/tests` run in CI. `server/tests_real` need the official pack and run only locally through `make verify-real`; they must never run in CI.
- Config files: `server/config/schema_map.yaml`, `server/config/submission_format.yaml`. Data location setting: `RAW_DATA_DIR` (see `.env.example`, `resolve_r1_data_dir`).
- This is a **Windows** machine. GNU `make`, `gitleaks` and `actionlint` were not on the PATH. If `make` is missing, run the commands inside the Makefile target (read the Makefile) from the right folder, use `corepack pnpm` for the web app, and say which you ran. You may install make yourself (manual item M30).
- `docs/adr/` already has ADRs up to 0006; use the next free number. `docs/plans/PROMPT-7R.md` exists.

## Official pack: every file, and how it is used

| File in the pack | Rows | Used for | Never used for |
|---|---:|---|---|
| `data/daily_sales_inventory.parquet` | 7,970,112 | the only observations table (date, store_id, sku_id, units_sold, on_hand_eod, on_promo). Full panel; some `on_hand_eod` missing (about 0.06 percent) and some whole-store feed outages: carry the last known value forward, causally | anything dated after D-1 when listing day D |
| `data/daily_sales_inventory_sample_2stores.csv` | 110,400 | a quick look, and a tiny fixture idea only | training or scoring (it duplicates the main table for 2 stores) |
| `data/store_master.csv` | 25 | format (Hyper, Market, Express), size, city, state, tier, region, opening date as features; `label_split` only to know which stores are dev (13) and test (12) | a model feature (it would leak the split) |
| `data/sku_master.csv` | 800 | category, sub-category, brand, pack size, price, cost, margin, shelf-life class, case pack: features, the business objective, and the rupee estimate | |
| `data/promotion_calendar.csv` | 1,789 | already summarised in `on_promo`; promo history before D-1 as a feature; the promo of day D itself only through the `use_target_day_promo` option (default off, because the rule is data up to D-1) | |
| `data/holiday_calendar.csv` | 27 | holiday proximity features; `scope` is regional and `date_certainty` varies (moon-sighting dates can shift by a day) | |
| `data/dev_labels.csv` | 2,905 episodes | evaluation, list-behaviour analysis, and (only Prompt 9B, only if the organisers allow) training the gated learner | any test-store decision; hidden test labels do not exist |
| `data/dev_truth.csv` | 24,639 label-days | the input of `evaluate.py` on dev; training targets in 9B | |
| `sample_submission.csv` | 14,000 | format reference only | |
| `evaluate.py` | | official scorer, called unmodified; K = 20 | never edited |
| `baseline/baseline.py` | | the reference to beat (0.3965 dev) and a comparison inside the backtest | never copied as the solution |

Facts measured from the labels, used in the design: phantom episodes are short (median about 3 days, 2,039 episodes), misplaced about 5 days (829 episodes), delisted episodes are very long (median about 37 days, only 37 episodes but 1,483 labelled days). Positives are about 3 percent of store-SKU-days. The pack says stock counts happen at the start of each month and that labels do not react to your lists.

## How to use

1. Open the repository in Antigravity with `RULES.md` loaded as the workspace rule.
2. Do the **manual items** below that apply to the next prompt.
3. Copy **one prompt box** into a new Antigravity task. Run prompts in order. Never merge two.
4. When the agent finishes, run the Gate yourself, then paste the bash box below the prompt into Git Bash. **Open the GitHub Actions tab; the run must be green before the next prompt.** If it is red, use Prompt 30i.
5. **Never paste a password, key or connection string into the Antigravity chat or any committed file.** Secrets live only in `.env` (git-ignored) and hosting dashboards.

## Order of prompts from here (and why)

| Step | Prompt | Why now |
|---|---|---|
| 1 | **8** Ranking optimiser, decoy control | closes the verified gap to the baseline (0.3649 to at least 0.3965) |
| 2 | **9** Backtest, store-grouped splits, list behaviour | one honest yardstick for everything after it |
| 3 | **9B** Learned re-ranker (gated; needs M31) | the main lever toward the 0.8656 ceiling |
| 4 | **10B** Submission package and as-of proof | a valid submission exists early; protects against a rule 6 to 8 failure |
| 5 | **10** Impact calculator | the rupee estimate the problem statement asks for |
| 6 | **7A, 7B, 7C, 7D** Insight layers, then re-run Prompt 9 | the differentiators (routing, onset, blind spots, fix closure) |
| 7 | **11 to 14B** Secure server, API, jobs, **13B dataset upload and re-run (product path)**, logging, Docker | the demo app needs a real backend; 13B is what lets you upload new data later and get the same engine result, while the competition path stays file-based and untouched |
| 8 | **15 to 22** Frontend, then **23 to 25** performance, tests, security review | the visible product |
| 9 | **28, 29, 31** (and 26, 27, 27A only if you deploy) | demo mode, surprise challenge, truth audit |

If time is short, do steps 1 to 4, then Prompt 28 (demo mode) and Prompt 31 (audit). Never skip 31.

## Your manual work (only what is still open)

| # | Do before | Task | Step by step | Why |
|---|---|---|---|---|
| M30 | Prompt 8 | Make `make` work on Windows (optional) | Either install GNU Make (for example with a package manager such as winget or Chocolatey; the exact package name was not verified) or run the Makefile commands the agent prints. Git Bash from Git for Windows is enough to run the commit boxes | The prompts say `make <target>`; without it the agent runs the underlying commands |
| M31 | Prompt 9B | Ask the organisers if training on the public `dev_labels` is allowed | Ask at the help desk or in the event channel: "May we train a model on dev_labels.csv / dev_truth.csv? The test is on different stores." Write the answer and time in `docs/EVIDENCE.md` | Using labels the rules forbid could void your score. If they say no, skip Prompt 9B |
| M32 | Prompt 10B | Save the Participant Coding Guidelines text | Copy the text of rule 12 (README requirements) and anything about the zip into `docs/participant_guidelines.md` and commit it | Lets the agent follow the exact README requirements instead of guessing |
| M33 | Prompt 10B | Choose your team ID | The organisers' `teamID_R1.zip` uses your assigned team ID. Keep it handy for `--team-id` | Wrong zip name can cause trouble at submission |
| M34 | Now | Push and look at Actions | `git push`, open the repository's Actions tab, and confirm the latest run is green. If it is red, copy the first error lines into Prompt 30i. Do this before Prompt 8 | The agent could not verify CI; this is the first real proof |
| M10 | Prompt 11 | Create the first admin | Run the create-admin command the agent documents; type a long passphrase at the prompt (never in a file); store it in a password manager | Without an admin nobody can create invites |
| M11 | Prompt 15B onward | Create test users | Log in as admin, create one invite per role, sign up in a private window | Proves invites and store isolation as a real user sees them |
| M12 | Prompts 15 to 22 | Review every screenshot | Open the agent's screenshots in `reports/screens/`: templated? bright? readable? Reply with specific complaints | You are the design judge |
| M13 | Prompts 17, 20, 23 | Test on a real phone | Same Wi-Fi, open the laptop's local address, scroll the landing page, try Verify mode; note model and stutter in `docs/EVIDENCE.md` | Headless tests cannot show phone smoothness |
| M16 | When announced | Paste the surprise challenge | Verbatim into Prompt 29's `[PASTE...]` slot | Keeps the new requirement inside the architecture |
| M17 | Before the demo | Record a fallback video | Screen-record a full run-through | Insurance against Wi-Fi or laptop failure |
| M18 | Before submitting | Team details and AI-use declaration | README team names; the declaration must be true; confirm with organisers that AI-written code is allowed | False declarations risk disqualification |
| M19 | Before submitting | Final audit | Prompt 31 in a new session, then follow the README yourself from a fresh clone | Catches unsupported claims and broken setup steps |

Cloud items (only if you deploy): **M20 to M24** (Supabase, Render, Vercel) or **M25 to M28** (AWS) are listed under Prompts 26, 27 and 27A.

### How to commit and push after each prompt (do this every time)

1. Run the Gate yourself and read the output. If red, paste the failing output back to the agent and ask it to fix the cause.
2. Paste the **bash box** below the prompt into Git Bash (PowerShell will not run it). It stages everything, **refuses to commit if `.env`, `data/raw/` or a database file is staged**, then commits and pushes.
3. The agent never commits or pushes; only you do.
4. If Git says no remote exists, run `git remote add origin <your GitHub repo URL>` once.
5. **Keep GitHub Actions green.** Open the Actions tab after every push. A green `make ci` (or its commands) plus a green Actions run is the definition of done. If red, use Prompt 30i.
6. CI never needs the official data or secrets. If a CI job needs either, that is a bug: use Prompt 30i.
7. If the agent did less than the prompt asked, reply: `You stopped early. Continue with the remaining tasks T<n> to the end of the TASKS list, then run the GATE and print the FINISH report. Do not redo finished tasks.`

### Who the agent plays (every box starts with a ROLE line)

Every prompt box has the same skeleton so Antigravity cannot skip parts: **ROLE, EXECUTION MODE, GOAL, TASKS (T0 to Tn), CONSTRAINTS, ACCEPTANCE, GATE, FINISH**.

| Layer | Prompts | Role |
|---|---|---|
| 3 | 8, 9, 9B, 10, 10B, 7A to 7D | ranking engineer, ML-evaluation engineer, ML engineer, analytics engineer, release engineer, data scientists |
| 4 | 11 to 14B (incl. 13B) | application-security, API, data-platform, SRE, DevOps engineers |
| 5 | 15 to 22 | design-system engineer, creative technologists (R3F, shaders, Lenis, GSAP), accessibility and front-end engineers |
| 6 | 23 to 25 | web-performance, QA automation, independent security reviewer |
| 7 | 26, 27, 27A | database, cloud and AWS engineers |
| 8 | 28, 29, 30a to 30i, 31 | reliability, staff, debugging, release, incident, CI/CD engineers; independent auditor |
| 9 | S1 to S5 | optional stretch specialists |

---

## Environment values reference

### Secrets and environment values (you generate; the agent never sees real values)

The agent creates `.env.example` with these names and dummy values. You copy it to `.env` and replace each placeholder.

| Name | Phase | What it is | Where it comes from | Secret? |
|---|---|---|---|---|
| `APP_ENV` | A,B | `development` or `production` | you type | no |
| `DATABASE_URL` | A,B | A: a local SQLite path (default is fine). B: Supabase connection string | A: leave default. B: Supabase dashboard | **yes** in B |
| `SESSION_SECRET` | A,B | random value used to sign CSRF tokens | generate 32+ random bytes (the agent documents the exact command in `docs/SETUP.md`) | **yes** |
| `DATA_DIR` | A,B | folder holding Parquet files | default is fine | no |
| `ALLOWED_ORIGINS` | A,B | exact web addresses allowed to call the API | A: `http://localhost:3000`. B: your Vercel address | no |
| `COOKIE_SECURE` | A,B | `false` locally, `true` over HTTPS | you set | no |
| `BACKEND_URL` | web, A,B | where Next.js forwards `/api` calls | A: `http://localhost:8000`. B: your Render address | no |
| First admin password | A,B | typed at a prompt when you run the create-admin command | you choose a long passphrase | **yes**, never stored in a file |

**Replacing values later (Phase A → B):** change `DATABASE_URL`, `ALLOWED_ORIGINS`, `COOKIE_SECURE`, `BACKEND_URL` in the hosting dashboards. Do not edit code. Rotate `SESSION_SECRET` by changing it in the dashboard; everyone is logged out, which is fine.


Already in `.env.example` from earlier prompts: `RAW_DATA_DIR` (folder holding the official pack; git-ignored data). `docs/SETUP.md` has the secret-generation command.

---

# LAYER 3 — Detection engine (continues from Prompt 8)

**What this layer is now:** the engine exists and exports an official-format file. These prompts make the ranking trustworthy (8, 9), lift it with a gated learned ranker (9B), package the submission exactly as the organisers require (10B), add the rupee estimate (10) and the differentiating insight layers (7A to 7D).
**After it:** dev precision@20 above the 0.3965 baseline (or an honest explanation), a validated `dist/<team-id>_R1.zip`, and evidence for every claim.

### Prompt 8 — Ranking optimiser, decoy control and tie-breaking (R1)

**Copy the box below into Antigravity:**

```text
PROMPT 8 — Ranking optimiser, decoy control and tie-breaking (R1)

ROLE: You are a senior ranking and optimisation engineer who removes decoys and ties from a budgeted top-20 list. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-8.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets, no private network access and NO official data files (data/raw is absent in CI). If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally before you finish.

GOAL: Close the two verified gaps behind the dev score of 0.3649 versus the official baseline's 0.3965: (1) delisted decoys using top-20 slots, (2) saturated posteriors (many 1.0000 ties) outranking longer, steadier silences. Use all 20 slots every store-day.

INPUT: Facts from the Prompt 7R report: dev precision@20 0.3649, ceiling 0.8656, row recall 0.3728, episode recall 0.1799, delisted flag share 0.0486; 967 rows predicted delisted still took top-20 slots; min_silent_days = 2 lets fast movers saturate at posterior 1.0. The official baseline (data/raw/baseline/baseline.py) scores 0.3965 using N=7 silent days and rank = rate x run. Data facts from the pack: delisted episodes are very long (median about 37 days, only 37 episodes but 1,483 labelled days); phantom episodes are short (median about 3 days); misplaced median about 5 days.

TASKS (execute all, in order):
T0. List existing files; read reports/r1_dev_score.json, docs/adr/0006-r1-official-contract-and-slot-filling.md, docs/SCORER.md, server/engine/pipeline.py, server/engine/config.py, server/engine/typology.py, server/engine/evaluation/local_scorer.py, data/raw/baseline/baseline.py and the Makefile.
T1. If the Makefile has no `ci` or `e2e` target, add them: ci = lint, typecheck, test, audit (exactly what .github/workflows/ci.yml runs); e2e = the Playwright run. Keep `verify-real` as it is (local only).
T2. Create or extend server/engine/optimise.py with an objective registry. `benchmark` ranks by expected hit value = P(wrong shelf) x (1 - P(delisted)) with an UNCLIPPED continuous evidence score (log-odds or posterior-with-evidence), never a clipped 1.0 value. Tie-breaks in this fixed order: higher expected lost units (usual daily rate x silent days, the baseline's strength), then longer silence, then sku_id. `business` (only if unit_margin_inr is available, which it is in sku_master.csv) ranks by expected margin per check minute with a category-diversity cap; it is NOT used for the official export.
T3. Decoy control: add config `delist_run_days` (default from the evidence in the dev data, see T6) and `decoy_policy: demote`. A candidate whose signature looks delisted (continuous silence at least delist_run_days, flat on-hand, no on-hand increases) is placed behind every non-delisted candidate; it is used only to fill slots if fewer than 20 non-delisted candidates exist. Record how many decoys remain in the top 20.
T4. Slot filling: keep the official slot-fill behaviour from ADR 0006 (always fill 20 when 20 candidates with on_hand > 0 exist), but fill only from the ranked candidate list, never with random items.
T5. Wire the optimiser into the pipeline, `cli.submit` and the dev scorer. Keep the as-of behaviour and the causality tests green.
T6. Measure on dev with the official evaluate.py: score with the new optimiser versus the Prompt 7R numbers and versus the official baseline. To choose `delist_run_days` and `min_silent_days`, evaluate a small grid ONLY on dev dates 2026-06-04..2026-07-15 and report the chosen values on 2026-07-16..2026-09-02 once. Do not retune after seeing the later window. Paste a before/after table: precision@20, row recall, episode recall, delisted share, decoys in top 20.
T7. Tests: server/tests/property/test_optimise.py (never more than 20; deterministic; no ties in the final order; raising one score never lowers its rank; a predicted-delisted item never ranks above an eligible non-delisted item; 20 rows whenever 20 eligible candidates exist; business mode with equal margins equals benchmark mode). Keep server/tests/causality green.
T8. Document the objective and the decoy rule in docs/ENGINE.md and an ADR (next free number). Run the full local gate (make ci, or its underlying commands if make is missing) and fix until green.

CONSTRAINTS: At most 20 per store per day, ever. No use of dev labels as model inputs in this prompt (rule-based only; labels are used for scoring and for choosing the two thresholds on the earlier window). Never modify data/raw/evaluate.py. Never tune on 2026-07-16..2026-09-02.

ACCEPTANCE (every item must be true before you stop): The before/after table exists with real numbers; the delisted share in the top 20 is reported; if the dev score is still below 0.3965 the report says so and why; all tests and the local gate pass; make submit and evaluate.py still run with 0 missing store-days.

GATE (run each command and paste the real output): evaluate.py output before and after; pytest server/tests/property/test_optimise.py and server/tests/causality; the full local gate.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into Git Bash (or WSL / macOS / Linux terminal) in the repo root. It refuses to commit if a secret, raw-data or database file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i:**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(engine): continuous ranking with decoy control

Unclipped evidence score, deterministic tie-breaks, delisted demotion and
slot filling from the ranked list. Thresholds chosen on earlier dev dates only.
Property tests; before/after dev score recorded.
MSG
git push -u origin HEAD; }
```


### Prompt 9 — Backtest harness aligned with the official pack

**Copy the box below into Antigravity:**

```text
PROMPT 9 — Backtest harness aligned with the official pack

ROLE: You are a senior ML-evaluation engineer who builds honest, leakage-free, store-grouped backtests against the official scorer. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-9.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets, no private network access and NO official data files (data/raw is absent in CI). If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally before you finish.

GOAL: One trustworthy way to judge every change, using the official scorer, the public dev labels, store-grouped splits (the test is by store) and honest list-behaviour numbers.

INPUT: Pack facts: dev window 2026-06-04..2026-09-02 with public labels for 13 dev_labelled stores (data/raw/data/dev_truth.csv, dev_labels.csv); test window 2026-09-03..2026-09-30 for 12 test_hidden stores with HIDDEN labels (never available, never estimated). Metric = mean over store-days of hits/20, hits = phantom or misplaced; delisted is a decoy. Labels do not react to earlier lists. The official baseline writes both dev and test files and scores about 0.3965 on dev.

TASKS (execute all, in order):
T0. List existing files; read docs/SCORER.md, docs/DATA_CONTRACT.md, server/engine/evaluation/local_scorer.py, data/raw/evaluate.py (read only), data/raw/baseline/baseline.py.
T1. Create server/engine/evaluation/runner.py: runs the official evaluate.py UNMODIFIED as a subprocess on a given submission and dev_truth.csv and parses its printed report and score JSON; a unit test proves local_scorer.py gives the same primary score on a small fixture.
T2. Splits: (a) time folds inside the dev window by week (rolling origin: parameters may only be chosen on earlier weeks); (b) store-grouped folds over the 13 dev stores (5 folds, deterministic assignment, stratified by store format) because the real test is on unseen stores. Provide `--split time|store|both`. The last three dev weeks (2026-08-13..2026-09-02) form the HOLDOUT: the runner refuses to use it for any tuning and prints a warning each time it is read; each report records that the holdout was read once.
T3. Baselines under identical rules and the same scorer: the official baseline.py (N=7), the same with N in 3,5,10,14, longest silence, rate x silence, and the current engine. Run the official baseline code on the same as-of data.
T4. Breakdowns: per store, per format (Hyper, Market, Express), per label type (recall of phantom vs misplaced vs delisted share), per weekday, first week of the month versus rest (the pack says stock counts happen at the start of each month, which fixes system stock), low-volume versus high-volume SKUs, and days since last on-hand change. Per-layer ablations: switch each engine feature off and report the change.
T5. Uncertainty: bootstrap confidence intervals for mean precision@20 by resampling STORES (clusters), then store-days within store; report the interval next to every headline number.
T6. List behaviour (the pack's judges read this under Real-world usability): compute and write docs/LIST_BEHAVIOUR.md with measured numbers: share of today's 20 that were also in yesterday's 20, median number of consecutive days an SKU stays listed, share of hits that are repeats of an already-listed shelf versus a new episode, how many distinct shelves a manager would have to check per week, and the hit rate of first-time versus repeat flags. Add a config `repeat_policy: official | product`. `official` keeps persistent shelves listed (labels do not react to lists). `product` rotates a shelf out for `recheck_days` after a manager verdict of clean (uses the verdict feedback loop built in Prompt 13). Report both on dev; the official export uses `official`.
T7. Make `make backtest` real: write reports/backtest_<commit>_<datasetHash>.md and .json (seeds, config, timings, peak memory, dataset named 'R1 official synthetic pack, dev labels') and append the headline numbers to docs/EVIDENCE.md with the command and date.
T8. Tests in server/tests/unit/test_backtest.py: each fold uses only earlier data; store folds never share a store between train and evaluate; the runner refuses tuning on the holdout; the report names the dataset. Tests that need the official pack live in server/tests_real and run only through `make verify-real`; CI tests use the small synthetic sample in data/samples.
T9. Run the full local gate (make ci, or its underlying commands if make is missing) and fix until green.

CONSTRAINTS: No tuning on the holdout. Never use test-store information. Never fabricate a test-window score: it cannot exist. Synthetic-sample results must say synthetic.

ACCEPTANCE (every item must be true before you stop): A report with baselines, ablations, per-format and per-store tables and bootstrap intervals exists; docs/LIST_BEHAVIOUR.md has measured numbers; EVIDENCE.md is updated; tests and the local gate pass.

GATE (run each command and paste the real output): make backtest output (or its underlying command); the head of the report; the local gate.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into Git Bash (or WSL / macOS / Linux terminal) in the repo root. It refuses to commit if a secret, raw-data or database file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i:**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(eval): add store-grouped backtest and list-behaviour analysis

Runs the official evaluate.py unmodified, time and store folds, holdout guard,
baselines, breakdowns, bootstrap intervals and docs/LIST_BEHAVIOUR.md.
MSG
git push -u origin HEAD; }
```


### Prompt 9B — Learned re-ranker trained on the public dev labels (gated)

**Copy the box below into Antigravity:**

```text
PROMPT 9B — Learned re-ranker trained on the public dev labels (gated)

ROLE: You are a senior machine-learning engineer who trains a small, deterministic, leakage-safe re-ranker on public labels and adopts it only if it wins on held-out stores. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-9B.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets, no private network access and NO official data files (data/raw is absent in CI). If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally before you finish.

GOAL: Lift precision@20 toward the 0.8656 ceiling with a small, deterministic model trained ONLY on the public dev labels, adopted only if it beats the rule-based ranker on held-out stores.

INPUT: Dev labels are public and meant for checking methods. Training on them is the main lever, but the rules say the test is by unseen store and no look-ahead. Before relying on this prompt confirm with the organisers that training on dev_labels is allowed (manual item M31) and say so in the README. If they say no, skip this prompt and keep the Prompt 8 ranker.

TASKS (execute all, in order):
T0. List existing files; read the engine pipeline, optimise.py, features.py, typology.py, the backtest runner and docs/LIST_BEHAVIOUR.md.
T1. Candidate generation: for every store and day D take the top 200 candidates by the Prompt 8 rule score among SKUs with on_hand > 0 at D-1 (keeps the training table small; record the recall of positives inside the 200 on dev; if it is below 90 percent raise the number and record why).
T2. Features, all computed from data up to D-1 only (one function shared by training and submission, plus a test that proves it): silent run length, usual rate over 7 and 28 days before the run, rate ratio, system on-hand level and its change over 7 and 28 days, days since the last on-hand increase (delivery) and since the last big on-hand jump (stock count or adjustment), days since month start (stock counts happen at the start of each month), weekday and day of month of D, case_pack, unit_price_inr, unit_margin_inr, shelf_life_class, category and sub_category codes, store format, size_sqft, city_tier, region, promo flags in the last 14 days (promo calendar of D itself is excluded unless the existing `use_target_day_promo` option is on, default off), holiday proximity from holiday_calendar (note date_certainty), share of stores silent on the same SKU at D-1, share of this store's SKUs silent at D-1 (feed outage or closure), cumulative zero days in the last 60, and the rule posterior and expected lost units. Do not use store_id, sku_id or label_split as features.
T3. Targets: binary (phantom or misplaced) for ranking; three-class (phantom, misplaced, delisted) for predicted_type. Training rows are (store, SKU, D) with D inside the dev window and dev_truth labels for D. Episodes that start before the window do not leak: only features at D-1 are used.
T4. Model: a small gradient-boosted tree model with a fixed seed (verify LightGBM installs on this machine and in CI; if not, use scikit-learn HistGradientBoosting). Class-weighting off; early stopping on an inner TIME validation block; hyper-parameters kept small and recorded.
T5. Validation that mimics the real test: store-grouped 5-fold on the 13 dev stores (train on dates before a cutoff within training stores, score held-out stores on later dates). Dev predictions used for reporting come only from out-of-fold models. Report mean precision@20 on held-out stores for rules versus learned on identical store-days with bootstrap intervals, and per format.
T6. Gate for adoption: config `ranker: rules | learned`. Adopt `learned` as default only if held-out mean precision@20 beats rules by at least the larger of 0.01 and half the interval width, and no format gets worse by more than 0.01. If it does not, keep `rules`, say 'tried, no gain' in docs/EVIDENCE.md, and still finish the prompt with all tests green.
T7. Reproducibility: `make train` trains deterministically on dev_truth rows with date <= 2026-09-02 and writes the model to models/ (git-ignored). `make submit` trains first if the model file is missing so a clean clone reproduces the submission (record the training time; it must stay within a few minutes). For as-of runs, use only labels with date <= min(as_of - 1 day, 2026-09-02).
T8. Reasons and confidence: keep the one-line plain-English reason built from rule evidence templates (days silent, system units, usual rate); the model never writes free text. Calibrate confidence on out-of-fold predictions (isotonic or Platt), publish the calibration table, and call it 'estimated hit chance (calibrated on dev stores)'.
T9. Tests: leakage test (changing any data on or after D does not change the features for D); as-of equality (features and lists for dates up to the cut-off are identical when the data is truncated); no test-store rows or hidden labels in training (assert store ids and dates); a label-shuffle sanity test (shuffled labels give near-chance held-out precision); determinism (two training runs give identical predictions); no more than 20 rows per store-day.
T10. Run the full local gate (make ci, or its underlying commands if make is missing) and fix until green.

CONSTRAINTS: Only public dev labels, only dev stores and dates up to 2026-09-02. Never read, guess or estimate hidden test labels. No tuning on the holdout from Prompt 9. No model file in git. Keep the rule-based path working at all times.

ACCEPTANCE (every item must be true before you stop): The comparison table (rules versus learned, held-out stores, intervals) is saved; the adoption decision follows the gate; make train and make submit work from a clean state; all leakage and as-of tests pass; local gate green.

GATE (run each command and paste the real output): make train output; the held-out comparison; make submit followed by evaluate.py on dev; the as-of equality test; the local gate.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into Git Bash (or WSL / macOS / Linux terminal) in the repo root. It refuses to commit if a secret, raw-data or database file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i:**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(ml): add gated learned re-ranker trained on public dev labels

Causal feature builder shared by training and submission, store-grouped
validation, calibration, adoption gate and leakage tests.
MSG
git push -u origin HEAD; }
```


### Prompt 10 — Rupee-impact calculator from the pack data

**Copy the box below into Antigravity:**

```text
PROMPT 10 — Rupee-impact calculator from the pack data

ROLE: You are a senior analytics engineer who turns measured detection results into a defensible, assumption-labelled rupee estimate. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-10.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets, no private network access and NO official data files (data/raw is absent in CI). If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally before you finish.

GOAL: Annual rupees recovered, shown as arithmetic: every number is either measured on the dev data or a labelled assumption, with a range and a sensitivity table.

INPUT: Available data: sku_master.csv gives unit_price_inr, unit_cost_inr and unit_margin_inr for all 800 SKUs; dev labels give real episode counts and lengths; the backtest gives precision@20, days to first flag and recall. The chain has 25 stores; dev labels cover 13 stores for about 13 weeks.

TASKS (execute all, in order):
T0. List existing files; read docs/LIST_BEHAVIOUR.md, the latest backtest report, sku_master.csv column names.
T1. Create server/engine/impact.py (pure functions) with inputs tagged DATA or ASSUMPTION: positive episode starts per store per year (from dev labels, annualised, with the annualisation stated), usual daily units of each flagged SKU (rate before the episode), unit_margin_inr from sku_master, days an episode lasts without detection (measured from dev_labels), days to first flag with our system (measured in the backtest), precision@20 (measured), checks per year and minutes per check and wage (ASSUMPTIONS), substitution rate (ASSUMPTION: share of customers who buy another item instead) and recovery rate (ASSUMPTION: share of verified shelves that are actually fixed).
T2. Formula: recovered margin = episodes caught x recoverable days x daily units x margin x (1 - substitution) x recovery rate; cost = checks x minutes x wage; net = recovered minus cost. Cost counts every check, including false ones and delisted decoys.
T3. Monte-Carlo range with a fixed seed over the stated bands for the assumptions only (never over measured data), plus a one-at-a-time sensitivity table. Scale from the 13 dev stores to all 25 stores only with the stated assumption that stores are similar.
T4. Write docs/IMPACT.md with the formula, a worked example using real numbers from the pack, and the table of every input with its tag. Provide a JSON the web app can read later.
T5. Property tests in server/tests/property/test_impact.py: zero precision gives zero benefit; benefit rises with precision; every check costs money; changing a tagged assumption changes only the outputs that depend on it. Run the full local gate (make ci, or its underlying commands if make is missing) and fix until green.

CONSTRAINTS: Every number traces to an input. Assumptions are labelled in every output. No rupee figure appears in README unless docs/IMPACT.md produces it.

ACCEPTANCE (every item must be true before you stop): Tests pass; docs/IMPACT.md explains the arithmetic with real pack numbers; the JSON output exists.

GATE (run each command and paste the real output): pytest server/tests/property/test_impact.py; the printed worked example; the local gate.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into Git Bash (or WSL / macOS / Linux terminal) in the repo root. It refuses to commit if a secret, raw-data or database file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i:**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(impact): add rupee-impact calculator

Measured inputs from the pack, labelled assumptions, Monte-Carlo range and
sensitivity table. Property tests.
MSG
git push -u origin HEAD; }
```


### Prompt 10B — Official submission package, as-of proof and judge-ready README

**Copy the box below into Antigravity:**

```text
PROMPT 10B — Official submission package, as-of proof and judge-ready README

ROLE: You are a senior release engineer who packages a hackathon submission exactly as the organisers require and proves it reproduces, including on an as-of copy of the data. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-10B.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets, no private network access and NO official data files (data/raw is absent in CI). If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally before you finish.

GOAL: A zip that follows the organisers' exact layout, reproduces the submission from the pack with one command, and survives their as-of check (rules 6 to 8).

INPUT: Required layout of teamID_R1.zip (zip of a fresh git clone): at the top ONLY README.md, submission/R1_predictions.csv, FULL_CODE/ (all code: the demo app plus the code that creates the submission files), .gitignore, and optionally LICENSE. data/, models/, .env, .venv/, node_modules/ must be git-ignored and absent. The submission file has the columns date, store_id, sku_id, rank, confidence, reason and optional predicted_type; lists for all 25 stores and all dates 2026-09-03..2026-09-30; at most 20 rows per (date, store); no duplicate (date, store, SKU); rank unique in 1..20. The code must also run on a copy of the main table that ends earlier than 2026-09-30 and produce lists for the dates it can; the organisers compare those lists with the submitted ones. The Participant Coding Guidelines rule 12 lists what the README must cover; if the human has saved its text as docs/participant_guidelines.md, follow it, otherwise cover the items below and say that the guideline text was not available.

TASKS (execute all, in order):
T0. List existing files; read the Makefile, server/cli/submit.py, docs/SCORER.md, .gitignore, README.md and docs/participant_guidelines.md if it exists.
T1. Add or confirm `--data-dir`, `--out-dir` and `--as-of YYYY-MM-DD` options on cli.submit (defaults from RAW_DATA_DIR). The one-line reproduce command must work from a fresh clone: from the code folder, `uv run python -m cli.submit --data-dir <path to the pack's data folder> --out-dir <submission folder>`. Show the exact command for Windows and for Linux/macOS in the README.
T2. Create scripts/validate_submission.py (standard library plus pandas): checks the file against every format rule above, that every one of the 25 stores and 28 dates has a list, that reasons are non-blank, confidence is within 0..1, predicted_type is blank or valid, no duplicate keys, ranks 1..n without gaps. Exit non-zero with a clear message on failure. Run it, then run the official evaluate.py on the dev predictions and on the test file (dates not in the dev truth are ignored, but format errors still surface).
T3. Create scripts/verify_asof.py: for three cut-off dates inside the test window (for example 2026-09-10, 2026-09-17, 2026-09-24), write a truncated copy of daily_sales_inventory.parquet that ends on the cut-off into a temporary folder, run the submission code on it, and compare with the full-data lists on every date D whose D-1 is in the truncated data. The number of differing rows must be 0. Also run once with the dev window. Save the result to reports/asof_check.json and add it to CI as a fast job on the small synthetic sample (the full-pack check runs locally through `make verify-real`).
T4. Create scripts/package_submission.py (cross-platform): takes `--team-id`, runs `git archive` of the committed HEAD into a temporary folder (so only committed files are included), moves everything except README.md, submission/, .gitignore and LICENSE into FULL_CODE/, and writes dist/<team-id>_R1.zip. Refuse (non-zero exit) if data/raw content, .env, models/, .venv or node_modules is present, if submission/R1_predictions.csv is missing or fails the validator, or if the archive is larger than 100 MB. Print the tree of the zip.
T5. Rewrite the top-level README.md for judges, keeping the project description: what it does, the zip layout, how to place the pack's data, the one-line reproduce command, the as-of command, how to run the demo app, architecture summary with a diagram, the method in plain words (what the engine does, what the learned ranker does if adopted, what the list does day to day with numbers from docs/LIST_BEHAVIOUR.md), the measured dev scores with their commands and the label 'dev labels, synthetic pack', limits, responsible-use notes, and the AI-use declaration (true: built with the Gemini Antigravity agent, reviewed and run by the team). Paths in the README must be correct INSIDE the zip (code lives under FULL_CODE/).
T6. Dry-run in a fresh temporary clone: clone the repo, run the packaging script, unzip into an empty folder, follow the README exactly (install, point at the pack, run the one-line command), and compare the resulting submission with the committed one (identical bytes, or identical after sorting if the code is order-stable). List every step that failed and fix the README or code.
T7. Tests for the validator and the packaging script using small fixtures; add them to CI. Run the full local gate (make ci, or its underlying commands if make is missing) and fix until green.

CONSTRAINTS: Never commit data/raw, models/ or .env. Never edit evaluate.py. Do not claim a test-window score: it is hidden. Keep submission/ tracked by git.

ACCEPTANCE (every item must be true before you stop): dist/<team-id>_R1.zip has the required layout; the validator passes; the as-of check reports 0 differing rows for every cut-off; the fresh-clone dry run reproduces the submission; the local gate is green.

GATE (run each command and paste the real output): validator output; evaluate.py output; reports/asof_check.json; the zip tree; the dry-run log.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into Git Bash (or WSL / macOS / Linux terminal) in the repo root. It refuses to commit if a secret, raw-data or database file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i:**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(release): add submission packaging, validator and as-of proof

Zip layout per the organisers, format validator, as-of equality check,
fresh-clone reproduction and a judge-facing README.
MSG
git push -u origin HEAD; }
```


**Run Prompts 7A to 7D after Prompt 10, then re-run Prompt 9 so the backtest includes their ablations. Prompt 8's chain-drop handling is a simple rule; 7A refines it.**

### Prompt 7A — Systemic router (pillar P1)

**Copy the box below into Antigravity:**

```text
PROMPT 7A — Systemic router (pillar P1)

ROLE: You are a senior data scientist working on anomaly attribution (chain-wide versus local causes). You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-7A.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Decide whether a silence is one store's problem or the chain's, and route chain-wide ones to an HQ queue.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create server/engine/systemic.py (pure): for each SKU and day, compute the share of stocking stores whose suspicion is high and how long it has lasted; mark systemic when both exceed thresholds learned only on earlier windows (store the thresholds in the config object).
T2. Systemic items are removed from store lists and written to the systemic_issues table with affected stores, start date and combined expected lost units. Add a config switch for this demotion.
T3. Update the optimiser and CLI to use it; keep make submit working.
T4. Tests in server/tests/unit/test_systemic.py: a systemic item never also appears in a store list; a single-store problem is never marked systemic; a SKU stocked in few stores is judged only against stores that stock it.
T5. Add the on/off ablation to the backtest report; the switch defaults to ON only if it is neutral or better on earlier windows.
T6. Run make backtest make ci.

CONSTRAINTS: Use only columns of the official R1 pack (store_master, sku_master, promotion and holiday calendars). Dev labels are for evaluation or for the gated learner of Prompt 9B only, never as hidden inputs here. Thresholds learned on earlier windows only. No change to benchmark scoring unless the ablation justifies it.

ACCEPTANCE (every item must be true before you stop): Tests pass; the ablation is in the report.

GATE (run each command and paste the real output): pytest server/tests/unit/test_systemic.py; make backtest; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(engine): route systemic issues to an HQ queue

Detect chain-wide silences, keep them out of store lists and record
affected stores. Ablation recorded in the backtest.
MSG
git push -u origin HEAD; }
```

### Prompt 7B — Onset and cause hypotheses (pillar P2)

**Copy the box below into Antigravity:**

```text
PROMPT 7B — Onset and cause hypotheses (pillar P2)

ROLE: You are a senior data scientist working on change-point and cause-hypothesis analysis. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-7B.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Estimate roughly when a phantom began and give ranked cause hypotheses.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create server/engine/onset.py (pure): an onset interval (earliest plausible and most likely date) from the filter posterior over the run of recorded silent days, plus expected units lost since onset.
T2. Create server/engine/causes.py (pure): rules that return hypotheses with their evidence values: receiving_or_putaway (a stock increase shortly before onset with no matching sales; disabled automatically if deliveries cannot be seen in the data), transposition_or_misshelf (sibling SKU uplift at onset; disabled if no category field), record_frozen, unexplained_loss_or_damage.
T3. Store onset and hypotheses in the candidates table; never use them to change the benchmark ranking.
T4. Tests in server/tests/unit/test_onset_causes.py using planted synthetic cases: each cause is classified as designed; with deliveries hidden the receiving hypothesis never fires; onset interval contains the planted onset in most cases (report the rate as synthetic-only).
T5. Run make ci make submit.

CONSTRAINTS: Use only columns of the official R1 pack; dev labels are for evaluation or the gated learner of Prompt 9B, never hidden inputs. Hypotheses are never described as findings. They do not affect precision@20 ranking.

ACCEPTANCE (every item must be true before you stop): Tests pass and the hit rate is reported as synthetic-only.

GATE (run each command and paste the real output): pytest server/tests/unit/test_onset_causes.py; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(engine): add onset estimate and cause hypotheses

Onset interval, units lost since onset and rule-based cause
hypotheses, auto-disabled when inputs are missing.
MSG
git push -u origin HEAD; }
```

### Prompt 7C — Detectability and blind spots (pillar P3)

**Copy the box below into Antigravity:**

```text
PROMPT 7C — Detectability and blind spots (pillar P3)

ROLE: You are a senior data scientist working on detectability, coverage and sampling advice. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-7C.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Say which SKU-store pairs sales data cannot catch quickly.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create server/engine/detectability.py (pure): days-to-detect per SKU-store (silent days needed for the score to reach the listing floor), a blind-spot flag above a configured limit, and a suggested cycle-count cadence.
T2. Compute a coverage statistic: the share of SKU-stores detectable within 14 days.
T3. Persist results in the detectability table through the repository.
T4. Property tests in server/tests/property/test_detectability.py: higher expected demand never increases days-to-detect; a brand-new SKU is a blind spot.
T5. Run make ci.

CONSTRAINTS: Use only columns of the official R1 pack; dev labels are for evaluation or the gated learner of Prompt 9B, never hidden inputs. A coverage statement only; never presented as a detection claim.

ACCEPTANCE (every item must be true before you stop): Tests pass; coverage number appears in the backtest report.

GATE (run each command and paste the real output): pytest server/tests/property/test_detectability.py; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(engine): add detectability and blind-spot map data

Days-to-detect per SKU-store, blind-spot flag and cycle-count cadence.
MSG
git push -u origin HEAD; }
```

### Prompt 7D — Fix closure and recovery tracking (pillar P4, P5)

**Copy the box below into Antigravity:**

```text
PROMPT 7D — Fix closure and recovery tracking (pillars P4 and P5)

ROLE: You are a senior product-minded backend engineer who closes the loop from finding to fix to measured recovery. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-7D.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Turn a confirmed find into a fix and measure whether sales really came back.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create server/engine/closure.py (pure) and server/app/services/closure_service.py: on a confirmed phantom verdict write a stock_adjustments row, reset the SKU-store filter state, and compute a reorder suggestion = expected demand x lead time (lead time is a stated, editable assumption in the config).
T2. Track sales after the fix against expected demand in the recovery_tracking table to produce a measured recovery with an interval. Never expose measured recovery before the configured minimum number of confirmed fixes.
T3. Create the store-health aggregation (phantom-rate estimate with uncertainty, trend, cause mix, blind-spot count) into store_health_weekly and a weekly digest builder.
T4. Implement the undo window: reversing a verdict within the window reverses the adjustment and the reset.
T5. Tests in server/tests/integration/test_closure.py: a scripted synthetic simulation where fixed items resume selling shows measured recovery close to the planted truth (report as synthetic); non-phantom verdicts never change stock; undo restores state.
T6. Run make ci.

CONSTRAINTS: Use only columns of the official R1 pack; dev labels are for evaluation or the gated learner of Prompt 9B, never hidden inputs. Never display measured recovery below the minimum number of fixes. Estimates are labelled estimates.

ACCEPTANCE (every item must be true before you stop): Simulation and undo tests pass.

GATE (run each command and paste the real output): pytest server/tests/integration/test_closure.py; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(engine): add fix closure and recovery tracking

Stock adjustment and reorder suggestion on confirmed phantoms, measured
recovery tracking and store health aggregates.
MSG
git push -u origin HEAD; }
```

---

# LAYER 4 — Secure server

**What this layer is:** the rules about who can see what. Login, sessions, permissions, the API, the daily job and the audit trail.
**After it:** an API on port 8000 where a store manager can read only their own store, proven by tests.

### Prompt 11 — Security core

**Copy the box below into Antigravity:**

```text
PROMPT 11 — Security core

ROLE: You are a senior application-security engineer who builds authentication, sessions, invites, CSRF defence, scoping and tamper-evident audit logs. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-11.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Real authentication, authorisation, sessions, invites and the audit chain, replacing the stub login.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create server/app/security/passwords.py: Argon2id hashing (record chosen parameters in docs/adr/0004-argon2.md), common-password rejection, constant-time compare.
T2. Create server/app/security/sessions.py: opaque random 256-bit session ids; store only a hash in the sessions table; cookie HttpOnly, Secure when HTTPS, SameSite=Lax; idle and absolute timeouts; new id on login; revoke on logout and on password change.
T3. Create server/app/security/lockout.py and rate_limit.py: lockout with back-off after failed logins; in-process rate limits for login, sign-up, invite, reset, upload and export (document that this protects a single instance only). Uniform responses so account existence is not revealed.
T4. Create server/cli/create_admin.py (`python -m cli.create_admin`): asks for the password at a prompt (never an argument or env var).
T5. Create server/app/services/access_service.py: admin creates single-use invite codes bound to a role and store scope with expiry (store only a hash); sign-up with a valid invite creates the account with exactly that scope; access requests stay pending and grant nothing until an admin approves and assigns scope; admin-issued one-time password-reset link (no email service). Nobody can choose their own role or store.
T6. Create server/app/security/csrf.py: require a custom header and check Origin on every state-changing request.
T7. Create server/app/security/policy.py: central deny-by-default policy mapping route to role and store scope, used by a FastAPI dependency; the request's Scope is built only from server records, never from the body.
T8. Create middleware for security headers (CSP without unsafe-inline for scripts, X-Content-Type-Options, Referrer-Policy, Permissions-Policy, frame-ancestors none, HSTS when HTTPS) and request size limits.
T9. Create server/app/security/audit.py: append-only hash-chained audit writer and `uv run python -m cli.verify_audit` (from server/).
T10. Replace the stub login from Prompt 4B with the real one; keep make submit and the skeleton page working.
T11. Tests under server/tests/security/: cross-store read blocked; brute force locks; CSRF-less POST rejected; headers present; session fixation prevented; invite reuse and expiry fail; access request grants nothing until approved; tampering with an audit row is detected; no secret appears in logs.
T12. Run make ci and fix failures.

CONSTRAINTS: Role and store ids never come from the request body. No secrets in logs. Never disable a control to make a test pass.

ACCEPTANCE (every item must be true before you stop): All security tests pass; stub login is gone; audit verify works.

GATE (run each command and paste the real output): pytest server/tests/security -v; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(security): add sessions, invites, RBAC and audit chain

Argon2id, server-side sessions, invite-only sign-up, CSRF checks,
security headers, rate limits and a hash-chained audit log with tests.
MSG
git push -u origin HEAD; }
```

### Prompt 12 — API

**Copy the box below into Antigravity:**

```text
PROMPT 12 — API

ROLE: You are a senior backend API engineer (FastAPI, Pydantic v2) who designs versioned, scoped, tested endpoints. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-12.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: A thin, versioned, documented API.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create server/app/routers/ and server/app/services/ for /v1: auth (login, logout, me, signup-with-invite, access-request, password-reset-with-link); stores (scoped list); daily-list (store, date, objective); candidate detail with evidence; SKU time series (sales vs stock, promo flags, window); verdict create (idempotency key, append-only); impact (get and recalc with overrides); model-lab summaries; insights (HQ systemic queue, blind-spot map, store health and digest, fix card and reorder suggestion); admin (users, invites, approvals, uploads, ingest runs, config versions, audit, data health, run-detect-now); CSV export; /healthz and /readyz returning no data.
T2. All request models forbid unknown fields; all response schemas are explicit allow-lists; pagination caps; one error model; never return ORM objects.
T3. The daily-list endpoint enforces at most 20 and a stable order. The verdict endpoint writes the verdict and, in one transaction, creates a stock adjustment and queues a state reset only when the verdict confirms a phantom.
T4. Export the OpenAPI schema to docs/openapi.json and add a CI check that it is up to date.
T5. Tests in server/tests/integration/test_api_*.py: for EVERY endpoint test no session, wrong role, wrong store, malformed body, oversize body and unknown field.
T6. Run make ci.

CONSTRAINTS: No business logic in routers. No SQL in routers.

ACCEPTANCE (every item must be true before you stop): Negative tests pass for every endpoint; OpenAPI file committed.

GATE (run each command and paste the real output): pytest server/tests/integration -v; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(api): add versioned API with scoped endpoints

Routers, services and allow-list schemas for lists, charts, verdicts,
insights and admin. Negative tests on every endpoint.
MSG
git push -u origin HEAD; }
```

### Prompt 13 — Jobs and feedback loop

**Copy the box below into Antigravity:**

```text
PROMPT 13 — Jobs and feedback loop

ROLE: You are a senior backend engineer who builds idempotent scheduled jobs and a verdict feedback loop. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-13.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Daily operation without human steps.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create CLI commands under server/cli/: ingest, detect (loads saved filter state, applies the new day, writes candidates and chart series), backtest, export-snapshot.
T2. Add admin run-now through a background task with a per-store lock and a timeout; jobs are idempotent and resumable.
T3. Verdict handler: reset the SKU-store state, store the label and reason code, trigger fix closure (Prompt 7D). Conflict rule: the latest verdict by the more senior role wins and history is kept.
T4. Tests in server/tests/integration/test_jobs.py: running detect twice gives identical output; interrupting mid-run then rerunning recovers; a scripted three-day simulation where verdicts change tomorrow's list.
T5. Run make ci make submit.

CONSTRAINTS: Idempotent. No secrets in job logs.

ACCEPTANCE (every item must be true before you stop): Job tests and the three-day simulation pass.

GATE (run each command and paste the real output): pytest server/tests/integration/test_jobs.py; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(jobs): add ingest and detect jobs with feedback loop

Idempotent CLI jobs, saved filter state, verdict handling and a
three-day simulation test.
MSG
git push -u origin HEAD; }
```

### Prompt 13B — Dataset upload and re-run (product path; competition path stays untouched)

**Copy the box below into Antigravity:**

```text
PROMPT 13B — Dataset upload and re-run (product path; competition path stays untouched)

ROLE: You are a senior full-stack data-platform engineer who builds a safe dataset-upload and re-run path without touching the competition path. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-13B.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets, no private network access and NO official data files (data/raw is absent in CI). If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally before you finish.

GOAL: Let an admin upload a new daily table in the web app and run the SAME engine on it, with immutable dataset versions and results that are reproducible from (data fingerprint, config fingerprint, code version). The competition path (file-based `cli.submit` from the official pack) must not change at all.

INPUT: Two separate paths. PATH 1, competition: the submission is reproduced from the official pack in data/ with one command and also on an earlier-ending copy; it never reads uploads, never reads the database for data. PATH 2, product: uploads are stored privately, validated against the same schema map, registered as immutable versions, and run as background jobs. Same inputs must always give the same stored result.

TASKS (execute all, in order):
T0. List existing files; read server/app/services/ingest, server/config/schema_map.yaml, docs/DATA_CONTRACT.md, the jobs code from Prompt 13, the security and API code from Prompts 11 and 12, and docs/API.md.
T1. Migration and models (next free migration number): table `datasets` (id, name, sha256, byte size, row count, date_min, date_max, store count, SKU count, status uploaded|validating|ready|rejected, validation_report path, uploaded_by, created_at, storage_path, schema_map_version) and table `dataset_runs` (id, dataset_id, config_hash, code_version, as_of_from, as_of_to, status queued|running|done|failed|cancelled, progress, started_at, finished_at, result_hash, report_path). Result tables are keyed by run_id. All access goes through scoped repositories; only admins may create datasets or runs.
T2. Storage: write uploads to a private folder under DATA_DIR/uploads/<sha256>/ . The path comes from the content hash, never from the user's file name. Convert to Parquet after validation. Never write uploads into data/raw or any git-tracked folder; add a test that the repository .gitignore covers the upload folder.
T3. Endpoints, versioned and admin-only with the CSRF header and Origin checks from Prompt 11: POST /v1/datasets (multipart: one observations file plus optional store master, SKU master, promotion calendar, holiday calendar, and an optional labels file in dev_truth format), GET /v1/datasets, GET /v1/datasets/{id}, POST /v1/datasets/{id}/runs (as-of date or date range, named config), GET /v1/runs/{id}, GET /v1/runs/{id}/lists?date=&store_id=, POST /v1/runs/{id}/cancel. Streaming upload with a running SHA-256, a hard size limit from the setting MAX_UPLOAD_MB (default 500), and rejection of anything over it before it is fully stored.
T4. Validation (reuse the existing ingest pipeline and schema map, do not write a second one): sniff the file type from its first bytes (CSV or Parquet only), reject archives and executables, limit column count and row length, check required columns (date, store_id, sku_id, units_sold, on_hand_eod, on_promo), types, duplicate keys, negative values, date gaps, share of missing on_hand_eod. Bad rows go to a quarantine report with reasons; a file with a structural problem is rejected with a readable message. CSV cells starting with = + - @ are never written back into exports unescaped.
T5. Idempotence: uploading identical bytes returns the existing dataset (same sha256, no duplicate). Requesting a run with the same (dataset, config_hash, code_version, as_of range) returns the existing finished run instead of recomputing.
T6. Background runs: use the job runner from Prompt 13; one active run per dataset; progress updates; cancellation; resumable after a restart; the engine is called as a pure function with the dataset path, config and as-of date (no database reads inside the engine).
T7. Cold start and honesty: mark stores and SKUs with too little history as `low_evidence` in the results instead of scoring them as normal. If a labels file was uploaded, compute precision@20 with the local scorer and store it with the run; if not, the run says 'accuracy unmeasured' and the API never returns an accuracy number.
T8. Separation tests (server/tests/integration/test_datasets.py): (a) `cli.submit` output on the synthetic sample is byte-identical before and after an upload and a run exist; (b) uploading the same file twice gives one dataset; (c) running the same config twice gives identical result_hash; (d) a truncated copy of a dataset gives identical lists for every date whose D-1 is in the truncated data (as-of equality); (e) hostile files are rejected: a renamed executable, a zip, an oversize file, a Parquet with the wrong types, a CSV with duplicate keys; (f) a manager or analyst gets 403 on every dataset endpoint; (g) no upload path ever appears in git status. Use only the small synthetic sample in CI.
T9. Document in docs/API.md and a new docs/DATASETS.md: the two paths, the lifecycle (uploaded, validated, ready, run, results), what makes a result reproducible, limits, and how to re-run an old result. Add the datasets screen requirements for Prompt 22 (upload with progress, validation report, run button, compare two versions).
T10. Run the full local gate (make ci, or its underlying commands if make is missing) and fix until green.

CONSTRAINTS: Never change the behaviour of the competition path. Never store an upload in git or in data/raw. Never run uploaded content as code. No second ingest implementation. No accuracy number without labels. Official data files are never needed in CI.

ACCEPTANCE (every item must be true before you stop): The separation and determinism tests pass; hostile uploads are rejected; two identical uploads make one dataset; identical runs give identical result_hash; cli.submit output is unchanged; docs/DATASETS.md exists; local gate green.

GATE (run each command and paste the real output): pytest server/tests/integration/test_datasets.py -v; a before/after checksum of submission/R1_predictions.csv generated from the synthetic sample; the local gate.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into Git Bash (or WSL / macOS / Linux terminal) in the repo root. It refuses to commit if a secret, raw-data or database file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i:**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(data): add dataset upload and versioned re-run (product path)

Admin-only uploads, immutable dataset versions with SHA-256, validation and
quarantine, background runs with reproducible results. Competition path unchanged.
MSG
git push -u origin HEAD; }
```


### Prompt 14 — Logging and audit views

**Copy the box below into Antigravity:**

```text
PROMPT 14 — Logging and health counters

ROLE: You are a senior site-reliability engineer who adds structured logging and health counters without leaking data. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-14.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Visibility without leaking secrets.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Add structured JSON logging with request ids and no secrets or personal data (server/app/logging.py).
T2. Add a test that scans captured logs for secret-like patterns (session ids, passwords, connection strings) and fails the build if found.
T3. Add simple counters on GET /v1/admin/health: requests, failures, job durations, quarantine rate, auth failures.
T4. Run make ci.

CONSTRAINTS: No secrets or personal data in logs.

ACCEPTANCE (every item must be true before you stop): Log-scan test passes; health endpoint is admin-only.

GATE (run each command and paste the real output): pytest -k logscan; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(obs): add structured logging and health counters

JSON logs without secrets and a test that fails on secret patterns.
MSG
git push -u origin HEAD; }
```

### Prompt 14B — Containerise (Docker Compose)

**Copy the box below into Antigravity:**

```text
PROMPT 14B — Containerise (Docker Compose)

ROLE: You are a senior DevOps engineer who containerises applications securely (Docker, Compose, non-root, no secrets in images). You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-14B.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Anyone, including an evaluator, can start the whole product with one command, and the same images can later run on AWS.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md, docs/ARCHITECTURE.md).
T1. Create server/Dockerfile and web/Dockerfile. IMPORTANT: the Python project root is server/, so build the API image with server/ as the build context (`docker build -f server/Dockerfile server`), copy pyproject.toml, uv.lock, app, engine, cli and config into the image, install with `uv sync --frozen --no-dev`, and run `uvicorn app.main:app`. The web image builds from web/ using the Next.js standalone output. Both are multi-stage builds, non-root user, no secrets baked in, pinned base image versions, minimal runtime layers, a HEALTHCHECK that calls /healthz for the API.
T2. Create compose.yaml with services web and api and a named volume for the SQLite database and Parquet data. Add a profile `postgres` that adds a postgres:16 service with a volume, not exposed outside the Compose network. Only the web port is published.
T3. Read all settings from environment (an .env file), never from the image. Add `.dockerignore` files so .env, data/raw, node_modules and caches are never copied into images.
T4. Add make targets: `docker-up`, `docker-down`, `docker-test` (run the server test suite inside the api image).
T5. Add a one-command demo path in docs/SETUP.md: cp .env.example .env, edit secrets, `make docker-up`, `make seed-synthetic` inside the container, open the web address.
T6. Add a CI job that builds both images and runs a container smoke test against /healthz.
T7. Run docker build and docker compose up, hit /healthz through the web port, run `make docker-test`, then `docker compose down`. If Docker is not installed on this machine, say so and do everything that does not need it; do not pretend it ran.

CONSTRAINTS: No secrets in images or git. Containers run as non-root. The database port is never published.

ACCEPTANCE (every item must be true before you stop): Images build; compose starts; /healthz answers through the web container; tests pass in the container (or the report says Docker was unavailable).

GATE (run each command and paste the real output): docker compose ps; curl of /healthz; make docker-test output.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
chore(docker): add Dockerfiles and Compose setup

Multi-stage non-root images, compose with optional Postgres profile,
dockerignore files, make targets and a CI image build with smoke test.
MSG
git push -u origin HEAD; }
```

---

# LAYER 5 — Frontend (the first impression)

**What this layer is:** everything the judges see. A bright, warm, retail-native visual language (README §7: "The Shadow Shelf"), one persistent 3D scene behind the pages, a scroll-driven story, then the real product. It must also work as a plain, fast 2D app when 3D is unavailable.
**After it:** landing story, Login and Sign-up, store twin, Today's 20, SKU chart, fix card, HQ queue, blind-spot map, store health, verify mode, impact, model lab, admin.

**Design review step (applies to every visual prompt):** after building, capture screenshots (desktop 1440×900 and phone 390×844) and write a short critique against README §7.2 (anti-slop rules) and §7.3 (colour). List anything that looks templated and fix it before reporting. **YOU** also look at every screenshot; reject anything that feels generic and say why in the next prompt.

### Prompt 15 — Design system and app shell

**Copy the box below into Antigravity:**

```text
PROMPT 15 — Design system and app shell

ROLE: You are a senior product designer-engineer who builds a bright, original design system and app shell in Next.js, Tailwind and Radix. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-15.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: A bright, tokenised design system and an app shell wired to the real API.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create web/lib/tokens.ts and CSS variables from README section 7.3 (colours) and 7.4 (type). Load Bricolage Grotesque, DM Sans and JetBrains Mono with next/font (self-hosted); record each font licence in docs/adr/0003-fonts-colour.md.
T2. Create scripts/contrast_check.ts (run with `pnpm contrast`) that computes WCAG contrast for every text/background token pair and exits non-zero below 4.5:1 (3:1 for large text and UI). Add it to make lint and CI. Adjust token values if needed and record the final values in the ADR.
T3. Choose one open-licence icon set (record its licence) and create web/components/ui/Icon.tsx with one stroke weight.
T4. Create restyled Radix-based primitives and retail components in web/components/retail/: PriceTagRow (shelf-edge list row), BarcodeDivider, StampLabel (type label), StickerBadge, TapeStrip.
T5. Generate a typed API client from docs/openapi.json into web/lib/api/; set up TanStack Query; implement cookie-session auth with the CSRF header; role route guards; error boundaries; skeletons matching final layout; app shell with store switcher; configure Next.js rewrites so /api goes to BACKEND_URL.
T6. Replace the skeleton page's plain list with the shell (keep it reachable).
T7. Tests: Vitest for tokens and guards; Playwright for login and route guard behaviour.
T8. Design review: take screenshots at 1440x900 and 390x844 into reports/screens/, write a short critique against README sections 7.2 (anti-slop rules) and 7.3 (colour), and fix anything that looks templated before reporting.
T9. Run make ci.

CONSTRAINTS: Light theme only. No gradients except same-hue tonal steps; no purple, violet or indigo; no glassmorphism; no emoji. No secrets in the bundle; no tokens in browser storage.

ACCEPTANCE (every item must be true before you stop): Contrast script passes in CI; login and guards work end to end; screenshots and critique exist.

GATE (run each command and paste the real output): pnpm contrast output; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(web): add design system and app shell

Colour and type tokens with a contrast check in CI, retail components,
typed API client, auth flow and route guards.
MSG
git push -u origin HEAD; }
```

### Prompt 15B — Login and Sign-up pages

**Copy the box below into Antigravity:**

```text
PROMPT 15B — Login and Sign-up pages

ROLE: You are a senior full-stack engineer and accessibility specialist who builds secure Login and Sign-up flows. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-15B.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Designed Login, Sign-up (invite code or access request), pending and reset screens.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create web/app/(auth)/login, signup, pending and reset-password pages using the design system.
T2. Split layout: a live miniature shelf scene (instanced, cheap, honours quality tiers; on phones it becomes a short banner) beside the form.
T3. Forms: labels (not placeholders only), visible focus, show/hide password, field-level errors, password-manager friendly, helpful rate-limit and lockout messages that do not reveal whether an account exists. The client never sends a role or store id.
T4. Sign-up: invite code field plus an alternative request-access form; show the pending-approval screen after a request.
T5. Playwright tests: a valid invite signs up with exactly its scope; a reused or expired invite fails; an access request creates a pending record that cannot log in; screenshots at both viewports.
T6. Design review: take screenshots at 1440x900 and 390x844 into reports/screens/, write a short critique against README sections 7.2 (anti-slop rules) and 7.3 (colour), and fix anything that looks templated before reporting.
T7. Run make ci.

CONSTRAINTS: All server rules from Prompt 11 apply.

ACCEPTANCE (every item must be true before you stop): Tests pass; pages look designed, not default.

GATE (run each command and paste the real output): Playwright output; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(web): add login and sign-up pages

Invite-code sign-up, access request, pending and reset screens with
end-to-end tests.
MSG
git push -u origin HEAD; }
```

### Prompt 16 — 3D engine layer

**Copy the box below into Antigravity:**

```text
PROMPT 16 — 3D engine layer

ROLE: You are a senior creative technologist (React Three Fiber, GLSL shaders, Lenis, GSAP) who builds award-level but performance-safe 3D foundations. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-16.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: One persistent 3D stage that is smooth by construction: persistent canvas, scroll-scrubbed camera rail, instanced shader-animated shelf, reactive hover, render gating and auto-downgrading tiers.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md, docs/ARCHITECTURE.md).
T1. Create docs/adr/0001-motion-references.md. Open each URL in README section 7.7 in the browser. For each site write, in your own words, the signature technique, what we borrow as a TECHNIQUE, and what is original to us. Starting hypotheses to verify (not facts): a persistent canvas in the layout with the camera moving between routes (Unseen-style); camera moving along a pre-authored curve; separate or swapped scenes for big transitions; reactive cursor and hover colour changes (Noomo, Lusion style); scroll-driven WebGL navigation. Copy no assets, layouts, code, text or branding. If a site cannot be opened, say so in the ADR.
T2. Persistent stage: create web/three/Stage.tsx, one React Three Fiber canvas mounted ONCE in web/app/layout.tsx (outside any route) so it survives navigation, fixed behind content, `pointer-events: none` except where a scene opts in. Create the scene registry web/three/scenes/index.ts and a route-to-camera-preset map (position, look-at target, fov) in web/three/cameraPresets.ts; on route change the camera DAMPS to the new preset inside useFrame using refs (no React state per frame). Heavy scene modules are loaded with dynamic import only when needed.
T3. Smooth scroll, exact wiring, in web/lib/motion.ts: create Lenis ONCE; `lenis.on('scroll', ScrollTrigger.update)`; `gsap.ticker.add((time) => lenis.raf(time * 1000))`; `gsap.ticker.lagSmoothing(0)`; Lenis autoRaf off (GSAP's ticker is the only loop); destroy and remove listeners on unmount. Known mobile pitfalls: do NOT enable Lenis `syncTouch` and do NOT use `ScrollTrigger.normalizeScroll`; on touch devices keep native touch scrolling and only read the scroll position. Set `ScrollTrigger.config({ ignoreMobileResize: true })`. Debounce ScrollTrigger.refresh and call it once after fonts and the canvas are ready. Expose scroll progress (0 to 1) as a ref/store updated outside React. prefers-reduced-motion disables Lenis and all scrubbing.
T4. Scroll-scrubbed camera rail: create web/three/cameraRail.ts: a CatmullRomCurve3 for camera position and a second curve for the look-at target, sampled by scroll progress with `getPointAt`, then damped. Sections are named ranges of progress (acts), defined in one table so the landing page (Prompt 17) and the store twin (Prompt 18) reuse it. Unit-test the sampler (monotonic, clamped, no NaN at 0 and 1).
T5. Instanced shelf generator: web/three/ShelfInstances.tsx using ONE InstancedMesh for boxes. Per-instance data lives in InstancedBufferAttributes (state, score, hover, seed) updated in place when data changes; animation (breathing, phantom dissolve, hover lift) is done in the vertex shader from uniforms (uTime, uProgress) so the CPU does no per-instance work per frame. Shared geometry and materials created once and reused; never create objects inside the frame loop.
T6. Custom materials and shaders in web/three/materials/: (a) clay: flat colour with a soft stepped light ramp, no environment maps on low, no PBR cost; (b) phantom dissolve: noise threshold that removes the box with a flat-colour edge, leaving (c) a dotted outline (pattern in the fragment shader on a slightly larger back-face shell or line segments) and (d) a soft contact-shadow blob drawn as one instanced plane with a procedural radial falloff (no shadow maps on medium or low). Palette values come from the CSS variables in README 7.3; no purple, no gradients across the screen. Explain every shader, uniform and attribute in docs/ARCHITECTURE.md (section 'Shaders').
T7. Reactive cursor and hover: damp the pointer position into a uniform; hovering a box lifts it and changes its colour (colour change is a single attribute write); pick with a throttled raycast (<= 30 Hz) against the InstancedMesh or a cheap CPU grid lookup; on touch devices use tap, not hover. A magnetic-hover helper for buttons (web/lib/magnetic.ts) that is disabled on touch and under reduced motion.
T8. Render gating: `frameloop="demand"` when nothing animates; call `invalidate()` from the scroll handler, the pointer handler and the GSAP ticker only while something moves; pause on `document.hidden`; stop rendering when the canvas is off-screen (IntersectionObserver) or when a scene is not in the camera frustum (frustum check helper). A debug counter proves frames stop when idle.
T9. Quality tiers in web/three/quality.ts: high, medium, low, static. Budgets to implement and then verify by measurement: pixel-ratio caps (high 2, medium 1.5, low 1); instance caps (high 1200, medium 800, low 300); postprocessing only on high; the heavy chunks (postprocessing, text rendering) are loaded only on high via dynamic import; import three by named imports so the bundler can tree-shake; choose modules per tier so low and static ship less code to phones. A frame-time monitor downgrades one tier at a time (and never upgrades within a session). Hidden debug panel (press D): force a tier, show frame time, draw calls and triangles from renderer.info.
T10. Section and route transitions: a flat-colour wipe (CSS clip-path, no gradients) between routes and acts, coordinated with the camera move; total blocking time under 600 ms; focus moves to the new page heading; reduced motion replaces it with an instant cut. Implement with the App Router template/transition provider so back and forward buttons work.
T11. Text: all real copy is DOM text, readable before the canvas boots. Implement your own per-line reveal with CSS masks and GSAP (do not depend on paid GSAP plugins unless you have verified the current licence terms; if used, record it in an ADR). Fonts self-hosted with next/font (README 7.4), preloaded, with `font-display: swap`.
T12. Lifecycle and fallbacks: dispose geometries, materials and textures on unmount; poster fallback when WebGL is unavailable or context is lost (handle webglcontextlost and restored); honour prefers-reduced-motion and the static tier (the static tier renders NO canvas and is a complete designed page).
T13. Tests (Vitest): quality tier selection, camera rail sampler, magnetic helper off on touch. Playwright: page loads with zero console errors in each tier (force tiers through the debug hook); the canvas element is the SAME node after navigating between two routes (persistent stage); static tier has no canvas; frames stop when idle. Note that headless Chromium uses software rendering so its frame times are pessimistic.
T14. Design review: screenshots at 1440x900 and 390x844 into reports/screens/, a critique against README 7.2 (anti-slop rules) and 7.3 (colour), and fix anything that looks templated before reporting.
T15. Run make ci and make e2e. Fix until green.

CONSTRAINTS: No per-frame React state. No unbounded allocation in the frame loop. Procedural geometry only (no downloaded models). No assets or code copied from reference sites. No Lenis syncTouch, no normalizeScroll.

ACCEPTANCE (every item must be true before you stop): debug overlay works; tier downgrade demonstrated by throttling; zero console errors in every tier; the canvas persists across routes; frames stop when idle; the 3D chunk size is measured and written to docs/EVIDENCE.md; make ci and make e2e pass.

GATE (run each command and paste the real output): Playwright output; make ci; the measured 3D chunk size.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(web): add 3D engine layer with quality tiers

Persistent canvas, Lenis with ScrollTrigger, clay and phantom
materials, auto-downgrading tiers and static fallback.
MSG
git push -u origin HEAD; }
```

### Prompt 17 — Scroll-story landing

**Copy the box below into Antigravity:**

```text
PROMPT 17 — Scroll-story landing

ROLE: You are a senior creative developer who builds scroll-driven storytelling with a persistent 3D canvas, readable DOM text and a full static fallback. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-17.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: The first impression: a bright nine-act scroll story.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Read docs/adr/0001-motion-references.md from Prompt 16 (create it per Prompt 16 T1 if it is missing). Write docs/plans/landing-choreography.md: for each of the nine acts, the scroll range, the camera rail position, what moves, the colour wipe, the DOM copy and the mobile behaviour.
T2. Create web/app/page.tsx and web/app/(landing)/acts/Act0..Act8.tsx implementing the nine acts in README 7.5. Use the camera rail and motion helpers from Prompt 16 (do not create a second scroll system or a second canvas). Flat colour wipes between acts are driven by scroll progress. Pin at most two acts on desktop and none on touch devices. The phantom reveal (a box dissolving while its shadow and dotted outline stay) is the hero moment: it must be readable and meaningful, not decoration. Hover or tap on a shelf box shows a retail-style price-tag card with a made-up synthetic SKU.
T3. Write short, concrete copy using the R1 example and figures from the synthetic sample (labelled synthetic). Real DOM text must be readable before the 3D boots.
T4. The static tier must be a designed scroll page with CSS wipes and still imagery, not a broken page. Every beat must read well at 390 px width. No auto-playing audio. No real dataset content on the public page.
T5. Write a Playwright scroll script that scrolls through every act, fails on console errors and saves per-act screenshots at both viewports.
T6. Run Lighthouse (performance and accessibility) for desktop and throttled mobile, save the reports to reports/perf/, and record frame times with browser and device in docs/EVIDENCE.md. List any misses honestly. Also record the transfer size of the landing page in each tier.
T7. Design review: take screenshots at 1440x900 and 390x844 into reports/screens/, write a short critique against README sections 7.2 (anti-slop rules) and 7.3 (colour), and fix anything that looks templated before reporting.
T8. Run make ci and make e2e. Fix until green.

CONSTRAINTS: Nothing animated without meaning. No dark sections, no gradients.

ACCEPTANCE (every item must be true before you stop): Scroll script passes with zero console errors; Lighthouse files saved; screenshots exist.

GATE (run each command and paste the real output): Playwright scroll output; Lighthouse report paths; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(web): add scroll-story landing page

Nine-act story with colour wipes, readable DOM text, static tier and
recorded Lighthouse and frame-time evidence.
MSG
git push -u origin HEAD; }
```

**YOU:** open it on your phone, note any stutter with the phone model.

### Prompt 18 — Store twin (command centre)

**Copy the box below into Antigravity:**

```text
PROMPT 18 — Store twin (command centre)

ROLE: You are a senior creative technologist who builds an interactive, instanced 3D data scene that stays accessible. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-18.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: The same 3D language inside the product.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create web/app/(app)/stores/[id]/twin/page.tsx and web/three/scenes/StoreTwin.tsx: one instanced shelf wall for the selected store; solid clay colour for confirmed stock, outline-and-shadow for suspicion with intensity from the score.
T2. Hover or tap shows a SKU card and changes the box colour (single attribute write); selecting flies the camera with the damped camera helpers from Prompt 16 and opens the detail drawer; filters for type, category and score; the top 20 pulse gently through a shader uniform (no per-instance CPU work). The picking method is the one from Prompt 16 (throttled).
T3. Provide the same information as an accessible list with a keyboard path to every SKU.
T4. Update instance attributes in place; never recreate geometry. Capture frame times with 800 instances.
T5. Playwright tests: select a SKU by keyboard; a cross-store URL shows an error state with no data.
T6. Design review: take screenshots at 1440x900 and 390x844 into reports/screens/, write a short critique against README sections 7.2 (anti-slop rules) and 7.3 (colour), and fix anything that looks templated before reporting.
T7. Run make ci and make e2e. Fix until green.

CONSTRAINTS: About 800 instances must stay smooth on the medium tier.

ACCEPTANCE (every item must be true before you stop): Tests pass; frame-time capture saved.

GATE (run each command and paste the real output): Playwright output; frame-time file path; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(web): add store twin command centre

Instanced shelf wall with selection, filters and an accessible list.
MSG
git push -u origin HEAD; }
```

### Prompt 19 — Today's 20, SKU detail and fix card

**Copy the box below into Antigravity:**

```text
PROMPT 19 — Today's 20, SKU detail and fix card

ROLE: You are a senior front-end engineer who builds dense, fast, accessible work screens. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-19.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: The core deliverable, done beautifully.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create web/app/(app)/stores/[id]/today/page.tsx: a virtualised list of PriceTagRow items showing rank, SKU, score (tooltip explains it; not called a probability unless calibration evidence exists), type stamp, one-line reason, system stock, onset estimate and units lost since onset, and the cause hypothesis labelled hypothesis.
T2. Create the detail drawer with the sales-vs-stock chart (ECharts: daily units, on-hand line, promo bands, expected vs actual, silent days and onset window highlighted; pan and zoom), an evidence table, peer comparison and verdict buttons.
T3. Create the Fix card shown after a confirmed phantom: stock correction applied, reorder suggestion with its lead-time assumption visible, recovery tracker.
T4. Add CSV export, an objective switch only if business mode is available, and the empty-slot message (for example: Only 14 items met the confidence floor today).
T5. Playwright tests: list renders at most 20; chart pans and zooms on an emulated phone; verdict updates the list.
T6. Design review: take screenshots at 1440x900 and 390x844 into reports/screens/, write a short critique against README sections 7.2 (anti-slop rules) and 7.3 (colour), and fix anything that looks templated before reporting.
T7. Run make ci.

CONSTRAINTS: Never show a probability claim without calibration evidence.

ACCEPTANCE (every item must be true before you stop): Tests pass; screenshots and critique exist.

GATE (run each command and paste the real output): Playwright output; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(web): add today's 20, SKU chart and fix card

Ranked list, sales-vs-stock chart, evidence, verdicts, CSV export and
the fix card.
MSG
git push -u origin HEAD; }
```

### Prompt 19B — HQ queue, blind-spot map, store health

**Copy the box below into Antigravity:**

```text
PROMPT 19B — HQ queue, blind-spot map, store health

ROLE: You are a senior front-end engineer who builds map-like and queue-style views for HQ analysts. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-19B.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Insight screens for pillars P1, P3 and P5.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create the HQ queue page: systemic issues with affected-store count, duration, combined lost units, expandable store list and status (open, assigned, resolved).
T2. Create the blind-spot map: a grid of SKUs by stores coloured by days-to-detect, with the suggested cycle-count cadence and a printable list.
T3. Create the store health page: phantom-rate estimate with uncertainty, trend, cause mix, blind-spot count and the weekly digest (print view and CSV).
T4. Apply role visibility from README 3.1 (store managers cannot see the HQ queue); label every estimate as an estimate.
T5. Playwright tests per role; screenshots; Design review: take screenshots at 1440x900 and 390x844 into reports/screens/, write a short critique against README sections 7.2 (anti-slop rules) and 7.3 (colour), and fix anything that looks templated before reporting.
T6. Run make ci.

CONSTRAINTS: Estimates are labelled estimates.

ACCEPTANCE (every item must be true before you stop): Role tests pass; screenshots exist.

GATE (run each command and paste the real output): Playwright output; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(web): add HQ queue, blind-spot map and store health

Role-aware insight screens with estimates labelled as estimates.
MSG
git push -u origin HEAD; }
```

### Prompt 20 — Verify mode (mobile first)

**Copy the box below into Antigravity:**

```text
PROMPT 20 — Verify mode (mobile first)

ROLE: You are a senior mobile-web engineer who builds one-handed, offline-tolerant verification flows. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-20.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: A manager can clear the list in minutes on a phone.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create web/app/(app)/verify/page.tsx: one card at a time with large buttons: Stock was wrong (phantom), Stock was fine, Misplaced, Delisted, Couldn't check; after a phantom, a one-tap reason code (receiving error, wrong shelf or mix-up, loss or damage, system glitch, other); optional counted quantity.
T2. Add a progress ring and a short undo window.
T3. Create web/lib/offlineQueue.ts: an IndexedDB queue with idempotency keys, retry and visible sync state; keep queued verdicts when the session expires and resend after login.
T4. Constraints: 360x800 minimum, touch targets at least 44 px, no hover-only controls, reduced-motion support.
T5. Playwright mobile emulation tests: complete 20 verdicts; offline simulation queues then syncs; double-tap creates no duplicates.
T6. Design review: take screenshots at 1440x900 and 390x844 into reports/screens/, write a short critique against README sections 7.2 (anti-slop rules) and 7.3 (colour), and fix anything that looks templated before reporting.
T7. Run make ci.

CONSTRAINTS: No hover-only controls.

ACCEPTANCE (every item must be true before you stop): Tests pass on mobile emulation.

GATE (run each command and paste the real output): Playwright output; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(web): add mobile verify mode with offline queue

Card flow, reason codes, undo window and IndexedDB queue with
idempotent retries.
MSG
git push -u origin HEAD; }
```

### Prompt 21 — Impact and Model Lab

**Copy the box below into Antigravity:**

```text
PROMPT 21 — Impact and Model Lab

ROLE: You are a senior front-end and analytics engineer who visualises evidence and uncertainty honestly. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-21.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Make the evidence visible and trustworthy.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create the Impact page: an arithmetic ladder (inputs, episodes, recovered revenue, margin, check cost, net), editable assumptions with instant recompute, an uncertainty band, a sensitivity chart, tags assumption or data-derived, and a measured-recovery panel that appears only after the minimum number of confirmed fixes.
T2. Create the Model Lab page: backtest versus baselines with intervals, ablation bars (including systemic demotion), per-store breakdown, and a synthetic or real badge that cannot be hidden. Show a reliability curve only when calibration data exists.
T3. Every headline number links to its source report, commit and dataset hash (from the API).
T4. Playwright tests: editing an assumption changes the net figure; badge is always visible.
T5. Design review: take screenshots at 1440x900 and 390x844 into reports/screens/, write a short critique against README sections 7.2 (anti-slop rules) and 7.3 (colour), and fix anything that looks templated before reporting.
T6. Run make ci.

CONSTRAINTS: All numbers come from the API, none hard-coded.

ACCEPTANCE (every item must be true before you stop): Tests pass; sources linked.

GATE (run each command and paste the real output): Playwright output; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(web): add impact and model lab pages

Arithmetic ladder, uncertainty, measured-recovery panel, backtest and
ablation views with a synthetic or real badge.
MSG
git push -u origin HEAD; }
```

### Prompt 22 — Admin and data health

**Copy the box below into Antigravity:**

```text
PROMPT 22 — Admin and data health

ROLE: You are a senior full-stack engineer who builds admin and data-health tooling safely. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-22.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Operability and trust.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create admin pages: invite management (create single-use code bound to role and store with expiry, revoke, see use), access-request queue with approve or deny and scope assignment, user and store-access management, admin-issued password reset links.
T2. Datasets screen on the Prompt 13B API: upload with progress (observations file plus optional masters, calendars and labels), mapping preview and validation report, quarantine browser, dataset list with fingerprints, run button with progress, and a compare view of two dataset versions. Show 'accuracy unmeasured' when no labels were uploaded.
T3. Config versions with diff and rollback (audited); audit viewer with a verify button; job status; health.
T4. Playwright tests: a hostile upload is rejected with a readable message; a config rollback changes the next run and is audited; an invite cannot be used twice.
T5. Design review: take screenshots at 1440x900 and 390x844 into reports/screens/, write a short critique against README sections 7.2 (anti-slop rules) and 7.3 (colour), and fix anything that looks templated before reporting.
T6. Run make ci.

CONSTRAINTS: Destructive actions need a fresh login.

ACCEPTANCE (every item must be true before you stop): Tests pass.

GATE (run each command and paste the real output): Playwright output; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(web): add admin console

Invites, approvals, users, uploads, quality reports, config versions,
audit viewer and job status.
MSG
git push -u origin HEAD; }
```

---

# LAYER 6 — Hardening

**What this layer is:** proving it works. Speed, phones, accessibility, tests and an attack pass by a "different person".

### Prompt 23 — Performance, mobile, accessibility

**Copy the box below into Antigravity:**

```text
PROMPT 23 — Performance, mobile, accessibility

ROLE: You are a senior web-performance and accessibility engineer who proves speed with captures, not claims. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-23.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Prove speed and usability with captures, not claims.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Audit with emulated phones (CPU 4x throttle, slow 4G) using Lighthouse and Playwright traces; save captures under reports/perf/.
T2. Fix bundle size (analyse with the Next.js bundle analyser and cut), font loading, long tasks, memory leaks across route changes, instance counts per tier, scroll jank. 3D-specific checks: the 3D chunk loads lazily and not on the login page; low and static tiers ship less code than high; draw calls and triangles per scene (renderer.info) are inside the tier budget; heap size after 10 route changes does not grow; frames stop when idle; no Lenis syncTouch or normalizeScroll anywhere (grep and show); ScrollTrigger.refresh is not called in a loop; textures, if any, are compressed.
T3. Accessibility pass: keyboard paths, focus-visible, ARIA for custom widgets, contrast, screen-reader text for facts shown only in 3D, reduced motion.
T4. Record before and after numbers in docs/EVIDENCE.md with device and browser.
T5. Ask the human to open the landing page and the store twin on a real phone and record the model, browser and any stutter in docs/EVIDENCE.md under 'real device'; until that note exists, say 'real-device smoothness unverified' everywhere.
T6. Run make ci and make e2e. Fix until green.

CONSTRAINTS: No FPS or Lighthouse number without a capture file.

ACCEPTANCE (every item must be true before you stop): Agreed budgets pass, or every miss is listed with a reason.

GATE (run each command and paste the real output): Lighthouse report paths; make ci; the grep proving syncTouch and normalizeScroll are absent.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
perf(web): tune performance, mobile and accessibility

Bundle, font and scroll fixes, accessibility pass, captures stored in
reports/perf with before and after numbers.
MSG
git push -u origin HEAD; }
```

### Prompt 24 — Test completion

**Copy the box below into Antigravity:**

```text
PROMPT 24 — Test completion

ROLE: You are a senior QA and test-automation engineer who closes coverage gaps and flakiness. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-24.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Fill every gap in the test suite.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Add engine property tests where missing; API contract tests from docs/openapi.json; security tests: an IDOR matrix across every endpoint and role, brute force, CSRF, header snapshot, upload abuse, log secret scan.
T2. Add Playwright journeys for manager, analyst and admin, and a visual smoke test with tolerance.
T3. Add a simple load test of the daily-list endpoint (a lightweight tool such as a Python script with httpx) and record the results honestly.
T4. Enforce coverage thresholds from RULES.md; print the coverage report.
T5. Run make test from a clean clone in a temporary folder.

CONSTRAINTS: No test may be weakened.

ACCEPTANCE (every item must be true before you stop): make test is green from a clean clone; coverage thresholds met.

GATE (run each command and paste the real output): make test output; coverage summary.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
test: complete engine, API, security and e2e suites

Fill coverage gaps, add IDOR matrix, upload abuse, log secret scan,
visual smoke and a basic load test.
MSG
git push -u origin HEAD; }
```

### Prompt 25 — Independent security review

**Copy the box below into Antigravity:**

```text
PROMPT 25 — Independent security review

ROLE: You are an independent application-security reviewer (read-only mindset, attacker mindset) who finds and fixes weaknesses with proof. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-25.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Attack our own work as an outsider would.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Using README section 6 and docs/THREAT_MODEL.md (create it if missing), actively try each threat against the running stack: IDOR on every route, session theft and fixation, CSRF, mass assignment, injection through filters and exports, upload bombs, rate-limit bypass, verbose errors, CORS, vulnerable dependencies, secrets in git history and in the web bundle.
T2. Write docs/SECURITY.md: an ASVS Level 1 style checklist marked pass, fail or not applicable with the evidence (test name or scan output) for each, plus residual risks.
T3. Fix every fail and add a regression test for each; rerun the checks.
T4. Run pip-audit, pnpm audit and gitleaks and store the outputs in reports/security/.

CONSTRAINTS: No pass without a test or scan output.

ACCEPTANCE (every item must be true before you stop): Checklist complete; every fail fixed or listed as residual risk.

GATE (run each command and paste the real output): Scan outputs; pytest server/tests/security.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
docs(security): add independent review and fix findings

ASVS-style checklist with evidence, fixes for failures and listed
residual risks.
MSG
git push -u origin HEAD; }
```

---

# LAYER 7 — Cloud (Phase B; only after Layers 1–6 are green)

**What this layer is:** the same product on free hosting. Browser → Vercel (Next.js, forwards `/api`) → Render (FastAPI) → Supabase (Postgres).
**After it:** a live link, with Postgres row-level security as a second isolation barrier.

### Layer 7 manual work (YOU) — do these before Prompt 26

1. **Supabase:** create an account → New project → choose a name, a strong database password (save it in a password manager) and the nearest region → wait until it is ready → open the project's *Connect* panel and copy the **connection string for the pooler** (if a connection fails, try the other string types; check Supabase docs). Do **not** use the `anon` or `service_role` keys anywhere. Note: free projects pause after a week of inactivity, have no automatic backups, and allow 500 MB.
2. **Where the string goes:** your local `.env` (for running migrations and loading data from your laptop) and later the Render dashboard. Never GitHub, never chat.
3. **Render:** New → Web Service → connect the GitHub repo → root directory `server` → free instance → environment variables from the "Environment values reference" table near the top of this file → health check path `/healthz`. The agent supplies exact build and start commands in `docs/SETUP.md`. Free services sleep after 15 minutes and take about a minute to wake.
4. **Vercel:** import the repo → root directory `web` → set `BACKEND_URL` to the Render address → deploy.
5. **Back in Render:** set `ALLOWED_ORIGINS` to the Vercel address and `COOKIE_SECURE=true`.

### Prompt 26 — Postgres adapter and row-level security

**Copy the box below into Antigravity:**

```text
PROMPT 26 — Postgres adapter and row-level security

ROLE: You are a senior database engineer (PostgreSQL, row-level security, migrations). You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-26.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Add the second isolation barrier (Phase B only; do this after the local product is green).

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create a Postgres repository adapter that passes the same repository tests as SQLite (parameterise the test fixtures over both adapters; use a local Postgres or a throwaway container if available).
T2. Add a migration enabling row-level security on every store-scoped table with policies based on a per-transaction setting for the allowed store ids; the API connects as a non-owner role that cannot bypass policies; migrations use a separate admin credential used only from the laptop or CI.
T3. Make audit_log and verdicts reject UPDATE and DELETE for the API role.
T4. Tests: the database blocks cross-store reads even when the application-level Scope check is removed (remove it in the test only).
T5. Update ci.yml: add a `postgres` job that uses a `services: postgres:16` container (ephemeral, reachable only from the job, so a throwaway password written in the workflow is acceptable; it is not a real secret) and sets TEST_DATABASE_URL. The Postgres-parameterised tests skip locally with a clear reason when TEST_DATABASE_URL is unset, but in CI they must run, and the job must fail if zero Postgres tests ran.
T6. Run make ci locally (Postgres tests skipped or run against your local Postgres) and report which.

CONSTRAINTS: Never use the Supabase anon or service_role keys; use a connection string only. No secrets in git.

ACCEPTANCE (every item must be true before you stop): Both adapters pass the same suite; RLS tests pass.

GATE (run each command and paste the real output): pytest output for both adapters.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(db): add Postgres adapter with row-level security

Same repository tests on both adapters; RLS blocks cross-store reads
at the database level.
MSG
git push -u origin HEAD; }
```

### Prompt 27 — Load data and deploy

**Copy the box below into Antigravity:**

```text
PROMPT 27 — Load data and deploy

ROLE: You are a senior cloud/DevOps engineer who deploys to free tiers safely and documents rollback. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-27.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Put the same product on free hosting (Phase B).

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Make export-snapshot write only precomputed candidates, chart series and app state to the target database; print the measured database size against a 300 MB budget and stop if exceeded.
T2. Write docs/SETUP.md cloud section and docs/RUNBOOK.md: Render and Vercel settings, environment variables, health check path, wake-up and weekly keep-alive notes, smoke test steps (login, daily list, chart, verdict).
T3. Create scripts/smoke_test.py that runs the smoke steps against a base URL.
T4. Document a manual database export (the free plan has no automatic backups) and a tested restore into a scratch database.

CONSTRAINTS: No secrets in git.

ACCEPTANCE (every item must be true before you stop): Smoke test passes locally; size report printed; restore documented and tried.

GATE (run each command and paste the real output): Smoke test output; size report.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
chore(deploy): add cloud deployment, snapshot export and runbook

Snapshot loader with size report, smoke test, backup and restore notes.
MSG
git push -u origin HEAD; }
```

**YOU:** run the smoke test on your phone, log in weekly, and wake the API two minutes before any live demo.

### Prompt 27A — Deploy on AWS single box (Phase B1, optional)

**Copy the box below into Antigravity:**

```text
PROMPT 27A — Deploy on AWS single box (Phase B1, optional)

ROLE: You are a senior AWS engineer who deploys a single-host Docker Compose stack securely and cheaply. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-27A.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: A live link on AWS using the same Docker images, with real Postgres and row-level security, plus a backup path to S3.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md, docs/ARCHITECTURE.md).
T1. Write docs/DEPLOY_AWS.md with exact, numbered steps for a single EC2 instance of a free-plan-eligible type (check the AWS Free Tier page for the current list), Docker and Docker Compose installed, a private S3 bucket (encryption on, public access blocked), and the security group rules: only 80 and 443 open to the world; SSH only from my IP or not at all.
T2. Create compose.aws.yaml (extends compose.yaml): web, api, postgres:16 with a volume, and a reverse proxy for HTTPS. Provide TWO documented HTTPS options and clearly mark which needs a domain: (1) reverse proxy with automatic certificates on my own domain; (2) CloudFront in front of the instance for a default HTTPS address. Do not pick one silently; list the trade-offs in the doc.
T3. Create scripts/aws_backup.sh: daily Postgres dump compressed and copied to the S3 bucket, plus scripts/aws_restore.sh and a documented restore drill into a scratch database.
T4. Run the Postgres migrations including the row-level-security migration from Prompt 26 against the instance database through a separate admin credential used only for migrations; the API uses the non-owner role.
T5. Create scripts/smoke_test.py (extend it if it exists) to test login, daily list, chart and verdict against a base URL.
T6. Write a cost-safety section: create an AWS Budget alarm first, note that the credits page does not say what happens when credits end, and list every resource to delete after the event.
T7. Everything that needs my AWS account (creating the instance, bucket, keys, budget, domain) is written as numbered MANUAL steps for me; do not invent credentials or run AWS commands without them.

CONSTRAINTS: No access keys in git or in images. Prefer an instance role to long-lived keys. The database port is never public. Do not claim AWS facts you did not check; point to the official page.

ACCEPTANCE (every item must be true before you stop): docs/DEPLOY_AWS.md is complete and consistent with compose.aws.yaml; scripts pass shellcheck if available; the smoke test runs locally against the Compose stack.

GATE (run each command and paste the real output): Smoke test output against the local compose stack; a list of manual steps remaining.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
docs(aws): add single-instance AWS deployment guide and scripts

Compose override for AWS, backup and restore scripts, smoke test and
cost-safety checklist. Manual account steps documented.
MSG
git push -u origin HEAD; }
```

**YOU:** do the manual AWS steps M25–M28 first, then follow `docs/DEPLOY_AWS.md`.

---

# LAYER 8 — Demo and event day

### Prompt 28 — Demo mode, proof page, runbook

**Copy the box below into Antigravity:**

```text
PROMPT 28 — Demo mode, proof page, runbook

ROLE: You are a senior reliability engineer who prepares an offline-capable demo, a proof page and a runbook. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-28.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Something you can demo even with no Wi-Fi.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Create `make demo`: one command that boots API and web with data preloaded and no internet, creating demo users with random passwords printed once.
T2. Create a guided tour route (landing, store, Today's 20, chart, verify on phone, impact, model lab, proof page).
T3. Create an admin Proof page with buttons that run and display the causality test, the cross-store block test and the audit-chain verification with real output.
T4. Create offline snapshot mode: if the API is unreachable the web app shows a bundled synthetic snapshot stored in IndexedDB, clearly labelled offline demo, synthetic.
T5. Write docs/RUNBOOK.md (start, stop, reset demo, common failures) and docs/QA.md with evidence-backed answers only.
T6. Time a cold start and record it; then repeat with the network disabled.

CONSTRAINTS: Demo data is always labelled synthetic or real.

ACCEPTANCE (every item must be true before you stop): make demo works from a clean clone; offline mode works.

GATE (run each command and paste the real output): Timed cold start notes.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(demo): add offline demo mode and proof page

One-command local demo, guided tour, live proof buttons and offline
snapshot mode.
MSG
git push -u origin HEAD; }
```

**YOU:** record a screen capture as a last-resort fallback.

### Prompt 29 — Absorb the surprise challenge (use on the day)

**Copy the box below into Antigravity (replace the bracketed text first):**

```text
PROMPT 29 — Absorb the surprise challenge

ROLE: You are a senior staff engineer who absorbs a surprise requirement without breaking invariants. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-29.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Implement the organisers' on-site requirement without breaking any invariant, through the documented extension points.

INPUT (replace the brackets before pasting): [PASTE THE ORGANISERS' REQUIREMENT VERBATIM]

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Restate the requirement in your own words in docs/plans/PROMPT-29.md; list ambiguities; decide a default for each (ask me only if blocked).
T2. Choose which registry it belongs to (ingest adapter, detector feature, objective, or view) per docs/EXTENDING.md and write the smallest design as an ADR in docs/adr/.
T3. Write the tests FIRST, including edge cases and a regression proof that causality, the 20-per-store-per-day cap and store isolation still pass.
T4. Implement as a new module plus registration plus a config flag, touching existing layers only through public interfaces. Keep main runnable at every step.
T5. Add a UI surface only if the challenge needs one, in the existing design language (README 7.2 and 7.3).
T6. Update docs and docs/EVIDENCE.md; run `make submit` and the scorer again to prove the original path still works.
T7. Run make ci (and make e2e if the web app changed). Fix until green.

CONSTRAINTS: No rewrite of existing layers. No hardcoding to the example. No weakened tests.

ACCEPTANCE (every item must be true before you stop): The new requirement works and is tested; invariants pass; make submit still works; ci green.

GATE (run each command and paste the real output): make ci; make submit and scorer output; the invariant test output.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat: add module for on-site challenge

Implement the new requirement through the registries with tests first
and a regression proof of core invariants.
MSG
git push -u origin HEAD; }
```

### Prompt 30 — Maintenance and repair (keep in reserve)

Each box is a separate prompt. Replace the bracketed text before pasting.

#### 30a — Bug

```text
PROMPT 30a — Bug

ROLE: You are a senior debugging engineer who finds root causes and adds regression tests. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-30a.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Find the root cause of a reported bug, fix it minimally, and prove it with a regression test.

INPUT (replace the brackets before pasting): [symptom, steps, expected, actual, logs]

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Reproduce the bug with a failing automated test. Show it fail.
T2. Find the root cause and explain it in at most 5 lines in docs/plans/PROMPT-30a.md.
T3. Make the smallest fix. Do not refactor unrelated code.
T4. Run the full suite; add a RUNBOOK note if operators could hit this.
T5. Run make ci (and make e2e if the web app changed). Fix until green.

CONSTRAINTS: No weakened tests. No unrelated changes.

ACCEPTANCE (every item must be true before you stop): The regression test fails before and passes after; the full suite and CI are green.

GATE (run each command and paste the real output): the failing test output, then the passing output, then make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
fix: <short description of the bug>

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```

#### 30b — Performance regression

```text
PROMPT 30b — Performance regression

ROLE: You are a senior performance engineer who finds regressions by measurement. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-30b.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Restore performance by measurement, not guesswork.

INPUT (replace the brackets before pasting): [metric: FPS / LCP / p95 latency / job time]; went [X] to [Y]

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Capture a profile of the regression (browser trace, Lighthouse, or server profiler) into reports/perf/.
T2. Name the top three causes with evidence from the capture.
T3. Fix them in order of impact, one at a time, re-measuring the same way after each.
T4. Record before and after in docs/EVIDENCE.md with device and browser.
T5. Run make ci (and make e2e if the web app changed). Fix until green.

CONSTRAINTS: No number without a capture file. No fix without a measurement.

ACCEPTANCE (every item must be true before you stop): After is better than before by a recorded margin or every miss is explained; ci green.

GATE (run each command and paste the real output): the before and after captures; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
perf: <metric> back to <target>

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```

#### 30c — Dependency upgrade

```text
PROMPT 30c — Dependency upgrade

ROLE: You are a senior release engineer who upgrades dependencies safely. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-30c.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Upgrade one dependency safely.

INPUT (replace the brackets before pasting): [package] from [old] to [new]

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Upgrade ONLY this package (and what it forces) and regenerate the lockfile.
T2. Run make ci and make e2e and the audits. Fix breakage in the code, never by weakening tests.
T3. Record the upgrade in docs/adr/ if behaviour or API usage changed.

CONSTRAINTS: One package per commit. No unrelated upgrades.

ACCEPTANCE (every item must be true before you stop): All gates and audits pass; lockfile updated.

GATE (run each command and paste the real output): make ci; make e2e; audit output.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
chore(deps): upgrade <package> to <version>

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```

#### 30d — Security incident

```text
PROMPT 30d — Security incident

ROLE: You are a senior incident-response engineer who contains, fixes and documents security incidents. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-30d.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Contain, investigate, fix and document a security incident without destroying evidence.

INPUT (replace the brackets before pasting): [description]

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Contain: tell me which secrets to rotate and sessions to revoke (do not rotate secrets yourself), and disable the affected route behind a flag.
T2. Preserve logs and verify the audit chain (`uv run python -m cli.verify_audit` (from server/)).
T3. Scope the impact from the audit log; write a timeline in docs/SECURITY.md.
T4. Fix the root cause with a regression test.
T5. Run make ci (and make e2e if the web app changed). Fix until green.

CONSTRAINTS: Never delete logs. Never print secrets.

ACCEPTANCE (every item must be true before you stop): Contained, scoped, fixed with a regression test; audit chain verifies; ci green.

GATE (run each command and paste the real output): verify-audit output; the regression test; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
fix(security): <incident summary>

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```

#### 30e — Data problem

```text
PROMPT 30e — Data problem

ROLE: You are a senior data-quality engineer who diagnoses and repairs data problems without touching raw files. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-30e.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Diagnose a data problem and repair it without touching raw files.

INPUT (replace the brackets before pasting): [symptom]

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Decide whether the data or the code is wrong, with evidence.
T2. Fix the code or the contract, never hand-edit canonical data.
T3. Re-run ingestion idempotently and compare row counts before and after.
T4. Add a regression test using a tiny fixture.
T5. Run make ci (and make e2e if the web app changed). Fix until green.

CONSTRAINTS: Never modify data/raw. Never hand-edit canonical tables.

ACCEPTANCE (every item must be true before you stop): Ingestion re-runs idempotently; counts explained; regression test added; ci green.

GATE (run each command and paste the real output): ingestion re-run output; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
fix(data): <ingest problem summary>

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```

#### 30f — Score drift

```text
PROMPT 30f — Score drift

ROLE: You are a senior ML-operations engineer who investigates score drift. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-30f.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Investigate a fall in verified precision without overfitting to the latest window.

INPUT (replace the brackets before pasting): verified precision fell from [X] to [Y]

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Check data shifts first (promotions, range changes, closures) with evidence.
T2. If a change is justified, propose it only through the backtest harness with a time-ordered split, never tuning on the latest window.
T3. Apply the change behind a config flag and record an ADR.
T4. Run make ci (and make e2e if the web app changed). Fix until green.

CONSTRAINTS: Do not tune on the latest window. Never use hidden labels.

ACCEPTANCE (every item must be true before you stop): The cause is explained with evidence; any change is backtest-gated and flagged; ci green.

GATE (run each command and paste the real output): backtest before and after; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
fix(engine): <drift cause>

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```

#### 30g — Rollback

```text
PROMPT 30g — Rollback

ROLE: You are a senior release engineer who rolls back safely. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-30g.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Roll back safely to a known release.

INPUT (replace the brackets before pasting): release [tag]

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Revert the application to the tag (describe the commands; the human runs git operations).
T2. Run the documented migration downgrade only if it is safe; otherwise explain why not.
T3. Verify /healthz and the smoke tests.
T4. Write the event in the audit log and docs/RUNBOOK.md.

CONSTRAINTS: Never destroy data. Never force-push.

ACCEPTANCE (every item must be true before you stop): Health and smoke tests pass on the old release; the event is recorded.

GATE (run each command and paste the real output): healthz output; smoke test output.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
revert: roll back to <tag>

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```

#### 30h — New feature

```text
PROMPT 30h — New feature

ROLE: You are a senior staff engineer who adds features through the documented extension points. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-30h.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Add a feature through the documented extension points without breaking invariants.

INPUT (replace the brackets before pasting): [feature]

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Write an ADR placing the feature (registry, layer, flag).
T2. Write tests first.
T3. Implement the smallest version.
T4. Document it and confirm the invariants (causality, 20 per store-day, isolation) still pass.
T5. Run make ci (and make e2e if the web app changed). Fix until green.

CONSTRAINTS: No cross-layer shortcuts. No new dependency without an ADR.

ACCEPTANCE (every item must be true before you stop): Feature works, tested, documented; invariants pass; ci green.

GATE (run each command and paste the real output): make ci; the invariant test output.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat: <feature>

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```

#### 30i — Fix a red GitHub Actions run

Use this whenever the Actions tab shows a red cross. Paste the failing job name and the first error lines (never secrets).

```text
PROMPT 30i — Fix a red GitHub Actions run

ROLE: You are a senior CI/CD engineer who turns a red GitHub Actions run green by fixing root causes. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-30i.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Turn a failing GitHub Actions run green by fixing root causes, not by disabling checks.

INPUT (replace the brackets before pasting): [PASTE THE FAILING JOB NAME AND ITS LOG LINES; never paste secrets]

TASKS (execute all, in order):
T0. List existing files; read .github/workflows/ci.yml and docs/CI.md.
T1. Identify the failing job and the first real error in the log (not the last line).
T2. Reproduce locally with the same command from docs/CI.md (make ci, make e2e, or the specific step). Show it fail.
T3. Fix the root cause. Typical causes: a version difference between CI and local, a missing system dependency (for example Playwright browsers), a test that depends on a file or secret that CI does not have, a lockfile that is out of date, an audit finding (record an allowlist entry with reason and expiry only if no fix exists), a formatting difference.
T4. Rerun the same command until it passes, then run make ci in full.
T5. If the workflow itself must change, change it minimally and validate the YAML. Never remove a job, never add `continue-on-error`, never skip or weaken a test.
T6. Write two lines in docs/CI.md under 'Known pitfalls' describing this failure and its fix.

CONSTRAINTS: No disabled checks. No secrets in the workflow. No unrelated changes.

ACCEPTANCE (every item must be true before you stop): The failing command passes locally; the cause is documented; the workflow is not weaker than before.

GATE (run each command and paste the real output): the failing output; the passing output; make ci. HUMAN GATE: after pushing, the Actions run is green.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
ci: fix failing workflow run

Root cause, fix and the command that now passes locally.
MSG
git push -u origin HEAD; }
```

### Prompt 31 — Final truth audit (run last, as a skeptic)

**Copy the box below into a NEW Antigravity session:**

```text
PROMPT 31 — Final truth audit

ROLE: You are an independent skeptical auditor who verifies every claim against evidence. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-31.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Verify every public claim against evidence, as an independent skeptic.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Extract every factual claim (metrics, 'secure', 'fast', 'tested', 'supports X') into docs/audit/claims.md.
T2. For each claim find the command or test that supports it and RE-RUN it now. Table: claim / evidence / re-run result / verdict (supported, unsupported, contradicted).
T3. Remove or reword every unsupported or contradicted claim, or mark it [Target].
T4. Confirm synthetic results are labelled synthetic everywhere including the UI; confirm the score is not called a probability unless calibration evidence exists.
T5. Confirm no secrets in git history or the web bundle (run gitleaks and grep the built bundle), no real dataset in git, lockfiles committed.
T6. Clone the repo fresh into an empty folder, follow the README exactly, and list every failed step; fix wording or setup steps that were wrong.
T7. Confirm the latest GitHub Actions run on the default branch is green (ask me to confirm if you cannot see it).
T8. Write the final docs/EVIDENCE.md and a ten-line honest summary: complete, partial, missing.

CONSTRAINTS: Change no features in this pass except claim wording and broken setup steps. You are the auditor, not the author.

ACCEPTANCE (every item must be true before you stop): Every claim has a verdict; the fresh-clone run is documented; ci green.

GATE (run each command and paste the real output): docs/audit/claims.md; the fresh-clone log; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
docs: apply final claim audit

Reword or remove unsupported claims, finalise EVIDENCE.md and the
fresh-clone setup steps.
MSG
git push -u origin HEAD; }
```

---

# LAYER 9 — Stretch (Phase C)

Only after Layer 8. Each box is a separate prompt.

#### S1 — Learned demand model (gated experiment)

```text
PROMPT S1 — Learned demand model (gated experiment)

ROLE: You are a senior machine-learning engineer who runs a gated, honest experiment and is happy to report "no gain". You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-S1.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Test whether a learned demand model improves the statistical one. Keep it only if the backtest proves it.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md, docs/ARCHITECTURE.md).
T1. Create server/cli/train_demand.py: build features from past data only (SKU-store recent rates, weekday, promotion flag, store format, trend, lagged sales), train a LightGBM model with a Poisson-type objective on a rolling past window, exclude suspicious stretches and stock-out days, validate with rolling-origin time splits (never random splits).
T2. Save the model under models/ with a version file containing the dataset hash, commit hash, parameters and validation metrics.
T3. Add a pluggable demand backend in server/engine/demand.py (statistical or learned) selected by config; the learned one loads the saved model; fall back to statistical if the model file is missing or the gate says OFF.
T4. Create the gate: run the backtest with both backends on earlier windows and write reports/ml_gate.json; the learned model is ON only if it improves precision@20 beyond the bootstrap interval. Otherwise the gate says OFF and the report says tried, no gain.
T5. Tests: no row from day t or later is used when predicting day t (perturbation test); the model file version must match the dataset hash or the engine refuses to load it; the gate is honoured.
T6. Run make backtest with both backends and make ci.

CONSTRAINTS: Never train on or look at the organisers hidden evaluation labels. Training happens only in the CLI, never inside the API. No GPU or cloud training service.

ACCEPTANCE (every item must be true before you stop): Gate report exists with a clear ON or OFF verdict and numbers; tests pass.

GATE (run each command and paste the real output): reports/ml_gate.json; make backtest output; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(ml): add gated learned demand model

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```

#### S2 — Admin two-factor (TOTP)

```text
PROMPT S2 — Admin two-factor (TOTP)

ROLE: You are a senior application-security engineer adding TOTP two-factor for admins. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-S2.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Admins must pass a second factor (TOTP) at login.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Add TOTP enrolment (secret shown once as a QR code and text; stored encrypted with a key from the environment, never in git), recovery codes stored hashed, and a verification step in the admin login path.
T2. Rate-limit TOTP attempts; allow one step of clock drift; reject replay of the same code.
T3. Write tests: success, wrong code, replay, lockout, recovery code single use.
T4. Document recovery in docs/RUNBOOK.md (admin-issued reset).
T5. Run make ci (and make e2e if the web app changed). Fix until green.

CONSTRAINTS: No secret in logs or git. Only admins in this prompt.

ACCEPTANCE (every item must be true before you stop): Admin login needs TOTP; tests pass; ci green.

GATE (run each command and paste the real output): make ci; the TOTP tests.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(security): add admin TOTP

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```

#### S3 — Shared rate limits and cache (Redis)

```text
PROMPT S3 — Shared rate limits and cache (Redis)

ROLE: You are a senior backend engineer adding shared rate limits and caching. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-S3.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Only needed if more than one API instance runs: shared rate limits and caching.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Define a RateLimiter interface with the current in-memory implementation and a Redis implementation selected by an environment variable; add a Redis service only under a Compose profile.
T2. Keep behaviour identical across implementations and test both with the same suite (Redis tests run in CI only with a service container).
T3. Document when to enable it.
T4. Run make ci (and make e2e if the web app changed). Fix until green.

CONSTRAINTS: Default stays in-memory. No new public port.

ACCEPTANCE (every item must be true before you stop): Both implementations pass the same tests; ci green.

GATE (run each command and paste the real output): make ci; both test runs.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(security): add shared rate limiting

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```

#### S4 — Metrics and dashboards

```text
PROMPT S4 — Metrics and dashboards

ROLE: You are a senior SRE adding metrics and dashboards. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-S4.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Expose operational metrics safely.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Add a /metrics endpoint (request counts, latency histograms, job durations, queue sizes) reachable only from the internal network or with admin auth; no store, SKU or user identifiers in labels.
T2. Add an optional Compose profile with a metrics scraper and one dashboard definition file.
T3. Tests: the endpoint is not public and contains no identifiers.
T4. Run make ci (and make e2e if the web app changed). Fix until green.

CONSTRAINTS: Optional profile only. No personal or store data in metrics.

ACCEPTANCE (every item must be true before you stop): Metrics work and are protected; ci green.

GATE (run each command and paste the real output): make ci; the test output.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
feat(obs): add metrics and dashboards

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```

#### S5 — Load testing and container scanning

```text
PROMPT S5 — Load testing and container scanning

ROLE: You are a senior performance and supply-chain-security engineer adding load tests and container scanning. You own this prompt end to end: plan it, write the code and tests, run the gate, fix failures at the root cause, and report honestly. You do not touch work that belongs to other prompts.

Read README.md and RULES.md first; they are binding. Never claim what you did not run.

REPO FACTS: the Python project root is server/ (pyproject.toml there; modules app, engine, cli; run `uv run python -m cli.<name>` from server/). server/tests run in CI; server/tests_real need the official pack in data/raw and run only locally (make verify-real), never in CI. This is Windows: if `make` is missing, run the Makefile target's underlying commands (read the Makefile) and use `corepack pnpm`; say which you ran. Official data: the R1 pack in git-ignored data/raw (setting RAW_DATA_DIR). Config: server/config/schema_map.yaml and submission_format.yaml. Never modify data/raw/evaluate.py. ADRs: use the next free number.

EXECUTION MODE (read carefully):
- This prompt is ONE batch of tasks. Create a task list from TASKS below and execute ALL of them, in order, in this single run. Do not stop after planning, after writing documentation, or after the first task.
- Do not wait for approval of your plan. Write a plan of at most 15 lines to docs/plans/PROMPT-S5.md and carry on. Stop only if you are blocked by a missing input or a decision that changes the design; then state exactly what you need.
- Task 0 is always: list the existing files and read those related to this prompt. Extend existing files. Never recreate or overwrite work from earlier prompts. Never create files that belong to later prompts.
- Write real code and real tests; documents alone do not complete this prompt.
- Do NOT run git commit or git push. The human does that.
- If a command fails, fix the cause and rerun until it passes. Never skip, weaken or delete a test to get green.
- Keep GitHub Actions green: everything you add must pass .github/workflows/ci.yml with no secrets and no private network access. If you add a check, a dependency or a service, update ci.yml in this same prompt and run the same commands locally (make ci) before you finish.

GOAL: Measure capacity and scan images, and record real results.

TASKS (execute all, in order):
T0. List existing files and read those related to this prompt (and README.md, RULES.md).
T1. Write a load test script (k6 or Locust, whichever installs cleanly; verify) for the daily-list and login endpoints with a documented ramp.
T2. Run it against the local Compose stack with synthetic data; save results under reports/perf/ with machine details.
T3. Scan both images with a container scanner (Trivy or Grype; verify availability); record findings; fix or allowlist with reason and expiry.
T4. Add the scan as a non-blocking-but-reported CI job only if it can run without secrets; otherwise document the local command.
T5. Run make ci (and make e2e if the web app changed). Fix until green.

CONSTRAINTS: Never load-test someone else's server. No number without a saved capture.

ACCEPTANCE (every item must be true before you stop): Results and scans saved and summarised honestly; ci green.

GATE (run each command and paste the real output): load test output; scan output; make ci.

FINISH: print (a) files created, (b) files changed, (c) the gate output, (d) the Report: Done / Not done / Evidence / Risks / Next. Then stop. Do not commit.
```

**After the Gate is green, paste this into your terminal (it refuses to commit if a secret or raw-data file is staged, then commits and pushes. Afterwards open the GitHub Actions tab: the run must turn green before you start the next prompt; if it is red, use Prompt 30i):**

```bash
git status --short
git add -A
git diff --cached --name-only | grep -E '(^|/)\.env$|^data/raw/|\.(db|sqlite3?)$' && echo "STOP: a secret or data file is staged. Run: git reset" || { git commit -F - <<'MSG'
test: add load tests and container scan

What changed, why, and the evidence (test or command output).
MSG
git push -u origin HEAD; }
```


---

## Appendix A — Priorities and timeline

Event: ZENITH '26, 17 to 19 Dec 2026; the 36-hour on-site build is 18 Dec; the surprise challenge is revealed on site. Times below are IST and are guesses, not measurements; re-plan after every gate.

**Non-negotiable:** a green CI baseline (M34); Prompts 8, 9 and 10B (a better, validated, reproducible submission); the invariant and as-of tests; honest README and `docs/EVIDENCE.md`; the final audit (Prompt 31).
**Next most valuable (product):** Prompt 13B (upload and re-run) once 11 to 13 exist; and 9B (if M31 allows), Prompt 10 (rupees), Login/Sign-up and Today's 20 with the sales-vs-stock chart (Prompts 11, 12, 15B, 19), the landing page with the static fallback (Prompts 16, 17), pillars P1 and P4 in basic form (7A, 7D).
**First to trim:** Store health digest, Admin polish (22), Model Lab details (21), blind-spot map visuals (19B), Layer 7 cloud, Layer 9.

| When | Do | Checkpoint |
|---|---|---|
| Now (Fri 18 Dec, early) | M34 (push, Actions green), M30, M31 question to the organisers; Prompt 8 | dev score vs 0.3965 recorded |
| Hours 0 to 4 | Prompt 9, then 9B if allowed, then 10B | validated zip; as-of check 0 differences |
| Hours 4 to 8 | Prompt 29 as soon as the surprise challenge is known; Prompt 10 | invariants and as-of still green |
| Hours 8 to 20 | Prompts 7A, 7D, 11, 12, 13, 13B (if time), 15, 15B, 16, 17, 19 | CI green after each |
| Hours 20 to 30 | Prompts 18, 20, 23, 24, 25 as time allows; re-run 9 and 10B | budgets met or misses listed |
| Hours 30 to 36 | Prompt 28 demo mode, Prompt 31 audit, rehearsal, fallback video, final zip | final audit done; zip re-validated |

If you are behind at hour 14, freeze features and spend the rest on tests, the static tier, demo mode, the audit and the final zip.

## Appendix B — Working with Antigravity

- One prompt per task. Every box repeats the repository facts; do not trim them.
- Reject any plan that changes the stack in README section 5.1 or moves the Python project out of `server/`.
- Ask for command output, not summaries; run the Gate yourself.
- Commit after each green gate and look at the Actions tab.
- If an agent invents a library function, tell it to read the library's real documentation or run it first.

## Appendix C — Honest limits

- No prompt in this file has been run by its author. Prompts 8 to 10B were written from your Prompt 7R report, the official README, `evaluate.py`, `baseline.py` and measurements of the label files; the exact state of your repository beyond that report was not inspected.
- The test-window score cannot be known: its labels are hidden. Only dev scores exist, and 13 dev stores are not 12 test stores.
- Whether training on public dev labels is allowed was not stated in the pack text I read; M31 resolves it.
- The Participant Coding Guidelines text was not available to this edit; Prompt 10B follows it only if you save it (M32).
- 3D smoothness on a real phone is unknown until measured. Free-tier and AWS facts were checked 2026-12-13 to 2026-12-17 and can change. Antigravity's exact settings were not verified.
- The 3D techniques come from public case studies and community answers found by search; the agent must open the reference sites itself (Prompt 16, task 1) and record what it saw.
