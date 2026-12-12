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

  it("keeps a game picking its players open past its seats", () => {
    expect(placesLabel(4, 6, false, true)).toBe("Sur sélection · 6 inscrit·es pour 4 places");
    expect(placesLabel(5, 3, false, true)).toBe("2 places sur 5 · sur sélection");
    expect(placesLabel(1, 1, false, true)).toBe("Sur sélection · 1 inscrit·e pour 1 place");
    expect(placesLabel(4, 6, true, true)).toBe("Inscriptions closes");
  });
});
