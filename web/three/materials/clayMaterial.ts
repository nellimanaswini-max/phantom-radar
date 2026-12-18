/**
 * Clay shelf-box ShaderMaterial — flat matte retail carton shading with a
 * 3-band soft stepped diffuse ramp. Zero PBR or environment-map cost.
 */
import { Color, ShaderMaterial, Vector3 } from "three";
import { resolveCssVarRgbFloat } from "@/lib/tokens";

export const CLAY_VERTEX_SHADER = /* glsl */ `
  attribute float aState;
  attribute float aScore;
  attribute float aHover;
  attribute float aSeed;
  attribute vec3 aColor;

  uniform float uTime;
  uniform float uProgress;
  uniform float uPulseStrength;

  varying vec3 vColor;
  varying vec3 vWorldNormal;
  varying vec3 vLocalPos;
  varying float vState;
  varying float vScore;
  varying float vHover;
  varying float vSeed;

  void main() {
    float isSuspected = step(0.5, aState);
    float breath = sin(uTime * 1.5 + aSeed * 6.2831853) * 0.018 * (0.25 + aScore);
    float topPulse = sin(uTime * 3.0 + aSeed * 6.2831853) * 0.045 * uPulseStrength * isSuspected;
    vec3 pos = position;
    pos.y += aHover * 0.22 + breath + topPulse;

    vec4 worldPos = modelMatrix * instanceMatrix * vec4(pos, 1.0);
    vWorldNormal = normalize(mat3(modelMatrix * instanceMatrix) * normal);
    vLocalPos = position;
    vColor = aColor;
    vState = aState;
    vScore = aScore;
    vHover = aHover;
    vSeed = aSeed;

    gl_Position = projectionMatrix * viewMatrix * worldPos;
  }
`;

export const CLAY_FRAGMENT_SHADER = /* glsl */ `
  uniform vec3 uLightDir;
  uniform vec3 uHoverTint;
  uniform vec3 uAmbientColor;

  varying vec3 vColor;
  varying vec3 vWorldNormal;
  varying float vHover;

  void main() {
    float ndl = clamp(dot(normalize(vWorldNormal), normalize(uLightDir)), 0.0, 1.0);
    // Soft 3-band stepped clay ramp (warm retail daylight)
    float stepA = smoothstep(0.12, 0.22, ndl);
    float stepB = smoothstep(0.54, 0.66, ndl);
    float lightRamp = 0.56 + 0.24 * stepA + 0.20 * stepB;

    vec3 baseCol = mix(vColor, uHoverTint, clamp(vHover, 0.0, 1.0) * 0.42);
    vec3 finalCol = mix(uAmbientColor * baseCol, baseCol, lightRamp);

    gl_FragColor = vec4(finalCol, 1.0);
  }
`;

export function createClayMaterial(): ShaderMaterial {
  const hoverRgb = resolveCssVarRgbFloat("--pr-brand-accent");
  const ambientRgb = resolveCssVarRgbFloat("--pr-neutral-300");

  return new ShaderMaterial({
    vertexShader: CLAY_VERTEX_SHADER,
    fragmentShader: CLAY_FRAGMENT_SHADER,
    uniforms: {
      uTime: { value: 0 },
      uProgress: { value: 0 },
      uPulseStrength: { value: 0 },
      uLightDir: { value: new Vector3(0.55, 0.82, 0.45).normalize() },
      uHoverTint: { value: new Color(...hoverRgb) },
      uAmbientColor: { value: new Color(...ambientRgb) },
    },
  });
}
