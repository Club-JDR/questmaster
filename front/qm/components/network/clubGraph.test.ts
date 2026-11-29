import { describe, expect, it } from "vitest";

import { buildView, type ClubNetwork } from "./clubNetwork";
import { buildGraph, linkOpacity, linkSize, toRgba } from "./clubGraph";

const member = (name: string, games: number) => ({ id: name.toLowerCase(), name, games });

// Ann ran 2 games for Bob; Bob and Chloé played once together.
const network: ClubNetwork = {
  members: [member("Ann", 5), member("Bob", 4), member("Chloé", 1)],
  links: [
    [0, 1, 2, 0, 0, 0],
    [1, 2, 0, 0, 1, 0],
  ],
};

describe("buildGraph", () => {
  const graph = buildGraph(buildView(network), network.members, new Float64Array([0, 0, 10, 20, -5, 3]));

  it("puts each member where the layout did, sigma's y upwards", () => {
    expect(graph.order).toBe(3);
    expect(graph.getNodeAttributes("1")).toMatchObject({ x: 10, y: -20, label: "Bob", busy: true });
  });

  it("keys link i of the view as edge i, thicker with the games, the GM's told apart", () => {
    expect(graph.size).toBe(2);
    expect(graph.extremities("0")).toEqual(["0", "1"]);
    expect(graph.getEdgeAttributes("0")).toEqual({ size: linkSize(2), gm: true });
    expect(graph.getEdgeAttributes("1")).toEqual({ size: linkSize(1), gm: false });
  });
});

describe("linkSize and linkOpacity", () => {
  it("thickens with the games and fades with the crowd", () => {
    expect(linkSize(1)).toBeLessThan(linkSize(2));
    expect(linkSize(2)).toBeLessThan(linkSize(5));
    expect(linkOpacity(100)).toBeGreaterThan(linkOpacity(10_000));
  });
});

describe("toRgba", () => {
  it("falls back when the browser cannot paint (jsdom)", () => {
    expect(toRgba("oklch(44% 0.14 258)", "#4c8edf")).toBe("#4c8edf");
  });
});
