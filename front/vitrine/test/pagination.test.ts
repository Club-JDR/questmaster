import { describe, expect, it } from "vitest";

import { pageFrom } from "../app/utils/pagination";

describe("pageFrom", () => {
  it("reads a whole page number", () => {
    expect(pageFrom("3")).toBe(3);
    expect(pageFrom(["2", "5"])).toBe(2);
  });

  it("falls back to the first page", () => {
    for (const value of [undefined, null, "", "0", "-2", "1.5", "deux", []]) {
      expect(pageFrom(value)).toBe(1);
    }
  });
});
