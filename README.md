# Phantom Radar

**Find the products your inventory system says are on the shelf, but customers cannot buy.**

TalentAP Mega Hackathon 2026 · Retail R1 ("The Phantom Stock-Out Detector") · **Team Trailblazers, MLRIT Hyderabad**

> **Notice on guidelines & data:** All reported evaluation metrics come from public `dev_labels.csv` / `dev_truth.csv` on the official **synthetic** R1 pack (`dev labels, synthetic pack`). The 12 `test_hidden` evaluation labels (`2026-09-03..2026-09-30`) are hidden and never accessed or estimated. The standalone external `docs/participant_guidelines.md` file was not provided in this workspace; this README follows `data/raw/README.md` rules 6–8, rule 12 topics, and [RULES.md](FULL_CODE/RULES.md).

---

## 1. What Phantom Radar Does

A store's ERP says SKU X has 6 units in stock, so the system stops reordering and keeps the item listed online — yet the shelf is physically empty (lost, stolen, damaged, or misplaced). Phantom Radar ranks at most **20 SKUs per store per day** before opening using strictly causal (`<= D - 1`) daily sales, on-hand stock, promotions, holidays, and master attributes, outputting:

1. **Official Ranked List (`submission/R1_predictions.csv`):** `date, store_id, sku_id, rank, confidence, reason, predicted_type` covering all 25 stores across `2026-09-03..2026-09-30`.
2. **Evidence-Based Reasons & Stretch Typing:** Pure template-rendered plain-English reasons plus `predicted_type` (`phantom`, `misplaced`, `delisted`, or blank) with delisted decoy demotion.
3. **Assumption-Tagged Rupee Impact ([docs/IMPACT.md](FULL_CODE/docs/IMPACT.md)):** Transparent financial formula, Monte-Carlo range over assumptions only, and sensitivity table.
4. **Demo Web Skeleton & API:** FastAPI service (`/healthz`, `/v1/stores/{store_id}/daily-list`) behind a Next.js App Router frontend (`/skeleton`).

---

## 2. Official Submission Zip Layout

Inside the submitted `Trailblazers_R1.zip`:

```text
<teamID>_R1.zip
├── README.md                        # This setup, methodology, and evidence guide
├── .gitignore                       # Ignores data/raw/*, data/parquet/*, models/, .env, .venv/, node_modules/, dist/
├── submission/
│   └── R1_predictions.csv           # Submitted predictions (25 stores x 28 days x 20 = 14,000 rows)
└── FULL_CODE/                       # Complete codebase and documentation
    ├── Makefile
    ├── CI.md / PROMPT.md / RULES.md
    ├── server/                      # Python 3.12+ engine, FastAPI app, CLIs, Alembic migrations, tests
    ├── web/                         # Next.js TypeScript frontend + Vitest + Playwright
    ├── scripts/                     # validate_submission.py, verify_asof.py, package_submission.py, check_ci.py
    ├── data/
    │   ├── raw/.gitkeep             # Place official pack files here locally (git-ignored)
    │   ├── parquet/.gitkeep
    │   └── samples/                 # Committed small synthetic CI fixtures (3 stores x 40 SKUs x 120 days)
    ├── docs/                        # DATA_CONTRACT.md, SCORER.md, ENGINE.md, IMPACT.md, LIST_BEHAVIOUR.md, EVIDENCE.md, adr/
    └── reports/                     # Committed validation, backtest, as-of, and impact reports
```

*(When running directly inside a raw git checkout without the `FULL_CODE/` wrapper, omit the `FULL_CODE/` prefix in the paths below.)*

---

## 3. Data Placement & One-Line Reproduction

