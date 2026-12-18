/**
 * Phantom Dissolve ShaderMaterial — combines matte clay ramp with a 3D
 * procedural noise dissolve threshold on phantom boxes (`aState == 1`),
 * leaving a flat-colour edge before the dotted outline reveals the empty slot.
 */
import { Color, ShaderMaterial, Vector3 } from "three";
import { resolveCssVarRgbFloat } from "@/lib/tokens";
import { CLAY_VERTEX_SHADER } from "./clayMaterial";

export const PHANTOM_DISSOLVE_FRAGMENT_SHADER = /* glsl */ `
  uniform float uProgress;
  uniform float uOutlineAllSuspected;
  uniform vec3 uLightDir;
  uniform vec3 uHoverTint;
  uniform vec3 uAmbientColor;
  uniform vec3 uEdgeColor;

  varying vec3 vColor;
  varying vec3 vWorldNormal;
  varying vec3 vLocalPos;
  varying float vState;
  varying float vScore;
  varying float vHover;
  varying float vSeed;

  float hash3(vec3 p) {
    p = fract(p * 0.3183099 + 0.1);
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
  }

  float valueNoise(vec3 x) {
    vec3 i = floor(x);
    vec3 f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(
        mix(hash3(i + vec3(0.0, 0.0, 0.0)), hash3(i + vec3(1.0, 0.0, 0.0)), f.x),
        mix(hash3(i + vec3(0.0, 1.0, 0.0)), hash3(i + vec3(1.0, 1.0, 0.0)), f.x),
        f.y
      ),
      mix(
        mix(hash3(i + vec3(0.0, 0.0, 1.0)), hash3(i + vec3(1.0, 0.0, 1.0)), f.x),
        mix(hash3(i + vec3(0.0, 1.0, 1.0)), hash3(i + vec3(1.0, 1.0, 1.0)), f.x),
        f.y
      ),
      f.z
    );
  }

  void main() {
    float isPhantom = step(0.5, vState) * step(vState, 1.5);
    float isAnySuspected = step(0.5, vState);
    if (uOutlineAllSuspected > 0.5 && isAnySuspected > 0.5) {
      discard;
    }

    float ndl = clamp(dot(normalize(vWorldNormal), normalize(uLightDir)), 0.0, 1.0);
    float stepA = smoothstep(0.12, 0.22, ndl);
    float stepB = smoothstep(0.54, 0.66, ndl);
    float lightRamp = 0.56 + 0.24 * stepA + 0.20 * stepB;

    vec3 baseCol = mix(vColor, uHoverTint, clamp(vHover, 0.0, 1.0) * 0.42);
    vec3 clayCol = mix(uAmbientColor * baseCol, baseCol, lightRamp);

    if (isPhantom > 0.5) {
      // Dissolve ramps smoothly during Act II..III (progress 0.25..0.85)
      float dissolvePhase = smoothstep(0.18, 0.86, uProgress) * (0.55 + 0.45 * vScore);
      float n = valueNoise(vLocalPos * 4.5 + vec3(vSeed * 19.0));
      float diff = n - dissolvePhase;
      if (diff < 0.0) {
        discard;
      }
      if (diff < 0.075 && dissolvePhase > 0.02) {
        gl_FragColor = vec4(uEdgeColor, 1.0);
        return;
      }
    }

    gl_FragColor = vec4(clayCol, 1.0);
  }
`;

export function createPhantomDissolveMaterial(): ShaderMaterial {
  const hoverRgb = resolveCssVarRgbFloat("--pr-brand-accent");
  const ambientRgb = resolveCssVarRgbFloat("--pr-neutral-300");
  const edgeRgb = resolveCssVarRgbFloat("--pr-signal-phantom-fg");

  return new ShaderMaterial({
    vertexShader: CLAY_VERTEX_SHADER,
    fragmentShader: PHANTOM_DISSOLVE_FRAGMENT_SHADER,
    uniforms: {
      uTime: { value: 0 },
      uProgress: { value: 0 },
      uPulseStrength: { value: 0 },
      uOutlineAllSuspected: { value: 0 },
      uLightDir: { value: new Vector3(0.55, 0.82, 0.45).normalize() },
      uHoverTint: { value: new Color(...hoverRgb) },
      uAmbientColor: { value: new Color(...ambientRgb) },
      uEdgeColor: { value: new Color(...edgeRgb) },
    },
  });
}
