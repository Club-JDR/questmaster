/**
 * The profile's network graph: the member in the middle, their strongest ties
 * around, laid out by a force simulation (`d3-force`) that one can drag
 * around. A blue arrow goes from a GM to who played at their table, a green
 * line joins two players of a same game; the thicker, the more games.
 */

import {
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  type Simulation,
  type SimulationLinkDatum,
  type SimulationNodeDatum,
} from "d3-force";

import type { Schemas } from "@shared/api/client";

type Link = Schemas["NetworkLink"];

export const GRAPH_WIDTH = 800;
export const GRAPH_HEIGHT = 600;
export const CENTER = { x: GRAPH_WIDTH / 2, y: GRAPH_HEIGHT / 2 };
const RADIUS = { x: 300, y: 225 };
/** Room left around an avatar, where a line stops. */
const NODE_GAP = 30;
/** More of it when the line comes from below: the name sits under the avatar. */
const NAME_GAP = 30;
const CENTER_GAP = 38;
/** Apart from each other, two lines to the same person. */
const PARALLEL = 6;
/** Kept inside the graph: half an avatar, plus the name under it, with room to
 * spare for a phone, where the graph is drawn small but the names are not. */
const MARGIN = { x: 50, top: 35, bottom: 75 };

export type EdgeKind = "gm" | "mine" | "mate";
const KINDS: EdgeKind[] = ["gm", "mine", "mate"];

export interface GraphNode extends SimulationNodeDatum {
  link: Link;
  /** What it says to a screen reader: the name, then the ties. */
  label: string;
  /** Its tooltip: one tie a line. */
  lines: string[];
  /** Games in common, all kinds together. */
  weight: number;
  x: number;
  y: number;
}

export interface GraphEdge {
  id: string;
  nodeId: string;
  kind: EdgeKind;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  width: number;
  /** Whether it has an arrow (towards x2, y2). */
  arrow: boolean;
}

const games = (n: number) => `${n} annonce${n > 1 ? "s" : ""}`;

/** The ties in words, one a line: from the viewer's side on their own profile (`owner` null). */
function ties(link: Link, owner: string | null): string[] {
  const tie = (words: string, n: number) => `${words} (${games(n)})`;
  const lines: string[] = [];
  if (link.gm) lines.push(tie(owner ? "MJ de " + owner : "Votre MJ", link.gm));
  if (link.mine) lines.push(tie(owner ? "A joué à la table de " + owner : "A été votre joueur·euse", link.mine));
  if (link.mate) lines.push(tie(owner ? "A joué avec " + owner : "A joué avec vous", link.mate));
  return lines;
}

/**
 * The ties as nodes, first placed on an ellipse (the strongest on top, then
 * clockwise): where the simulation starts from.
 *
 * @param links - The member's ties (`stats.network.links`).
 * @param owner - The member's name, or null on one's own profile.
 * @returns One node per tie.
 */
export function networkNodes(links: readonly Link[], owner: string | null): GraphNode[] {
  return links.map((link, index) => {
    const angle = -Math.PI / 2 + (index * 2 * Math.PI) / Math.max(links.length, 1);
    const lines = ties(link, owner);
    return {
      link,
      lines,
      label: `${link.name} : ${lines.join(", ")}`,
      weight: link.gm + link.mine + link.mate,
      x: CENTER.x + RADIUS.x * Math.cos(angle),
      y: CENTER.y + RADIUS.y * Math.sin(angle),
    };
  });
}

/**
 * The lines between the member and each node, where the nodes are now.
 *
 * @param nodes - The nodes, at their current place.
 * @returns One line per kind of tie; a GM's arrow comes to the member, a
 *     table's goes from them, players of a same game have none.
 */
export function networkEdges(nodes: readonly GraphNode[]): GraphEdge[] {
  return nodes.flatMap((node) => {
    const kinds = KINDS.filter((kind) => node.link[kind] > 0);
    const length = Math.hypot(node.x - CENTER.x, node.y - CENTER.y) || 1;
    const ux = (node.x - CENTER.x) / length;
    const uy = (node.y - CENTER.y) / length;
    return kinds.map((kind, k) => {
      const offset = (k - (kinds.length - 1) / 2) * PARALLEL;
      const px = -uy * offset;
      const py = ux * offset;
      const inner = { x: CENTER.x + ux * CENTER_GAP + px, y: CENTER.y + uy * CENTER_GAP + py };
      const gap = NODE_GAP + NAME_GAP * Math.max(0, -uy);
      const outer = { x: node.x - ux * gap + px, y: node.y - uy * gap + py };
      const [from, to] = kind === "gm" ? [outer, inner] : [inner, outer];
      return {
        id: `${node.link.id}-${kind}`,
        nodeId: node.link.id,
        kind,
        x1: from.x,
        y1: from.y,
        x2: to.x,
        y2: to.y,
        width: Math.min(1.5 + node.link[kind] * 0.45, 7),
        arrow: kind !== "mate",
      };
    });
  });
}

/** Keep a node inside the graph. */
export function clamp(node: GraphNode): void {
  node.x = Math.min(Math.max(node.x, MARGIN.x), GRAPH_WIDTH - MARGIN.x);
  node.y = Math.min(Math.max(node.y, MARGIN.top), GRAPH_HEIGHT - MARGIN.bottom);
}

type Anchor = SimulationNodeDatum & { x: number; y: number };

/**
 * The force simulation: each tie pulled towards the member (the stronger, the
 * closer), the ties pushing each other apart, never overlapping.
 *
 * @param nodes - The nodes it moves.
 * @param onTick - Called after each step (redraw).
 * @returns The running simulation (stop it when the graph goes).
 */
export function networkSimulation(nodes: GraphNode[], onTick: () => void): Simulation<SimulationNodeDatum, undefined> {
  const anchor: Anchor = { ...CENTER, fx: CENTER.x, fy: CENTER.y };
  const all: SimulationNodeDatum[] = [anchor, ...nodes];
  const springs: SimulationLinkDatum<SimulationNodeDatum>[] = nodes.map((node) => ({ source: anchor, target: node }));
  return forceSimulation(all)
    .force(
      "tie",
      forceLink(springs)
        .distance((spring) => 200 - Math.min((spring.target as GraphNode).weight, 10) * 9)
        .strength(0.5),
    )
    .force("repel", forceManyBody().strength(-320))
    .force("room", forceCollide(42))
    .on("tick", () => {
      nodes.forEach(clamp);
      onTick();
    });
}
