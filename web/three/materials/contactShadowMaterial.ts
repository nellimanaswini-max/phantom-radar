/**
 * Soft Contact-Shadow Blob ShaderMaterial — one instanced ground plane per
 * shelf box with procedural radial falloff (zero shadow-map cost).
 */
import { Color, ShaderMaterial } from "three";
import { resolveCssVarRgbFloat } from "@/lib/tokens";

export const CONTACT_SHADOW_VERTEX_SHADER = /* glsl */ `
  attribute float aState;
  attribute float aHover;

  varying vec2 vUv;
  varying float vState;
  varying float vHover;

  void main() {
    vUv = uv;
    vState = aState;
    vHover = aHover;
    gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0);
  }
`;

export const CONTACT_SHADOW_FRAGMENT_SHADER = /* glsl */ `
  uniform float uProgress;
  uniform float uOutlineAllSuspected;
  uniform vec3 uShadowColor;

  varying vec2 vUv;
  varying float vState;
  varying float vHover;

  void main() {
    float dist = length(vUv - vec2(0.5)) * 2.0;
    float falloff = 1.0 - smoothstep(0.12, 0.98, dist);
    float isTarget = uOutlineAllSuspected > 0.5
      ? step(0.5, vState)
      : step(0.5, vState) * step(vState, 1.5);
    float dissolveFade = uOutlineAllSuspected > 0.5
      ? (1.0 - isTarget * 0.25)
      : (1.0 - isTarget * smoothstep(0.25, 0.85, uProgress) * 0.65);
    float liftFade = 1.0 - clamp(vHover, 0.0, 1.0) * 0.45;
    float alpha = falloff * falloff * 0.28 * dissolveFade * liftFade;

    if (alpha < 0.01) {
      discard;
    }
    gl_FragColor = vec4(uShadowColor, alpha);
  }
`;

export function createContactShadowMaterial(): ShaderMaterial {
  const shadowRgb = resolveCssVarRgbFloat("--pr-text-primary");

  return new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    vertexShader: CONTACT_SHADOW_VERTEX_SHADER,
    fragmentShader: CONTACT_SHADOW_FRAGMENT_SHADER,
    uniforms: {
      uProgress: { value: 0 },
      uOutlineAllSuspected: { value: 0 },
      uShadowColor: { value: new Color(...shadowRgb) },
    },
  });
}
