/**
 * In-memory coordination bridge between `/stores/[id]/twin` page UI
 * (`StoreTwinWorkspace`) and the persistent 3D `<Canvas>` scene (`StoreTwin`).
 *
 * Strictly zero browser storage and zero DataProvider imports inside 3D meshes.
 */
import type { StoreShelfItem } from "@/lib/data/schemas";
import type { ShelfInstanceItem } from "@/three/ShelfInstances";

export interface TwinSceneInput {
  readonly storeId: string;
  readonly drawnItems: readonly StoreShelfItem[];
  readonly instanceItems: readonly ShelfInstanceItem[];
  readonly selectedIndex: number | null;
}

export interface TwinCameraFocus {
  readonly position: readonly [number, number, number];
  readonly target: readonly [number, number, number];
}

export interface TwinInteractionEvent {
  readonly hoveredIndex: number | null;
  readonly selectedIndex: number | null;
}

type SceneInputListener = (input: TwinSceneInput | null) => void;
type InteractionListener = (ev: TwinInteractionEvent) => void;

const inputListeners = new Set<SceneInputListener>();
const interactionListeners = new Set<InteractionListener>();

let currentInput: TwinSceneInput | null = null;
let currentCameraFocus: TwinCameraFocus | null = null;
let currentInteraction: TwinInteractionEvent = {
  hoveredIndex: null,
  selectedIndex: null,
};

export function getTwinSceneInput(): TwinSceneInput | null {
  return currentInput;
}

export function publishTwinSceneInput(next: TwinSceneInput | null): void {
  currentInput = next;
  for (const fn of inputListeners) {
    fn(next);
  }
}

export function subscribeTwinSceneInput(fn: SceneInputListener): () => void {
  inputListeners.add(fn);
  return () => {
    inputListeners.delete(fn);
  };
}

export function getTwinCameraFocus(): TwinCameraFocus | null {
  return currentCameraFocus;
}

export function setTwinCameraFocus(focus: TwinCameraFocus | null): void {
  currentCameraFocus = focus;
}

export function emitTwinHoverIndex(hoveredIndex: number | null): void {
  currentInteraction = { ...currentInteraction, hoveredIndex };
  for (const fn of interactionListeners) {
    fn(currentInteraction);
  }
}

export function emitTwinSelectIndex(selectedIndex: number | null): void {
  currentInteraction = { ...currentInteraction, selectedIndex };
  for (const fn of interactionListeners) {
    fn(currentInteraction);
  }
}

export function subscribeTwinInteraction(fn: InteractionListener): () => void {
  interactionListeners.add(fn);
  return () => {
    interactionListeners.delete(fn);
  };
}
