import { describe, expect, it } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { routes } from "./routes";

async function land(url: string) {
  const router = createRouter({ history: createMemoryHistory(), routes });
  await router.push(url);
  return router.currentRoute.value;
}

describe("the old badges page", () => {
  it("sends a member's badges to their profile, without the old parameter", async () => {
    const route = await land("/badges/?user_id=123&onglet=badges");
    expect(route.path).toBe("/membres/123/");
    expect(route.query).toEqual({ onglet: "badges" });
  });

  it("sends one's own to /profil/", async () => {
    expect((await land("/badges/")).path).toBe("/profil/");
    expect((await land("/badges/?user_id=abc")).fullPath).toBe("/profil/");
  });
});
