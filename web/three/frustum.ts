/**
 * Frustum visibility helper for render gating (Prompt 16 T8).
 */
import { Box3, type Camera, Frustum, Matrix4, Vector3 } from "three";

const _projScreenMatrix = new Matrix4();
const _frustum = new Frustum();
const _tmpBox = new Box3();

export function isBoundsInCameraFrustum(
  camera: Camera,
  min: Vector3,
  max: Vector3,
): boolean {
  camera.updateMatrixWorld();
  _projScreenMatrix.multiplyMatrices(
    camera.projectionMatrix,
    camera.matrixWorldInverse,
  );
  _frustum.setFromProjectionMatrix(_projScreenMatrix);
  _tmpBox.set(min, max);
  return _frustum.intersectsBox(_tmpBox);
}
