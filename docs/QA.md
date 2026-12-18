# Phantom Radar — Jury Q&A (Repository-Backed)

Every answer below is backed strictly by files and measured outputs committed in this repository. Items outside what the repository verifies are marked **`not verified`**.

---

### 1. How do you guarantee zero future data leakage (`<= D - 1`)?
- **Answer:** The pure detection engine (`server/engine/`) processes each target day `D` using only observations with `date <= D - 1`, never reads `test_hidden` truth, sets `use_target_day_promo = False` for morning R1 exports, and passes automated multi-cutoff as-of parity checks (`scripts/verify_asof.py`) producing `0` differing rows when truncated at earlier cutoffs (`2026-09-10`, `2026-09-17`, `2026-09-24`, and dev `2026-07-15`).
- **Sources:** [README.md](../README.md) §4 & §6, [docs/ENGINE.md](ENGINE.md), [docs/DATA_CONTRACT.md](DATA_CONTRACT.md) §2–3.

### 2. What is your measured `precision@20` vs. the official baseline?
- **Answer:** On the public 13-store `dev_labelled` subset (`2026-06-04..2026-09-02`, 1,183 store-days, **synthetic R1 pack**):
  - Official `baseline.py` (`N=7`): **`0.3965`** (`[0.3527, 0.4399]` 95% cluster CI, delisted share `0.0520`).
  - Phantom Radar Rules (Prompt 8): **`0.4327`** full dev window (`[0.3905, 0.4738]`); **`0.4466`** on 5-fold unseen-store CV (`>= 2026-07-26`, 507 store-days).
  - Phantom Radar Learned (Prompt 9B, adopted default): **`0.5064`** on 5-fold unseen-store CV (`[0.4523, 0.5649]`, row recall `0.5043`, episode recall `0.3361`, delisted share `0.0005`).
  - Final dev export (`reports/R1_predictions_dev.csv` scored by `evaluate.py`, in-sample dev window): **`0.5872`** (`0.587151` in `reports/r1_dev_score.json`; ceiling `0.8656`, `README.md` rounds to `0.5877` from an earlier export).
- **Hidden test-set score (`test_hidden`, 12 stores, `2026-09-03..2026-09-30`):** **`not verified`** (hidden labels are never accessed or estimated).
- **Sources:** [README.md](../README.md) §8, [docs/SCORER.md](SCORER.md) §4, [reports/r1_dev_score.json](../reports/r1_dev_score.json).

### 3. Why are "delisted" SKUs demoted and why do you fill all 20 slots?
- **Answer:** `evaluate.py` scores `POSITIVE_TYPES = ("phantom", "misplaced")` as hits, `DECOY_TYPES = ("delisted",)` as misses, and divides `hits` by a fixed `20` per store-day. Therefore `optimise.py` (`decoy_policy = "demote"`) ranks delisted decoys behind all eligible non-delisted candidates (cutting delisted share from `0.0520` in baseline to `0.0005` in 5-fold CV) and fills up to 20 slots whenever `>= 20` SKUs have positive `on_hand` on `D - 1`. In interactive store-floor use (`repeat_policy: product`, `recheck_days=7`), dev `precision@20` rises from `0.4327` to `0.5507` (`rules`) while cutting daily repeat overlap from `85.03%` to `54.94%`.
- **Sources:** [docs/SCORER.md](SCORER.md) §3, [docs/ENGINE.md](ENGINE.md) §4, [README.md](../README.md) §7, [docs/adr/0006-r1-official-contract-and-slot-filling.md](adr/0006-r1-official-contract-and-slot-filling.md).

### 4. How is the Rupee impact calculated — and are those numbers guaranteed?
- **Answer:** Using 5-fold unseen-store CV `precision@20 = 0.5064` (`DATA`) and counting verification labour (`1.5 min/check` at `INR 180/hr`, `ASSUMPTION`) on **all** checks including false alarms and decoys:
  - **13 measured dev stores:** **INR 466,059/year net** (`INR 893,109` gross minus `INR 427,050` check labour; 5,000-draw assumption-only Monte-Carlo p5..p95: `INR -5,268 .. INR 593,150`).
  - **25 stores chain-scaled (`similarity_scale = 1.0`, `ASSUMPTION`):** **INR 896,268/year net** (`INR 1,717,518` gross minus `INR 821,250` check labour; Monte-Carlo p5..p95: `INR -26,391 .. INR 1,135,694`, `P(Net > 0) = 94.32%`).
  - Unit margin uses covariance-safe rate-weighted `E[rate * margin] / E[rate] = INR 16.33/unit` rather than unweighted mean (`INR 35.30`).
- **Real-world store rollout ROI in production retail:** **`not verified`** (all R1 pack data is synthetic and floor-walk assumptions are not empirically timed in live stores).
- **Sources:** [docs/IMPACT.md](IMPACT.md) §1–7, [README.md](../README.md) §8–9.

### 5. How do you handle missing stock feeds, closed store days, and genuine stock-outs?
- **Answer:** `data/raw` contains `4,987` null `on_hand_eod` values (including 6 whole-store outage days) and `19` closed store-days where all recorded SKUs sold `0`. The filter (`server/engine/filter.py`) carries forward `last_on_hand` causally (`< D`), treats closed store-days (`>= 10` SKUs all selling `0`) as hazard-only non-evidence, and resets suspicion whenever `on_hand <= 0` (`2.2052%` of rows) or `units_sold > 0`.
- **Sources:** [docs/DATA_CONTRACT.md](DATA_CONTRACT.md) §3, [docs/ENGINE.md](ENGINE.md) §1–2.

### 6. Can you prove "misplaced" vs. "phantom" without shelf cameras or RFID?
- **Answer:** No physical shelf, planogram, or RFID sensors exist in the dataset (`README.md` §9). `misplaced` is always marked `is_hypothesis = true` (`Hypothesis (misplaced)...`) and inferred from zero own-SKU sales combined with category-sibling uplift and stock patterns.
- **Physical causal attribution accuracy in a live store:** **`not verified`**. (On synthetic `dev_truth.csv`, type accuracy is `0.9506` overall and `0.7844` on `misplaced` rows per `reports/r1_dev_score.json`.)
- **Sources:** [README.md](../README.md) §9, [reports/r1_dev_score.json](../reports/r1_dev_score.json), [docs/ENGINE.md](ENGINE.md) §3 & §6.

### 7. Does the demo work offline without a backend, internet, or WebGL GPU?
- **Answer:** Yes for the standalone frontend demo (`NEXT_PUBLIC_DATA_SOURCE=demo` / `pnpm demo`): `DemoDataProvider` (`web/lib/data/demo.ts`) serves a bundled static synthetic JSON snapshot (`web/lib/data/demo-snapshot.json`) with zero runtime network requests, zero `localStorage`/`IndexedDB`/cookies, and a persistent **"Demo data: synthetic, offline"** banner (`web/components/layout/AppShell.tsx`). When WebGL is unavailable or `prefers-reduced-motion: reduce` is set, `Stage` (`web/three/quality.ts`, `web/three/Stage.tsx`) automatically selects the `static` 2D tier with zero `<canvas>` elements.
- **Live FastAPI/Postgres multi-user deployment & hardware-GPU frame rates:** **`not verified`** in this frontend-only offline demo (existing perf measurements in `docs/EVIDENCE.md` were captured under headless SwiftShader software WebGL).
- **Sources:** [docs/FRONTEND.md](FRONTEND.md), [docs/EVIDENCE.md](EVIDENCE.md), [web/lib/data/demo.ts](../web/lib/data/demo.ts), [web/three/quality.ts](../web/three/quality.ts).
