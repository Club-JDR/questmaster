/**
 * Drawing the club's graph with sigma.js (WebGL): some fifteen hundred discs
 * and over ten thousand links, which a 2D canvas redraws too slowly to pan.
 * The page loads this module only when the graph is shown (not on a phone
 * until asked), so neither sigma nor graphology weighs on the rest.
 *
 * Links are coloured by kind (a GM's table in the campaign blue, table-mates
 * in the one-shot green) and thicker with the games shared; members are discs
 * sized by the games they took part in. A focused member (selected or
 * hovered) and their ties come forward, the rest fades. A member can be
 * dragged: only they move, their links follow.
 */

import Sigma, { DEFAULT_STYLES } from "sigma";

import {
  buildGraph,
  linkOpacity,
  nodeKey,
  type EdgeAttributes,
  type NodeAttributes,
  type Palette,
} from "./clubGraph";
import { focusOf, MAX_ZOOM, type Member, type View } from "./clubNetwork";

export { readPalette } from "./clubGraph";

interface NodeState {
  isFocus: boolean;
  isNamed: boolean;
}

interface GraphState {
  hasFocus: boolean;
}

export interface ClubGraphOptions {
  view: View;
  members: readonly Member[];
  positions: Float64Array;
  palette: Palette;
  reducedMotion: boolean;
  /** A click on a member (its index) or on the background (null). */
  onClick: (member: number | null) => void;
  onHover: (member: number | null) => void;
  /** The zoom changed (1 = the whole graph). */
  onZoom: (zoom: number) => void;
}

export interface ClubGraph {
  /** Bring a member and their ties forward, or none. */
  setFocus(member: number | null): void;
  /** Centre on a member, zoomed in at least to `zoom`. */
  centreOn(member: number, zoom: number): void;
  zoomIn(): void;
  zoomOut(): void;
  reset(): void;
  setPalette(palette: Palette): void;
  kill(): void;
}

/**
 * Draw the graph in a box.
 *
 * @param container - The box (sized by the page; sigma follows its size).
 * @param options - The data, colours and callbacks.
 * @returns What the page drives the graph with.
 * @throws {Error} When the browser has no WebGL.
 */
export function mountClubGraph(container: HTMLElement, options: ClubGraphOptions): ClubGraph {
  const { view, members } = options;
  const graph = buildGraph(view, members, options.positions);
  let palette = options.palette;
  const opacity = linkOpacity(view.links.length);
  const duration = options.reducedMotion ? 0 : 250;

  const renderer = new Sigma<NodeAttributes, EdgeAttributes, Record<string, unknown>, NodeState, Record<string, never>, GraphState>(
    graph,
    container,
    {
      customNodeState: { isFocus: false, isNamed: false },
      customGraphState: { hasFocus: false },
      settings: {
        itemSizesReference: "screen",
        autoRescale: "once",
        enableNodeDrag: true,
        minCameraRatio: 1 / MAX_ZOOM,
        maxCameraRatio: 1,
        zoomDuration: duration,
        inertiaDuration: duration,
        doubleClickZoomingDuration: duration,
        labelRenderedSizeThreshold: 9,
        labelGridCellSize: 120,
        stagePadding: 40,
      },
      styles: {
        nodes: [
          {
            ...DEFAULT_STYLES.nodes,
            size: { attribute: "size" },
            color: () => palette.node,
            opacity: 0.6,
            label: { attribute: "label" },
            labelColor: () => palette.text,
            labelSize: 12,
            labelFont: "system-ui, sans-serif",
            labelPosition: "below",
            labelBackgroundColor: () => palette.halo,
            labelBackgroundPadding: 2,
            labelVisibility: {
              whenState: "isHovered",
              then: "visible",
              else: { whenData: { busy: true }, then: "visible", else: "auto" },
            },
            backdropVisibility: "hidden",
          },
          {
            when: (_attributes, state, graphState) => graphState.hasFocus && !state.isHighlighted,
            then: { opacity: 0.12, labelVisibility: "hidden" },
          },
          {
            whenState: "isHighlighted",
            then: {
              opacity: 0.85,
              depth: "topNodes",
              // Their strongest ties' names where there is room (sigma's label grid), the hovered one always.
              labelVisibility: (_attributes, state) => {
                if (state.isHovered) return "visible";
                return state.isNamed ? "auto" : "hidden";
              },
            },
          },
          { whenState: "isFocus", then: { color: () => palette.focus, opacity: 1, labelVisibility: "visible" } },
        ],
        edges: [
          {
            ...DEFAULT_STYLES.edges,
            size: { attribute: "size" },
            color: (attributes) => (attributes.gm ? palette.gm : palette.mate),
            opacity,
          },
          {
            when: (_attributes, state, graphState) => graphState.hasFocus && !state.isHighlighted,
            then: { opacity: 0.06 },
          },
          {
            whenState: "isHighlighted",
            then: { opacity: 1, size: (attributes) => attributes.size + 1, depth: "topEdges" },
          },
        ],
      },
    },
  );

  const camera = renderer.getCamera();
  const memberOf = (key: string) => Number(key);
  let dragged = false;

  renderer.on("clickNode", ({ node }) => {
    if (!dragged) options.onClick(memberOf(node));
  });
  renderer.on("clickStage", () => options.onClick(null));
  renderer.on("enterNode", ({ node }) => options.onHover(memberOf(node)));
  renderer.on("leaveNode", () => options.onHover(null));
  renderer.on("nodeDragStart", () => (dragged = false));
  renderer.on("nodeDrag", () => (dragged = true));
  // The click that ends a drag is not a click on the member.
  renderer.on("nodeDragEnd", () => setTimeout(() => (dragged = false), 0));
  camera.on("updated", (state) => options.onZoom(1 / state.ratio));

  let lit: { members: string[]; named: string[]; edges: string[]; focus: string | null } = {
    members: [],
    named: [],
    edges: [],
    focus: null,
  };

  function setFocus(member: number | null): void {
    renderer.setNodesState(lit.members, { isHighlighted: false });
    renderer.setNodesState(lit.named, { isNamed: false });
    renderer.setEdgesState(lit.edges, { isHighlighted: false });
    if (lit.focus !== null) renderer.setNodeState(lit.focus, { isFocus: false });
    lit = { members: [], named: [], edges: [], focus: null };
    if (member !== null && graph.hasNode(nodeKey(member))) {
      const focus = focusOf(view, member);
      lit = {
        members: [...focus.members].map(nodeKey),
        named: [...focus.named].map(nodeKey),
        edges: focus.links.map(String),
        focus: nodeKey(member),
      };
      renderer.setNodesState(lit.members, { isHighlighted: true });
      renderer.setNodesState(lit.named, { isNamed: true });
      renderer.setEdgesState(lit.edges, { isHighlighted: true });
      renderer.setNodeState(lit.focus!, { isFocus: true });
    }
    renderer.setGraphState({ hasFocus: lit.focus !== null });
  }

  return {
    setFocus,
    centreOn(member, zoom) {
      const shown = renderer.getNodeDisplayData(nodeKey(member));
      if (!shown) return;
      void camera.animate({ x: shown.x, y: shown.y, ratio: Math.min(camera.ratio, 1 / zoom) }, { duration });
    },
    zoomIn: () => void camera.zoomIn({ duration }),
    zoomOut: () => void camera.zoomOut({ duration }),
    reset: () => void camera.reset({ duration }),
    setPalette(next) {
      palette = next;
      renderer.refresh();
    },
    kill: () => renderer.kill(),
  };
}