### Prerequisites
- Python `>= 3.12` (tested on `3.13.7`) + [`uv`](https://docs.astral.sh/uv/)
- Optional for web demo: Node.js `>= 22` + `corepack pnpm`

### Step 1: Place or Point to the Official R1 Pack Data
Place the unpacked R1 data files (`daily_sales_inventory.parquet`, `store_master.csv`, `sku_master.csv`, `promotion_calendar.csv`, `holiday_calendar.csv`, `dev_labels.csv`, `dev_truth.csv`) either anywhere on disk and pass `--data-dir <path>` directly, or under `FULL_CODE/data/raw/data/` (which is git-ignored).

### Step 2: One-Line Reproduce Command (from the code folder inside the zip)

**Linux / macOS (`bash`):**
```bash
cd FULL_CODE/server && uv sync --locked && uv run python -m cli.submit --data-dir /path/to/R1_pack/data --out-dir ../../submission
```

**Windows (`PowerShell`):**
```powershell
cd FULL_CODE\server; uv sync --locked; uv run python -m cli.submit --data-dir C:\path\to\R1_pack\data --out-dir ..\..\submission
```

What this single command does on a clean clone:
1. Installs pinned dependencies cleanly from `uv.lock`.
2. If `FULL_CODE/models/learned_ranker.json` is absent, deterministically trains the LightGBM + Platt ranker using strictly `dev_truth.csv` from `dev_labelled` stores (`seed=42`, ~87s) — never reading `test_hidden` stores.
3. Reads `daily_sales_inventory.parquet` via DuckDB using data strictly `<= D - 1` for each target date `D`, carries forward missing `on_hand_eod` across feed outages, treats store-wide zero-sales days as closed, excludes `on_hand <= 0`, and writes `R1_predictions.csv` into `--out-dir`.

### Step 3: Validate Format & Official Scorer

**Linux / macOS:**
```bash
python FULL_CODE/scripts/validate_submission.py submission/R1_predictions.csv --store-master /path/to/R1_pack/data/store_master.csv
python /path/to/R1_pack/evaluate.py --submission FULL_CODE/reports/R1_predictions_dev.csv --truth /path/to/R1_pack/data/dev_truth.csv --out FULL_CODE/reports/r1_dev_score.json
```

**Windows (`PowerShell`):**
```powershell
FULL_CODE\server\.venv\Scripts\python.exe FULL_CODE\scripts\validate_submission.py submission\R1_predictions.csv --store-master C:\path\to\R1_pack\data\store_master.csv
FULL_CODE\server\.venv\Scripts\python.exe C:\path\to\R1_pack\evaluate.py --submission FULL_CODE\reports\R1_predictions_dev.csv --truth C:\path\to\R1_pack\data\dev_truth.csv --out FULL_CODE\reports\r1_dev_score.json
```

---

## 4. As-Of Check Commands (No-Look-Ahead Proof, Rules 6–8)

To run the submission generator against any **earlier-ending** copy of `daily_sales_inventory.parquet`:

**Linux / macOS:**
```bash
cd FULL_CODE/server && uv run python -m cli.submit --data-dir /path/to/truncated_data --out-dir /tmp/asof_out --no-eval
```

**Windows (`PowerShell`):**
```powershell
cd FULL_CODE\server; uv run python -m cli.submit --data-dir C:\path\to\truncated_data --out-dir $env:TEMP\asof_out --no-eval
```

To run the automated multi-cutoff as-of verification (`2026-09-10`, `2026-09-17`, `2026-09-24` + dev cutoff `2026-07-15`, writing `FULL_CODE/reports/asof_check.json`):

```bash
cd FULL_CODE && server/.venv/Scripts/python.exe scripts/verify_asof.py --data-dir /path/to/R1_pack/data   # Windows
cd FULL_CODE && server/.venv/bin/python scripts/verify_asof.py --data-dir /path/to/R1_pack/data          # Linux/macOS
```

When the data table ends on day `T`, `cli.submit` automatically emits every window date `D` for which `D - 1 <= T` exists and skips dates whose `D - 1` is absent, producing **0 differing rows** relative to the full submission.

---

## 5. Running the Demo Web App & Backend API

1. Seed local synthetic database (or ingest data) and start API on `:8000`:
   ```bash
   cd FULL_CODE/server
   uv sync --locked
   uv run alembic upgrade head
   uv run python -m cli.seed_synthetic
   uv run python -m cli.detect_basic
   uv run uvicorn app.main:app --port 8000
   ```
2. In a second terminal, start Next.js on `:3000`:
   ```bash
   cd FULL_CODE/web
   corepack pnpm install --frozen-lockfile
   corepack pnpm dev --port 3000
   ```
3. Open `http://localhost:3000/skeleton` (proxies `/api/*` to FastAPI; note `/v1/stores/{store_id}/daily-list` currently uses a temporary dev stub user until the auth layer prompts are applied).

---

## 6. Architecture Summary

```mermaid
flowchart LR
    Files[Raw Parquet + CSV Masters] --> Demand[demand.py: Hierarchical Rate + Weekday + Promo + Trend]
    Demand --> Filter[filter.py: Causal 2-State Log-Odds HMM]
    Filter --> Features[features.py + typology.py: Evidence + Phantom/Misplaced/Delisted]
    Features --> Rules[optimise.py: Unclipped Score + Delisted Decoy Demotion]
    Rules -->|Top-400 candidates| Learned[learned.py: Gated LightGBM + OOF Platt Calibrator]
    Learned --> Reasons[reasons.py: Template Reasons + Slot Fill to 20]
    Reasons --> CSV[submission/R1_predictions.csv]
    Reasons --> API[FastAPI Scoped Repository -> Next.js Web UI]
```

- **Strict layer isolation (`engine/` imports nothing from `app/`):** enforced by `import-linter` in CI.
- **Zero future data leakage:** verified by perturbation tests (`tests/causality/`), `as_of` equality tests, and `verify_asof.py`.

---

## 7. Method in Plain Words

1. **Causal Expected Demand (`server/engine/demand.py`):** Estimates how many units each `(store, SKU)` should sell on day `D` using only `<= D - 1` data. Thin histories shrink toward peer stores in the same format and chain, with weekday factors by store format (`Hyper`, `Market`, `Express`), damped trends, and Negative Binomial dispersion. Closed store-days (`>= 10` active SKUs all selling `0`) and zero-stock days (`on_hand_eod <= 0`) are excluded. Missing `on_hand_eod` values (including whole-store feed outages) are carried forward causally.
2. **Two-State Log-Odds Filter (`server/engine/filter.py`):** Updates each shelf's suspicion odds daily in log-odds space. Any positive sale (`units_sold > 0`) or genuine stock-out (`on_hand <= 0`) resets suspicion; missing rows add no sales evidence. An **unclipped log-odds** score prevents fast sellers from saturating at `1.0000` ties.
3. **Decoy Control & Typology (`server/engine/typology.py`, `optimise.py`):** Separates chronic chain-wide flat-stock silences (`delisted`, median 37 days in dev) from active `phantom` / `misplaced` shelf errors and demotes predicted delisted decoys behind all eligible non-delisted candidates so they do not waste top-20 slots.
4. **Gated Learned Re-Ranker (`server/engine/learned.py`, `cli/train.py`):** Selects top-400 positive-stock candidates per store-day (`92.90%` recall of positive rows on dev) and scores 40 strictly `<= D - 1` features (never using `store_id`, `sku_id`, `label_split`, or target-day promos) via a deterministic LightGBM binary ranker + 3-class type head (`phantom`, `misplaced`, `delisted`). Out-of-fold Platt scaling calibrates `confidence` as *"estimated hit chance (calibrated on dev stores)"*. Plain-English `reason` text is built purely from deterministic evidence templates (`reasons.py`).
   - **Organiser Gate Note (M31):** Adopted (`EngineConfig.ranker = "learned"`) only because held-out store CV beat the rule ranker cleanly across every store format. Confirm with the R1 organisers that training on public `dev_truth.csv` is allowed; if disallowed, switching back to `EngineConfig.ranker = "rules"` restores the zero-label rule ranker instantly.
5. **Day-to-Day List Behaviour (`docs/LIST_BEHAVIOUR.md`):**
   - Under `repeat_policy: official` (required by non-reactive `evaluate.py`), persistent unfixed shelves stay ranked until data shows stock corrected or sales resume: **`85.03%`** yesterday-to-today overlap, median **`3.0`** consecutive days listed (`p75=7.0`, `p90=16.0`), **`34.80`** distinct shelves checked per store/week, and **`47.94%`** hit rate on repeats vs **`18.57%`** on first-time flags.
   - Under `repeat_policy: product` (`recheck_days=7` after a manager verifies clean/fixed), daily overlap drops to **`54.94%`**, median consecutive days drops to **`1.0`**, distinct shelves checked per store/week doubles to **`69.09`**, and dev `precision@20` increases from `0.4327` to **`0.5507`** (`row recall 0.5627`).

---

## 8. Measured Scores (`dev labels, synthetic pack`)

All numbers below come strictly from the public 13-store `dev_labelled` subset (`2026-06-04..2026-09-02`) of the **synthetic R1 pack**. Hidden test-store performance is unknown.

| Variant | Evaluation Scope | `precision@20` [95% Store Cluster CI] | Row Recall | Episode Recall | Delisted Share | Command |
|---|---|---:|---:|---:|---:|---|
| Official `baseline.py` (`N=7`) | Full dev window (1,183 store-days) | `0.3965` [0.3527, 0.4399] | `0.4051` | `0.1991` | `0.0520` | `uv run python -m cli.backtest` |
| Phantom Radar Rules (Prompt 8) | Full dev window (1,183 store-days) | `0.4327` [0.3905, 0.4738] | `0.4421` | `0.2305` | `0.0038` | `uv run python -m cli.backtest` |
| Phantom Radar Rules (Prompt 8) | Held-out 5-fold unseen-store CV (`>= 2026-07-26`, 507 store-days) | `0.4466` [0.3949, 0.4975] | `0.4448` | `0.2597` | `0.0000` | `uv run python -m cli.train` |
| **Phantom Radar Learned (Prompt 9B)** | **Held-out 5-fold unseen-store CV (`>= 2026-07-26`, 507 store-days)** | **`0.5064`** [0.4523, 0.5649] | **`0.5043`** | **`0.3361`** | **`0.0005`** | `uv run python -m cli.train` |
| Phantom Radar Learned (final dev export) | Full dev window (`evaluate.py` — includes training dates `<= 2026-09-02`) | `0.5877` (ceiling `0.8656`) | `0.6005` | `0.3361` | `0.0003` | `evaluate.py --submission reports/R1_predictions_dev.csv` |

- Per-format held-out unseen-store CV gains (Rules -> Learned): `Express` `0.3955 -> 0.4670` (`+0.0715`), `Hyper` `0.4849 -> 0.5256` (`+0.0408`), `Market` `0.4500 -> 0.5218` (`+0.0718`).
- Rupee-impact arithmetic (`uv run python -m cli.impact`, [docs/IMPACT.md](FULL_CODE/docs/IMPACT.md)): **INR 466,059/yr net** across the 13 measured dev stores (`INR 893,109` gross minus `INR 427,050` check labour); scaled to 25 stores under the stated `store_similarity_scale = 1.0` assumption, **INR 896,268/yr net** (5,000-draw assumption-only Monte-Carlo p5..p95: `INR -26,391 .. INR 1,135,694`).

---

## 9. Limits, Responsible Use & AI Declaration

- **Limits:** `misplaced` is inferred without physical shelf/planogram/RFID sensors and treated as an operational hypothesis. Cross-store scaling from 13 dev stores to 25 chain stores assumes store similarity. Verification labour cost is charged across every top-20 check including false alarms and delisted decoys. The `R1_predictions_dev.csv` `0.5877` score reflects in-sample fit on dev dates; `0.5064` is the honest unseen-store estimate.
- **Responsible Use & Security:** No hidden test labels are ever read or estimated (`train.py` rejects any non-`dev_labelled` truth rows). CSV `reason` fields are neutralised against spreadsheet formula injection (`= + - @`), while IDs stay untouched. Raw data, models, credentials, and build artifacts remain excluded from git and submission archives.
- **AI-Use Declaration:** This project (specifications, Python engine, evaluation harness, CLI tools, tests, documentation, and packaging scripts) was built with **Gemini Antigravity** (agentic coding assistant), with architecture, data contracts, numerical validation, and all verification commands reviewed and executed by **Team Trailblazers, MLRIT Hyderabad**.

---

## 10. Team & Licence

- **Team Trailblazers**, MLRIT Hyderabad.
- Choose or add an explicit open-source `LICENSE` file before publishing externally.
