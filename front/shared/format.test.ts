import { describe, expect, it } from "vitest";

import { formatCardDate, hexColor, textColorOn } from "./format";

describe("formatCardDate", () => {
  it("shows the club's wall-clock time with a French day name", () => {
    // 19:30 UTC is 20:30 in Paris in winter (UTC+1), 21:30 in summer (UTC+2).
    expect(formatCardDate("2026-12-05T19:30:00+00:00")).toBe("sam. 05/12 · 20h30");
    expect(formatCardDate("2026-07-01T19:30:00+00:00")).toBe("mer. 01/07 · 21h30");
  });
});

describe("colours", () => {
  it("formats Discord colours as CSS", () => {
    expect(hexColor(0x6b4fa3)).toBe("#6b4fa3");
    expect(hexColor(0xff)).toBe("#0000ff");
    expect(hexColor(null)).toBeNull();
  });

  it("picks a readable text colour", () => {
    expect(textColorOn("#ffd700")).toBe("black");
    expect(textColorOn("#1a1033")).toBe("white");
  });
});
