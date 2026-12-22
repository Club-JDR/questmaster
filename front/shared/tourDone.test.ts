import { beforeEach, describe, expect, it } from "vitest";

import { markTourDone, tourKey, toursDone } from "./tourDone";

describe("the tours done on this device", () => {
  beforeEach(() => localStorage.clear());

  it("keys a tour by its page and its profile's section", () => {
    expect(tourKey("/admin/todo/")).toBe("/admin/todo/");
    expect(tourKey("/profil/", "envies")).toBe("/profil/?onglet=envies");
  });

  it("remembers each tour once, and survives garbled storage", () => {
    markTourDone("/admin/");
    markTourDone("/admin/");
    expect([...toursDone()]).toEqual(["/admin/"]);
    localStorage.setItem("qm_tours_done", "{not json");
    expect(toursDone().size).toBe(0);
  });
});
