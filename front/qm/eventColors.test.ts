import { describe, expect, it } from "vitest";

import { eventColors, luminance } from "./eventColors";

describe("eventColors", () => {
  it("measures luminance", () => {
    expect(luminance(0x000000)).toBe(0);
    expect(luminance(0xffffff)).toBeCloseTo(1);
  });

  it("writes Nuit on a light colour, Ivoire on a dark one", () => {
    expect(eventColors(0xf76707)).toEqual({ background: "#f76707", color: "var(--cj-nuit)" });
    expect(eventColors(0x1a237e)).toEqual({ background: "#1a237e", color: "var(--cj-ivoire)" });
  });

  it("takes Or without a colour", () => {
    expect(eventColors(null)).toEqual({ background: "var(--cj-or)", color: "var(--cj-nuit)" });
  });
});
