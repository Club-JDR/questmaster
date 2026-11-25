import { beforeEach, describe, expect, it, vi } from "vitest";

import { readCache } from "@shared/resourceCache";

import { gameKey, HOVER_MS, useGamePrefetch } from "./gamePage";

const apiGet = vi.fn();
vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));
vi.mock("./pages/GamePage.vue", () => ({ default: {} }));

const pointer = (pointerType: string) => ({ pointerType }) as PointerEvent;
const focused = (visible: boolean) => ({ target: { matches: () => visible } }) as unknown as FocusEvent;

beforeEach(() => {
  vi.useFakeTimers();
  apiGet.mockReset();
  apiGet.mockResolvedValue({ slug: "x" });
  return () => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  };
});

describe("useGamePrefetch", () => {
  it("loads a game's page once pointed at, not passed over nor touched", async () => {
    const on = useGamePrefetch()("x");
    on.pointerenter(pointer("mouse"));
    await vi.advanceTimersByTimeAsync(HOVER_MS - 1);
    on.pointerleave();
    on.pointerenter(pointer("touch"));
    await vi.advanceTimersByTimeAsync(HOVER_MS);
    expect(apiGet).not.toHaveBeenCalled();

    on.pointerenter(pointer("mouse"));
    await vi.advanceTimersByTimeAsync(HOVER_MS);
    expect(apiGet).toHaveBeenCalledExactlyOnceWith("/games/{slug}/page/", { slug: "x" });
    expect(readCache(gameKey("x"))?.fresh).toBe(true);
    on.focus(focused(true));
    expect(apiGet).toHaveBeenCalledOnce();
  });

  it("loads it on keyboard focus, and ignores a failure", async () => {
    apiGet.mockRejectedValue(new Error("network"));
    const on = useGamePrefetch()("x");
    on.focus(focused(false));
    expect(apiGet).not.toHaveBeenCalled();
    on.focus(focused(true));
    await vi.runAllTimersAsync();
    expect(apiGet).toHaveBeenCalledOnce();
    expect(readCache(gameKey("x"))).toBeNull();
  });

  it("asks for nothing on a connection that saves data", () => {
    vi.stubGlobal("navigator", { connection: { saveData: true } });
    useGamePrefetch()("x").focus(focused(true));
    expect(apiGet).not.toHaveBeenCalled();
  });
});
