import { describe, expect, it } from "vitest";

import { layoutGraph } from "./clubLayout";

const distance = (p: Float64Array, a: number, b: number) =>
  Math.hypot(p[a * 2]! - p[b * 2]!, p[a * 2 + 1]! - p[b * 2 + 1]!);

describe("layoutGraph", () => {
  // Two triangles joined by one light link.
  const input = {
    radii: [4, 4, 4, 4, 4, 4],
    links: [
      [0, 1, 5],
      [1, 2, 5],
      [0, 2, 5],
      [3, 4, 5],
      [4, 5, 5],
      [3, 5, 5],
      [2, 3, 1],
    ] as [number, number, number][],
  };

  it("places every node, the same each time", () => {
    const first = layoutGraph(input);
    expect(first).toHaveLength(12);
    expect([...first].every(Number.isFinite)).toBe(true);
    expect(layoutGraph(input)).toEqual(first);
  });

  it("keeps a group closer together than to the other group", () => {
    const p = layoutGraph(input);
    expect(distance(p, 0, 1)).toBeLessThan(distance(p, 0, 5));
    expect(distance(p, 3, 4)).toBeLessThan(distance(p, 4, 1));
  });
});
