import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";

import type { SimulationNodeDatum } from "d3-force";

import { CLICK_SLOP, useGraphPointer } from "./graphPointer";
import { useGraphZoom } from "./graphZoom";

type Node = SimulationNodeDatum & { x: number; y: number };

/** A pointer event at a point of the box (which sits at the page's origin). */
const at = (x: number, y: number, pointerId = 1) =>
  ({ clientX: x, clientY: y, pointerId, button: 0, stopPropagation: vi.fn(), preventDefault: vi.fn() }) as unknown as PointerEvent;

function setUp({ panOnlyZoomed = false, hitNode = null as Node | null } = {}) {
  const element = document.createElement("div");
  element.getBoundingClientRect = () => ({ left: 0, top: 0, width: 400, height: 300 }) as DOMRect;
  // These pointers are made up: the real capture only takes one the browser knows.
  element.setPointerCapture = vi.fn();
  const box = ref<HTMLElement | null>(element);
  const zoom = useGraphZoom(() => ({ width: 400, height: 300 }), 8);
  const simulation = { alphaTarget: vi.fn(), restart: vi.fn() };
  simulation.alphaTarget.mockReturnValue(simulation);
  const onClick = vi.fn();
  const movedStill = vi.fn();
  const pointer = useGraphPointer<Node>({
    box,
    zoom,
    simulation: () => simulation as never,
    // The drawing's units: half the box's pixels.
    toGraph: (point) => ({ x: point.x / 2, y: point.y / 2 }),
    hit: () => hitNode,
    panOnlyZoomed,
    movedStill,
    onClick,
  });
  return { pointer, zoom, simulation, onClick, movedStill };
}

// jsdom has no matchMedia: the user's motion preference, stubbed.
const motion = (reduce: boolean) => vi.stubGlobal("matchMedia", () => ({ matches: reduce }) as MediaQueryList);

beforeEach(() => {
  motion(false);
});
afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useGraphPointer", () => {
  it("clicks the background when the pointer did not move", () => {
    const { pointer, onClick } = setUp();

    pointer.press(at(10, 10));
    pointer.move(at(10 + CLICK_SLOP, 10));
    pointer.release(at(10 + CLICK_SLOP, 10));

    expect(onClick).toHaveBeenCalledWith({ x: 14, y: 10 }, null);
  });

  it("drags a member past the slop, waking the simulation, and lets it bounce back", () => {
    const node: Node = { x: 5, y: 5 };
    const { pointer, simulation, onClick } = setUp({ hitNode: node });

    pointer.press(at(10, 10));
    pointer.move(at(12, 10));
    expect(simulation.restart).not.toHaveBeenCalled();

    pointer.move(at(60, 40));
    expect(pointer.dragging.value).toBe(true);
    expect(simulation.alphaTarget).toHaveBeenCalledWith(0.3);
    expect(simulation.restart).toHaveBeenCalled();
    expect([node.fx, node.fy]).toEqual([30, 20]);

    pointer.release(at(60, 40));
    expect([node.fx, node.fy]).toEqual([null, null]);
    expect(simulation.alphaTarget).toHaveBeenLastCalledWith(0);
    expect(pointer.dragging.value).toBe(false);
    expect(onClick).not.toHaveBeenCalled();
  });

  it("clicks a member pressed on its own element without moving", () => {
    const node: Node = { x: 5, y: 5 };
    const { pointer, onClick } = setUp();
    const press = at(10, 10);

    pointer.press(press, node);
    pointer.release(at(10, 10));

    expect(press.stopPropagation).toHaveBeenCalled();
    expect(onClick).toHaveBeenCalledWith({ x: 10, y: 10 }, node);
  });

  it("moves only the dragged member under reduced motion", () => {
    motion(true);
    const node: Node = { x: 5, y: 5 };
    const { pointer, simulation, movedStill } = setUp({ hitNode: node });

    pointer.press(at(10, 10));
    pointer.move(at(60, 40));

    expect(simulation.restart).not.toHaveBeenCalled();
    expect([node.x, node.y]).toEqual([30, 20]);
    expect(movedStill).toHaveBeenCalledWith(node);
  });

  it("swallows the click a drag ends with, not a plain click", () => {
    const node: Node = { x: 5, y: 5 };
    const { pointer } = setUp();
    const click = { preventDefault: vi.fn(), stopPropagation: vi.fn() } as unknown as MouseEvent;

    pointer.press(at(10, 10), node);
    pointer.release(at(10, 10));
    pointer.swallowDragClick(click);
    expect(click.preventDefault).not.toHaveBeenCalled();

    pointer.press(at(10, 10), node);
    pointer.move(at(50, 10));
    pointer.release(at(50, 10));
    pointer.swallowDragClick(click);
    expect(click.preventDefault).toHaveBeenCalled();
  });

  it("pans the background, or only once zoomed in when asked", () => {
    const free = setUp();
    free.zoom.zoomIn();
    const before = { ...free.zoom.offset.value };
    free.pointer.press(at(100, 100));
    free.pointer.move(at(80, 100));
    expect(free.zoom.offset.value.x).toBeLessThan(before.x);

    const held = setUp({ panOnlyZoomed: true });
    held.pointer.press(at(100, 100));
    held.pointer.move(at(80, 100));
    expect(held.zoom.offset.value).toEqual({ x: 0, y: 0 });
  });

  it("pinches to zoom with two fingers", () => {
    const { pointer, zoom } = setUp();

    pointer.press(at(100, 100, 1));
    pointer.press(at(200, 100, 2));
    pointer.move(at(250, 100, 2));

    expect(zoom.scale.value).toBeGreaterThan(1);
  });
});
