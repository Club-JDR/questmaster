import { describe, expect, it } from "vitest";

import { placesLabel } from "../app/utils/places";

describe("placesLabel", () => {
  it("counts the seats left", () => {
    expect(placesLabel(4, 3)).toBe("1 place sur 4");
    expect(placesLabel(5, 1)).toBe("4 places sur 5");
  });

  it("says full, or closed whatever the seats", () => {
    expect(placesLabel(3, 3)).toBe("Complet");
    expect(placesLabel(5, 1, true)).toBe("Inscriptions closes");
  });
});
