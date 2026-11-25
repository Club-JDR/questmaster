import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { RouteLocationNormalized, RouteLocationNormalizedLoaded } from "vue-router";

import { makeScrollBehavior } from "./scroll";

const SAVED = { left: 0, top: 2000 };
let height = 0;
let shown = "/annonces/";

function navigate(to: string, from: string, saved: typeof SAVED | null = null) {
  const location = (path: string) => ({ path, fullPath: path }) as RouteLocationNormalized;
  return makeScrollBehavior(() => shown)(location(to), location(from) as RouteLocationNormalizedLoaded, saved);
}

beforeEach(() => {
  vi.useFakeTimers();
  height = 500;
  shown = "/annonces/";
  vi.spyOn(document.documentElement, "scrollHeight", "get").mockImplementation(() => height);
});
afterEach(() => vi.useRealTimers());

describe("makeScrollBehavior", () => {
  it("starts a new page at the top, and stays put on a change of filters", async () => {
    expect(await navigate("/annonces/x/", "/annonces/")).toEqual({ top: 0 });
    expect(await navigate("/annonces/", "/annonces/")).toBe(false);
  });

  it("goes back to where the page was, once its content is there", async () => {
    const settled = vi.fn();
    const going = Promise.resolve(navigate("/annonces/", "/annonces/x/", SAVED)).then(settled);
    await vi.advanceTimersByTimeAsync(500);
    expect(settled).not.toHaveBeenCalled();
    height = 5000;
    await vi.advanceTimersByTimeAsync(100);
    await going;
    expect(settled).toHaveBeenCalledWith(SAVED);
  });

  it("goes as far as it can when the content got shorter", async () => {
    const going = navigate("/annonces/", "/annonces/x/", SAVED);
    await vi.advanceTimersByTimeAsync(3_000);
    expect(await going).toEqual(SAVED);
  });

  it("leaves the visitor who scrolls, or went elsewhere, alone", async () => {
    const scrolled = navigate("/annonces/", "/annonces/x/", SAVED);
    window.dispatchEvent(new Event("wheel"));
    expect(await scrolled).toBe(false);

    const left = navigate("/annonces/", "/annonces/x/", SAVED);
    shown = "/stats/";
    await vi.advanceTimersByTimeAsync(100);
    expect(await left).toBe(false);
  });
});
