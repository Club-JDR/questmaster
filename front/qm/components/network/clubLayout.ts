/**
 * Where each member of the club's graph goes: a force simulation (`d3-force`)
 * run to the end at once, linked members pulled together (the more games, the
 * closer), all pushing each other apart, the whole kept round the middle.
 * A thousand members and a few thousand links take a few seconds: the page
 * runs it in a worker (`clubLayout.worker.ts`).
 */

import {
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  forceX,
  forceY,
  type Simulation,
  type SimulationNodeDatum,
} from "d3-force";

export interface LayoutInput {
  /** Each node's radius (px at zoom 1). */
  radii: number[];
  /** `[a, b, games]`, `a` and `b` indexes of `radii`. */
  links: [number, number, number][];
}

/** Steps the simulation takes: enough to settle (d3's default decay stops near 300). */
export const LAYOUT_TICKS = 300;

/**
 * The forces, on nodes placed or not (d3 places them itself), stopped: the
 * caller ticks it at once (the layout) or restarts it (a drag on the page).
 *
 * @param input - The nodes' radii and the links.
 * @param nodes - One per radius.
 * @returns The stopped simulation.
 */
export function clubSimulation(input: LayoutInput, nodes: SimulationNodeDatum[]): Simulation<SimulationNodeDatum, undefined> {
  const links = input.links.map(([source, target, games]) => ({ source, target, games }));
  return forceSimulation(nodes)
    .force(
      "link",
      forceLink(links).distance((link) => 20 + 40 / Math.sqrt(Math.max(link.games, 1))),
    )
    .force("charge", forceManyBody().strength(-90).distanceMax(800).theta(0.95))
    // Keeps the groups with no link between them from drifting away; less
    // sideways, so the graph spreads over the wide box.
    .force("x", forceX(0).strength(0.02))
    .force("y", forceY(0).strength(0.04))
    .force(
      "collide",
      forceCollide<SimulationNodeDatum>((_, index) => input.radii[index]! + 2),
    )
    .stop();
}

/** The nodes' places, `x0, y0, x1, y1, …`. */
export function readPositions(nodes: readonly SimulationNodeDatum[], into?: Float64Array): Float64Array {
  const positions = into ?? new Float64Array(nodes.length * 2);
  nodes.forEach((node, index) => {
    positions[index * 2] = node.x ?? 0;
    positions[index * 2 + 1] = node.y ?? 0;
  });
  return positions;
}

/**
 * Lay a graph out.
 *
 * @param input - The nodes' radii and the links.
 * @param ticks - The steps to take.
 * @returns `x0, y0, x1, y1, …`, round (0, 0); the same input gives the same result.
 */
export function layoutGraph(input: LayoutInput, ticks = LAYOUT_TICKS): Float64Array {
  const nodes: SimulationNodeDatum[] = input.radii.map(() => ({}));
  clubSimulation(input, nodes).tick(ticks);
  return readPositions(nodes);
}
