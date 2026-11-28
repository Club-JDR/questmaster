import { afterEach, describe, expect, it, vi } from "vitest";

import { AuditError, auditError, auditUrl, readScores, reportUrl, runAudit } from "./pagespeed";

afterEach(() => vi.unstubAllGlobals());

describe("the PageSpeed audit", () => {
  it("asks for the four categories, in French, with the key when there is one", () => {
    const url = new URL(auditUrl("https://club-jdr.fr/le-club/", "mobile", "k3y"));
    expect(url.searchParams.get("url")).toBe("https://club-jdr.fr/le-club/");
    expect(url.searchParams.get("strategy")).toBe("mobile");
    expect(url.searchParams.get("locale")).toBe("fr");
    expect(url.searchParams.getAll("category")).toEqual(["PERFORMANCE", "ACCESSIBILITY", "BEST_PRACTICES", "SEO"]);
    expect(url.searchParams.get("key")).toBe("k3y");
    expect(new URL(auditUrl("https://club-jdr.fr/", "desktop")).searchParams.has("key")).toBe(false);
  });

  it("reads the scores as percentages, null when Lighthouse gave none", () => {
    const scores = readScores({
      lighthouseResult: { categories: { performance: { score: 0.874 }, accessibility: { score: 1 }, seo: { score: null } } },
    });
    expect(scores).toEqual({ performance: 87, accessibility: 100, "best-practices": null, seo: null });
  });

  it("links the full report for the same device", () => {
    expect(reportUrl("https://club-jdr.fr/", "desktop")).toBe(
      "https://pagespeed.web.dev/analysis?url=https%3A%2F%2Fclub-jdr.fr%2F&form_factor=desktop",
    );
  });

  it("words Google's quota, a refused page and a network failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 429 })));
    const refused = await runAudit("https://club-jdr.fr/", "mobile", "").catch((error: unknown) => error);
    expect(refused).toBeInstanceOf(AuditError);
    expect(auditError((refused as AuditError).status)).toContain("réessayez dans quelques minutes");
    expect(auditError(400)).toContain("vérifiez qu'elle est bien en ligne");

    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    const offline = await runAudit("https://club-jdr.fr/", "mobile", "").catch((error: unknown) => error);
    expect((offline as AuditError).status).toBeNull();
    expect(auditError(null)).toContain("réseau");
  });
});
