import { describe, expect, it } from "vitest";

import { ApiError } from "@shared/api/client";

import { todoError } from "./todos";

describe("todoError", () => {
  it("words a system someone else already gave", () => {
    expect(todoError(new ApiError(409, "TODO_NO_SYSTEM", "x"))).toBe("Le système de cette demande a déjà été renseigné.");
  });

  it("falls back on a generic wording", () => {
    expect(todoError(new ApiError(500, "OOPS", "x"))).toBe("Impossible d'enregistrer ce changement. Réessayez.");
  });
});
