import { describe, expect, it } from "vitest";

import { tieLines } from "./ties";

describe("tieLines", () => {
  it("words each kind of tie of a member", () => {
    expect(tieLines({ ranBy: 2, ran: 1, mates: 3 }, "Bob")).toEqual([
      "MJ de Bob (2 annonces)",
      "A joué à la table de Bob (1 annonce)",
      "A joué avec Bob (3 annonces)",
    ]);
  });

  it("speaks to the viewer on their own graph", () => {
    expect(tieLines({ ranBy: 1, ran: 2, mates: 1 }, null)).toEqual([
      "Votre MJ (1 annonce)",
      "A été votre joueur·euse (2 annonces)",
      "A joué avec vous (1 annonce)",
    ]);
  });

  it("leaves out the kinds with no game", () => {
    expect(tieLines({ ranBy: 0, ran: 0, mates: 2 }, "Bob")).toEqual(["A joué avec Bob (2 annonces)"]);
  });
});
