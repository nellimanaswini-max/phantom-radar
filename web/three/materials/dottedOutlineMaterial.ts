/**
 * Dotted Outline Shell ShaderMaterial — slightly expanded BackSide shell that
 * remains visible around phantom boxes (`aState == 1`) with a procedural dot
 * pattern in the fragment shader.
 */
import { BackSide, Color, ShaderMaterial } from "three";
import { resolveCssVarRgbFloat } from "@/lib/tokens";

export const DOTTED_OUTLINE_VERTEX_SHADER = /* glsl */ `
  attribute float aState;
  attribute float aScore;
  attribute float aHover;
  attribute float aSeed;
  attribute vec3 aColor;

  uniform float uTime;
  uniform float uPulseStrength;

  varying vec3 vLocalPos;
  varying vec3 vColor;
  varying float vState;
  varying float vScore;
  varying float vHover;
  varying float vSeed;

  void main() {
    float isSuspected = step(0.5, aState);
    float breath = sin(uTime * 1.5 + aSeed * 6.2831853) * 0.018 * (0.25 + aScore);
    float topPulse = sin(uTime * 3.0 + aSeed * 6.2831853) * 0.045 * uPulseStrength * isSuspected;
    vec3 inflated = position * 1.055;
    inflated.y += aHover * 0.22 + breath + topPulse;

    vLocalPos = position;
    vColor = aColor;
    vState = aState;
    vScore = aScore;
    vHover = aHover;
    vSeed = aSeed;

    gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(inflated, 1.0);
  }
`;

export const DOTTED_OUTLINE_FRAGMENT_SHADER = /* glsl */ `
  uniform float uTime;
  uniform float uProgress;
  uniform float uPulseStrength;
  uniform float uOutlineAllSuspected;
  uniform vec3 uOutlineColor;
  uniform vec3 uHoverColor;

  varying vec3 vLocalPos;
  varying vec3 vColor;
  varying float vState;
  varying float vScore;
  varying float vHover;
  varying float vSeed;

  void main() {
    float isTarget = uOutlineAllSuspected > 0.5
      ? step(0.5, vState)
      : step(0.5, vState) * step(vState, 1.5);
    if (isTarget < 0.5) {
      discard;
    }

    // Reveal dotted outline progressively; on Store Twin intensity scales with suspicion score
    float visibility = uOutlineAllSuspected > 0.5
      ? clamp(0.35 + vScore * 0.65 + vHover * 0.3, 0.35, 1.0)
      : smoothstep(0.08, 0.35, uProgress + vHover * 0.35);
    if (visibility < 0.05) {
      discard;
    }

    float dots = sin(vLocalPos.x * 26.0) * sin(vLocalPos.y * 26.0) * sin(vLocalPos.z * 26.0);
    if (dots < 0.12) {
      discard;
    }

    float pulseBoost = uPulseStrength * (0.5 + 0.5 * sin(uTime * 3.0 + vSeed * 6.2831853)) * 0.2;
    vec3 baseOutline = uOutlineAllSuspected > 0.5 ? vColor : uOutlineColor;
    vec3 col = mix(baseOutline, uHoverColor, clamp(vHover * 0.55 + pulseBoost, 0.0, 1.0));
    gl_FragColor = vec4(col, visibility * 0.92);
  }
`;

export function createDottedOutlineMaterial(): ShaderMaterial {
  const outlineRgb = resolveCssVarRgbFloat("--pr-signal-phantom-fg");
  const hoverRgb = resolveCssVarRgbFloat("--pr-brand-primary");

  return new ShaderMaterial({
    side: BackSide,
    transparent: true,
    depthWrite: false,
    vertexShader: DOTTED_OUTLINE_VERTEX_SHADER,
    fragmentShader: DOTTED_OUTLINE_FRAGMENT_SHADER,
    uniforms: {
      uTime: { value: 0 },
      uProgress: { value: 0 },
      uPulseStrength: { value: 0 },
      uOutlineAllSuspected: { value: 0 },
      uOutlineColor: { value: new Color(...outlineRgb) },
      uHoverColor: { value: new Color(...hoverRgb) },
    },
  });
}
