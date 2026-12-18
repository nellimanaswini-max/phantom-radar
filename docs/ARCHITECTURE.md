# Phantom Radar — Frontend 3D Stage & Shader Reference

For overall system architecture, see root [ARCHITECTURE.md](../ARCHITECTURE.md) §8. This document specifies the WebGL stage, render gating, and custom GLSL shaders under `web/three/`.

## 1. Persistent Stage & Quiet Mode

- `web/three/Stage.tsx` mounts once inside `web/app/layout.tsx` behind `<AppShell>`.
- Route camera presets (`web/three/cameraPresets.ts`) map every route to `{ active, sceneId, position, target, fov }`:
  - **Quiet routes** (`/stores`, `/stores/[id]/today`, `/skeleton`): `active: false` — the canvas stays hidden with `frameloop="never"`, emitting zero GPU draw calls so manager work screens remain fast.
  - **Active 3D routes** (`/`, `/stores/[id]/twin`, `/stage-lab`): `active: true` — dynamically imports the registered scene from `web/three/scenes/index.ts`, preserves the same `<canvas>` DOM node across navigations, and damps the camera inside `useFrame` via `THREE.Vector3` refs (zero per-frame React state).

## 2. Quality Tiers & Render Gating

- `web/three/quality.ts` defines four tiers: `high` (DPR `2`, `1200` instances, postprocessing `true`), `medium` (DPR `1.5`, `800` instances, postprocessing `false`), `low` (DPR `1`, `300` instances, postprocessing `false`), and `static` (no `<canvas>` mounted; 2D designed view).
- A live frame-time monitor steps down one tier when rolling frame durations exceed budget (`> 36 ms`) and never upgrades within a session.
- `frameloop="demand"` renders frames only when `invalidate()` is triggered by scroll progress, throttled (`<= 30 Hz`) hover picking, or active camera damping, pausing automatically when `document.hidden`, off-screen (`IntersectionObserver`), or outside the camera frustum.

## 3. Shaders

All custom shaders live in `web/three/materials/` and receive colours exclusively from `web/lib/tokens.ts` CSS custom properties (no colour literals inside `web/three/`).

### 3.1 Clay Shelf Box Material (`web/three/materials/clayMaterial.ts`)

- **Purpose:** Renders solid, low-cost matte retail cartons on the shelf without PBR environment maps or shadow maps.
- **Vertex Attributes (per-instance `InstancedBufferAttribute`):**
  - `aState` (`float`): `0.0` normal, `1.0` phantom, `2.0` misplaced, `3.0` delisted.
  - `aScore` (`float`): normalised suspicion/score `[0, 1]`.
  - `aHover` (`float`): `[0, 1]` hover/selection lift factor updated on pointer/tap pick.
  - `aSeed` (`float`): deterministic per-box phase seed `[0, 1]`.
  - `aColor` (`vec3`): linear RGB base colour resolved from design tokens.
- **Uniforms:**
  - `uTime` (`float`): accumulated motion phase.
  - `uProgress` (`float`): clamped scroll progress `[0, 1]`.
  - `uPulseStrength` (`float`): `1.0` on Store Twin so flagged cartons pulse gently in Y/outline without CPU per-instance loops; `0.0` elsewhere.
  - `uLightDir` (`vec3`): fixed warm directional light vector.
- **Vertex Behaviour:** Applies gentle phase breathing (`sin(uTime + aSeed * 6.2831)`) scaled by `aScore`, plus vertical lift `aHover * 0.22` in GLSL so the CPU performs zero per-instance matrix updates per frame.
- **Fragment Behaviour:** Computes a 3-band stepped Lambert ramp (`smoothstep` quantized to 3 warm steps) and mixes toward warm highlight ink on `aHover`. Discards fragments for phantom boxes (`aState == 1`) once dissolve threshold passes so the dissolve/outline layers take over cleanly.

### 3.2 Phantom Dissolve Material (`web/three/materials/phantomDissolveMaterial.ts`)

- **Purpose:** Visualises phantom stock-outs where ERP says units exist (`on_hand > 0`) while the physical shelf empties.
- **Attributes:** `aState`, `aScore`, `aHover`, `aSeed`, `aColor`.
- **Uniforms:** `uTime`, `uProgress` (`[0, 1]` scroll/act progress), `uPulseStrength`, `uOutlineAllSuspected` (`1.0` on Store Twin to discard solid fills on all suspected states while keeping confirmed clay intact), `uEdgeColor` (`vec3` signal red/saffron from tokens).
- **Fragment Behaviour:** Evaluates deterministic 3D value noise (`hash3` trilinear interpolation in object space + `aSeed`) against a threshold driven by `uProgress` and `aScore`. Fragments below the threshold are discarded (`discard`), while a narrow `0.06` band at the threshold renders a flat `uEdgeColor` rim.

### 3.3 Dotted Outline Shell (`web/three/materials/dottedOutlineMaterial.ts`)

- **Purpose:** Leaves a crisp retail "missing stock" dotted silhouette on phantom boxes (`aState == 1`) after dissolve.
- **Geometry & Face Culling:** Slightly scaled-up (`1.045x`) shared box geometry rendered with `THREE.BackSide` depth-tested against the scene.
- **Attributes:** `aState`, `aHover`, `aSeed`.
- **Uniforms:** `uOutlineColor` (`vec3` signal phantom red), `uHoverColor`, `uProgress` (`float`), `uPulseStrength`, `uOutlineAllSuspected` (`1.0` on Store Twin to scale suspected outline opacity by `aScore` and tint by `aColor`).
- **Fragment Behaviour:** Discards non-phantom instances (`aState < 0.5 || aState > 1.5`). Computes a periodic 3D grid/stipple pattern (`sin(vLocalPos.x * 26.0) * sin(vLocalPos.y * 26.0) * sin(vLocalPos.z * 26.0)`) and discards negative cells to draw crisp flat-colour dots with zero textures.

### 3.4 Procedural Contact Shadow (`web/three/materials/contactShadowMaterial.ts`)

- **Purpose:** Grounds every shelf carton on the shelf rail without expensive shadow maps on `medium` or `low` tiers.
- **Geometry:** One shared `PlaneGeometry` `InstancedMesh` placed beneath each shelf box (`y = -0.52` relative to box height).
- **Attributes:** `aHover`, `aState`.
- **Uniforms:** `uShadowColor` (`vec3` warm ink from `--pr-text-primary`), `uProgress`.
- **Fragment Behaviour:** Computes radial distance from plane centre (`length(vUv - 0.5) * 2.0`), applies smooth quadratic falloff (`1.0 - smoothstep(0.15, 0.98, dist)`), and softens alpha as boxes lift on hover (`1.0 - aHover * 0.45`) or phantom-dissolve.
