/**
 * The club's graph as sigma draws it, without sigma (which needs WebGL from
 * its import on): the graphology graph, the theme's colours in a notation
 * sigma reads, the links' thickness and opacity.
 */

import Graph from "graphology";

import { busiestMembers, radius, type Member, type View } from "./clubNetwork";

export interface Palette {
  gm: string;
  mate: string;
  node: string;
  focus: string;
  text: string;
  halo: string;
}

let probe: CanvasRenderingContext2D | null | undefined;

/**
 * A CSS colour as `rgba(…)`, the notations sigma reads (the theme's are oklch).
 *
 * @param color - Any CSS colour.
 * @param fallback - Used when the browser cannot paint it (no canvas).
 * @returns The colour in `rgba()` notation, or `fallback`.
 */
export function toRgba(color: string, fallback: string): string {
  if (probe === undefined) {
    try {
      probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    } catch {
      probe = null;
    }
  }
  if (!probe || !color) return fallback;
  probe.clearRect(0, 0, 1, 1);
  probe.fillStyle = fallback;
  probe.fillStyle = color;
  probe.fillRect(0, 0, 1, 1);
  const [r, g, b, a] = probe.getImageData(0, 0, 1, 1).data;
  return `rgba(${r}, ${g}, ${b}, ${Math.round((a! / 255) * 100) / 100})`;
}

/** The theme's colours, read again on a theme switch. */
export function readPalette(element: Element): Palette {
  const style = getComputedStyle(element);
  const read = (name: string, fallback: string) => toRgba(style.getPropertyValue(name).trim(), fallback);
  return {
    gm: read("--color-campaign-accent", "#4c8edf"),
    mate: read("--color-oneshot-accent", "#4db06e"),
    node: read("--color-base-content", "#333333"),
    focus: read("--color-primary", "#aa3333"),
    text: read("--color-base-content", "#333333"),
    halo: read("--color-base-200", "#eeeeee"),
  };
}

export interface NodeAttributes {
  x: number;
  y: number;
  size: number;
  label: string;
  /** Among the busiest, whose name is always written. */
  busy: boolean;
}

export interface EdgeAttributes {
  size: number;
  gm: boolean;
}

/** A link's thickness (px): thicker with the games shared. */
export function linkSize(games: number): number {
  if (games >= 5) return 2.5;
  return games >= 2 ? 1.5 : 0.75;
}

/** A member's key in the graph: their index in `members`. */
export const nodeKey = (member: number) => String(member);

/**
 * The graphology graph sigma draws.
 *
 * @param view - The members and links.
 * @param members - The members, by name.
 * @param positions - The layout, `x0, y0, …` in `view.nodes` order.
 * @returns A graph keyed by member index; link `i` of `view.links` is edge `String(i)`.
 */
export function buildGraph(view: View, members: readonly Member[], positions: Float64Array): Graph<NodeAttributes, EdgeAttributes> {
  const graph = new Graph<NodeAttributes, EdgeAttributes>({ type: "undirected", multi: false });
  const busy = busiestMembers(view, members);
  view.nodes.forEach((member, slot) => {
    graph.addNode(nodeKey(member), {
      // The layout's y grows downwards, sigma's upwards.
      x: positions[slot * 2]!,
      y: -positions[slot * 2 + 1]!,
      size: radius(members[member]!.games),
      label: members[member]!.name,
      busy: busy.has(member),
    });
  });
  view.links.forEach((link, index) => {
    graph.addEdgeWithKey(String(index), nodeKey(link.a), nodeKey(link.b), { size: linkSize(link.games), gm: link.gm });
  });
  return graph;
}

/** The links' opacity: a few show plainly, thousands stay readable where they cross. */
export function linkOpacity(count: number): number {
  return count <= 500 ? 0.9 : 0.45;
}
