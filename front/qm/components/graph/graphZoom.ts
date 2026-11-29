/**
 * Zoom and pan of a graph drawn in a box: a scale and an offset (in px of the
 * box), applied as one CSS transform to everything inside it. Zoomed around a
 * point (the cursor, the middle of two fingers, the box's centre), never below
 * the box's size, never panned past its edges.
 */

import { computed, ref } from "vue";

export const MIN_ZOOM = 1;
export const MAX_ZOOM = 3;
/** One step of the buttons and the wheel. */
const STEP = 1.25;

export interface Point {
  x: number;
  y: number;
}

/**
 * Track a graph's zoom.
 *
 * @param size - The box's current size (px).
 * @param maxZoom - The closest zoom.
 * @returns The scale, the offset, the CSS transform and what changes them.
 */
export function useGraphZoom(size: () => { width: number; height: number }, maxZoom = MAX_ZOOM) {
  const scale = ref(1);
  const offset = ref<Point>({ x: 0, y: 0 });

  /** Keep the content over the whole box. */
  function bound(): void {
    const { width, height } = size();
    offset.value = {
      x: Math.min(0, Math.max(width * (1 - scale.value), offset.value.x)),
      y: Math.min(0, Math.max(height * (1 - scale.value), offset.value.y)),
    };
  }

  /** Scale by a factor, the given point (in the box) staying where it is. */
  function zoomAt(factor: number, at: Point): void {
    const next = Math.min(maxZoom, Math.max(MIN_ZOOM, scale.value * factor));
    const ratio = next / scale.value;
    offset.value = { x: at.x - (at.x - offset.value.x) * ratio, y: at.y - (at.y - offset.value.y) * ratio };
    scale.value = next;
    bound();
  }

  function centre(): Point {
    const { width, height } = size();
    return { x: width / 2, y: height / 2 };
  }

  function panBy(dx: number, dy: number): void {
    offset.value = { x: offset.value.x + dx, y: offset.value.y + dy };
    bound();
  }

  /** A point of the screen in the box, back to the unzoomed drawing (px of the box). */
  function unzoom(point: Point): Point {
    return { x: (point.x - offset.value.x) / scale.value, y: (point.y - offset.value.y) / scale.value };
  }

  /** Zoom to a scale with a point of the unzoomed drawing (px of the box) in the middle. */
  function focusOn(point: Point, to: number): void {
    const { x, y } = centre();
    scale.value = Math.min(maxZoom, Math.max(MIN_ZOOM, to));
    offset.value = { x: x - point.x * scale.value, y: y - point.y * scale.value };
    bound();
  }

  function reset(): void {
    scale.value = 1;
    offset.value = { x: 0, y: 0 };
  }

  const transform = computed(
    () => `translate(${offset.value.x}px, ${offset.value.y}px) scale(${scale.value})`,
  );
  const zoomed = computed(() => scale.value > MIN_ZOOM);

  return {
    scale,
    offset,
    transform,
    zoomed,
    zoomAt,
    zoomIn: () => zoomAt(STEP, centre()),
    zoomOut: () => zoomAt(1 / STEP, centre()),
    wheel: (deltaY: number, at: Point) => zoomAt(deltaY < 0 ? STEP : 1 / STEP, at),
    panBy,
    unzoom,
    focusOn,
    maxZoom,
    reset,
  };
}
