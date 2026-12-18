# ADR 0011 — Motion References, Architectural Techniques, and 3D Library Licences

- **Status:** Accepted
- **Date:** 2026-12-18
- **Related Prompt:** Prompt 16 (3D Engine Layer)

## Context

Prompt 16 establishes the persistent React Three Fiber stage, Lenis + GSAP single-ticker scroll choreography, custom retail shelf shaders, quality tiers, and flat-colour route wipes before the landing page (Prompt 17) and store twin (Prompt 18) are built.

## Reference Sites (`README.md` §7.7)

`README.md` in this repository contains sections 1–10 (hackathon methodology, evaluation, and impact) and does **not** include a §7.7 list of external reference URLs. Consequently, no external reference sites from §7.7 could be opened in a browser, and none are fabricated here (`RULES.md` §A2).

Instead, we evaluate the five architectural motion hypotheses specified in Prompt 16 T1 directly:

| Architectural Hypothesis | Technique Adopted | Original to Phantom Radar |
|---|---|---|
| 1. Persistent canvas in root layout with camera moving between routes | Mount `<StageShell />` once in `web/app/layout.tsx` outside route pages; dynamically load `<StageCanvas />` on opted-in 3D routes and keep the same `<canvas>` DOM element alive across navigation. | **Quiet Mode** on operational work screens (`/`, `/stores/[id]/today`, `/skeleton`): canvas stays parked/hidden with `frameloop="never"` and zero GPU draws so daily shelf triage suffers zero frame-budget loss. |
| 2. Camera moving along a pre-authored curve | Dual `CatmullRomCurve3` splines (`cameraRail.ts`) for eye position and look-at target, sampled deterministically via `getPointAt(clamp(progress, 0, 1))` and damped in `useFrame` refs. | Act range table (`ACT_RANGES`) aligned to retail phantom-stock concepts (*Signal → Onset → Dissolve → Recovery*) shared by `/stage-lab`, Prompt 17, and Prompt 18. |
| 3. Separate or swapped scenes for big transitions | Dynamic-import scene registry (`web/three/scenes/index.ts`) paired with a flat-colour CSS `clip-path` wipe (`RouteTransition.tsx`) that moves keyboard focus to the new `<h1>`. | Warm-paper & saffron retail-ticket wipe (`< 350 ms`, instant cut on Today routes and under `prefers-reduced-motion`) with zero gradients or purple hues. |
| 4. Reactive cursor and hover colour changes | Throttled raycast (`<= 30 Hz`) updating `aHover` `InstancedBufferAttribute` in place, plus damped `uPointer` uniform and tap selection on touch devices. | Tactile shelf-box lift + magnetic button helper (`web/lib/magnetic.ts`) automatically disabled on coarse/touch pointers and reduced motion. |
| 5. Scroll-driven WebGL navigation | Single GSAP ticker driving `lenis.raf(time * 1000)` with `ScrollTrigger.update`, `lagSmoothing(0)`, `ignoreMobileResize: true`, and zero `syncTouch` / `normalizeScroll`. | Lenis opted in only on 3D story/twin routes; Today's 20 keeps native browser scrolling. |

## Library Licences & Versions (`web/package.json`)

| Package | Pinned Version | Licence | Notes |
|---|---|---|---|
| `three` / `@types/three` | `0.187.0` | `MIT` | Named imports only for tree-shaking; procedural geometry only (no downloaded models/HDRs). |
| `@react-three/fiber` | `9.8.2` | `MIT` | React 19 compatible R3F renderer with `frameloop="demand"` gating. |
| `lenis` | `1.3.31` | `MIT` | `autoRaf: false`, driven strictly by GSAP ticker; disabled on touch `syncTouch` and reduced motion. |
| `gsap` | `3.15.1` | Standard `"no charge"` GSAP licence (`https://gsap.com/standard-license`) | Core `gsap` + `ScrollTrigger` only; **zero paid/Club plugins used**. |

## Consequences

- `three` + `@react-three/fiber` chunks are isolated behind dynamic imports on opted-in 3D routes and never execute on `static` tier or quiet work screens.
- Every motion and 3D shader complies with `RULES.md` §F (35–45) and §F2 (warm light theme, zero purple/violet/indigo, zero gradients, zero copied assets).
