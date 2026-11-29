/**
 * The pointer on a force-laid graph (the profile's and the club's): one finger
 * pans (the background), two pinch, the wheel zooms; a member held and moved
 * past a few pixels is dragged: the simulation wakes up, the ties follow and
 * the rest bounces back, until released. Under reduced motion only the dragged
 * member moves. A press that did not move is a click.
 */

import { ref, type Ref } from "vue";

import type { Simulation, SimulationNodeDatum } from "d3-force";

import type { Point, useGraphZoom } from "./graphZoom";

/** A pointer moved further than this (px) drags or pans instead of clicking. */
export const CLICK_SLOP = 4;
/** How lively the simulation stays while a member is held (d3's `alphaTarget`). */
const DRAG_HEAT = 0.3;

export function reducedMotion(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export interface GraphPointerOptions<N extends SimulationNodeDatum> {
  box: Ref<HTMLElement | null>;
  zoom: ReturnType<typeof useGraphZoom>;
  /** The running simulation, if any. */
  simulation: () => Simulation<SimulationNodeDatum, undefined> | null;
  /** A point of the box (px) in the simulation's units, or null if not drawn yet. */
  toGraph: (point: Point) => Point | null;
  /** The member under a point of the box, for a graph that does not hand it to `press`. */
  hit?: (point: Point) => N | null;
  /** The background pans only once zoomed in (the page scrolls over it otherwise). */
  panOnlyZoomed?: boolean;
  /** A member moved with the simulation asleep (reduced motion): redraw. */
  movedStill?: (node: N) => void;
  /** A press released where it was: on that member, or on the background (null). */
  onClick?: (point: Point, node: N | null) => void;
  /** The pointer moving over the graph, no button down. */
  onHover?: (point: Point) => void;
}

/**
 * Handle the pointer on a graph.
 *
 * @param options - The box, its zoom, the simulation and what to do.
 * @returns The handlers to bind on the box (`press` also on a member's own
 *     element, with that member), whether a member is being dragged, and a
 *     click guard for elements a drag ends on.
 */
export function useGraphPointer<N extends SimulationNodeDatum>(options: GraphPointerOptions<N>) {
  const { box, zoom } = options;
  const dragging = ref(false);
  const pointers = new Map<number, Point>();
  let pinch = 0;
  let pressedAt: Point | null = null;
  let grabbed: { node: N; moved: boolean } | null = null;
  let justDragged = false;

  function local(event: { clientX: number; clientY: number }): Point {
    const rect = box.value!.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  }
  const spread = () => {
    const [a, b] = [...pointers.values()];
    return a && b ? Math.hypot(a.x - b.x, a.y - b.y) : 0;
  };
  const middle = (): Point => {
    const [a, b] = [...pointers.values()];
    return a && b ? { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 } : { x: 0, y: 0 };
  };
  const pastSlop = (now: Point) => !pressedAt || Math.hypot(now.x - pressedAt.x, now.y - pressedAt.y) > CLICK_SLOP;

  /** Release the held member: the simulation cools down again. */
  function letGo(): void {
    if (!grabbed) return;
    grabbed.node.fx = null;
    grabbed.node.fy = null;
    if (grabbed.moved) options.simulation()?.alphaTarget(0);
    grabbed = null;
    dragging.value = false;
  }

  /**
   * A pointer goes down on the box, or on a member's element (`node`: then
   * it is not the background's, and no capture yet, or the element's own
   * click, a link, would go to the box).
   */
  function press(event: PointerEvent, node?: N): void {
    if (event.button !== 0 || !box.value) return;
    const point = local(event);
    justDragged = false;
    if (node) {
      event.stopPropagation();
      grabbed = { node, moved: false };
      pressedAt = point;
      return;
    }
    box.value.setPointerCapture?.(event.pointerId);
    pointers.set(event.pointerId, point);
    pressedAt = pointers.size === 1 ? point : null;
    if (pointers.size === 2) {
      pinch = spread();
      letGo();
      return;
    }
    const hit = options.hit?.(point) ?? null;
    if (hit) grabbed = { node: hit, moved: false };
  }

  function drag(held: { node: N; moved: boolean }, now: Point, pointerId: number): void {
    if (!held.moved) {
      if (!pastSlop(now)) return;
      held.moved = true;
      dragging.value = true;
      pressedAt = null;
      // A real drag: follow the pointer even out of the box.
      box.value?.setPointerCapture?.(pointerId);
      if (!reducedMotion()) options.simulation()?.alphaTarget(DRAG_HEAT).restart();
    }
    const target = options.toGraph(now);
    if (!target) return;
    held.node.fx = target.x;
    held.node.fy = target.y;
    if (reducedMotion()) {
      held.node.x = target.x;
      held.node.y = target.y;
      options.movedStill?.(held.node);
    }
  }

  function move(event: PointerEvent): void {
    if (!box.value) return;
    const now = local(event);
    if (grabbed) return drag(grabbed, now, event.pointerId);
    const previous = pointers.get(event.pointerId);
    if (!previous) {
      options.onHover?.(now);
      return;
    }
    pointers.set(event.pointerId, now);
    if (pointers.size === 2) {
      const distance = spread();
      if (pinch) zoom.zoomAt(distance / pinch, middle());
      pinch = distance;
    } else if ((!options.panOnlyZoomed || zoom.zoomed.value) && pastSlop(now)) {
      pressedAt = null;
      zoom.panBy(now.x - previous.x, now.y - previous.y);
    }
  }

  function release(event: PointerEvent): void {
    const clicked = pressedAt !== null && pointers.size <= 1;
    const node = grabbed?.node ?? null;
    justDragged = grabbed?.moved ?? false;
    letGo();
    pointers.delete(event.pointerId);
    if (pointers.size < 2) pinch = 0;
    if (clicked && box.value) options.onClick?.(local(event), node);
    pressedAt = null;
  }

  /** The wheel zooms the graph (the page scrolls around it, not over it). */
  function wheel(event: WheelEvent): void {
    if (!box.value) return;
    event.preventDefault();
    zoom.wheel(event.deltaY, local(event));
  }

  /** A drag ends with a click on the element it started on: it must not follow its link. */
  function swallowDragClick(event: MouseEvent): void {
    if (!justDragged) return;
    justDragged = false;
    event.preventDefault();
    event.stopPropagation();
  }

  return { press, move, release, wheel, dragging, swallowDragClick, local };
}
