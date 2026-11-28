import { afterEach, describe, expect, it, vi } from "vitest";

import { frontConfig, loadConfig } from "./config";

const answer = (body: string, status = 200) =>
  vi.stubGlobal("fetch", async () => new Response(body, { status }));

afterEach(() => vi.unstubAllGlobals());

describe("loadConfig", () => {
  it("keeps the defaults without a usable config", async () => {
    for (const [body, status] of [
      ["<!doctype html>", 200],
      ["", 404],
    ] as const) {
      answer(body, status);
      await loadConfig();
      expect(frontConfig()).toEqual({ version: "", siteUrl: "https://club-jdr.fr", pagespeedKey: "" });
    }
  });

  it("reads the deployment's values, for who already holds the config too", async () => {
    const held = frontConfig();
    answer(JSON.stringify({ version: "v2.0.0", siteUrl: "http://localhost:8080", pagespeedKey: "k3y" }));
    await loadConfig();
    expect(held).toEqual({ version: "v2.0.0", siteUrl: "http://localhost:8080", pagespeedKey: "k3y" });
  });
});
