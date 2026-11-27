import { describe, expect, it } from "vitest";

import { CENTER, clamp, GRAPH_WIDTH, networkEdges, networkNodes, networkSimulation } from "./networkGraph";

const link = (id: string, gm: number, mine: number, mate: number) => ({ id, name: `M${id}`, avatar: "/a.webp", gm, mine, mate });

describe("the network graph", () => {
  it("starts with the strongest tie on top, each node described", () => {
    const nodes = networkNodes([link("1", 2, 0, 0), link("2", 0, 1, 3)], "Lou");

    expect(nodes[0]!.x).toBeCloseTo(CENTER.x);
    expect(nodes[0]!.y).toBeLessThan(CENTER.y);
    expect(nodes[0]!.label).toBe("M1 : MJ de Lou (2 annonces)");
    expect(nodes[1]!.lines).toEqual(["A joué à la table de Lou (1 annonce)", "A joué avec Lou (3 annonces)"]);
    expect(nodes[1]!.label).toBe("M2 : A joué à la table de Lou (1 annonce), A joué avec Lou (3 annonces)");
    expect(nodes[1]!.weight).toBe(4);
  });

  it("speaks to the viewer on their own profile", () => {
    const [gm, player] = networkNodes([link("1", 2, 0, 0), link("2", 0, 1, 1)], null);
    expect(gm!.lines).toEqual(["Votre MJ (2 annonces)"]);
    expect(player!.lines).toEqual(["A été votre joueur·euse (1 annonce)", "A joué avec vous (1 annonce)"]);
  });

  it("draws one line per kind, an arrow from a GM to the member and from the member to their table", () => {
    const nodes = networkNodes([link("1", 1, 1, 1)], "Lou");
    const edges = networkEdges(nodes);

    expect(edges.map((edge) => [edge.id, edge.arrow])).toEqual([
      ["1-gm", true],
      ["1-mine", true],
      ["1-mate", false],
    ]);
    // The node is above the centre: towards the member is downwards.
    expect(edges[0]!.y2).toBeGreaterThan(edges[0]!.y1);
    expect(edges[1]!.y2).toBeLessThan(edges[1]!.y1);
  });

  it("leaves room for the name under an avatar the line comes up to", () => {
    const [top] = networkNodes([link("1", 0, 1, 0)], "Lou");
    const [edge] = networkEdges([top!]);
    // The node is above the centre: the arrow stops further below it than the avatar alone needs.
    expect(edge!.y2 - top!.y).toBeGreaterThan(50);
  });

  it("thickens a line with the games, up to a limit", () => {
    const edges = networkEdges(networkNodes([link("1", 1, 0, 0), link("2", 40, 0, 0)], "Lou"));
    expect(edges[0]!.width).toBeLessThan(edges[1]!.width);
    expect(edges[1]!.width).toBe(7);
  });

  it("keeps a node inside the graph", () => {
    const [node] = networkNodes([link("1", 1, 0, 0)], "Lou");
    node!.x = -100;
    node!.y = 9999;
    clamp(node!);
    expect(node!.x).toBeGreaterThan(0);
    expect(node!.x).toBeLessThan(GRAPH_WIDTH);
    expect(node!.y).toBeLessThan(9999);
  });

  it("settles the stronger tie closer to the member, without overlaps", () => {
    const nodes = networkNodes([link("1", 10, 0, 0), link("2", 1, 0, 0), link("3", 0, 0, 1)], "Lou");
    const simulation = networkSimulation(nodes, () => {});
    simulation.stop();
    simulation.tick(300);

    const distance = (i: number) => Math.hypot(nodes[i]!.x - CENTER.x, nodes[i]!.y - CENTER.y);
    expect(distance(0)).toBeLessThan(distance(1));
    expect(Math.hypot(nodes[1]!.x - nodes[2]!.x, nodes[1]!.y - nodes[2]!.y)).toBeGreaterThan(60);
  });
});
