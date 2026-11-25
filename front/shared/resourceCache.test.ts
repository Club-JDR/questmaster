import { afterEach, describe, expect, it, vi } from "vitest";

import {
  clearCache,
  FRESH_MS,
  loadCached,
  MAX_AGE_MS,
  MAX_ENTRIES,
  readCache,
  shareLoad,
} from "./resourceCache";

afterEach(() => {
  clearCache();
  vi.useRealTimers();
});

function held() {
  let resolve!: (value: string) => void;
  const loader = vi.fn(() => new Promise<string>((done) => (resolve = done)));
  return { loader, answer: (value: string) => resolve(value) };
}

describe("resourceCache", () => {
  it("is fresh, then to reload, then forgotten", async () => {
    vi.useFakeTimers();
    await loadCached("k", async () => 1);
    expect(readCache("k")).toEqual({ data: 1, fresh: true });
    vi.advanceTimersByTime(FRESH_MS);
    expect(readCache("k")).toEqual({ data: 1, fresh: false });
    vi.advanceTimersByTime(MAX_AGE_MS);
    expect(readCache("k")).toBeNull();
  });

  it("drops the least recently used entry", async () => {
    for (let i = 0; i < MAX_ENTRIES; i += 1) await loadCached(`k${i}`, async () => i);
    readCache("k0");
    await loadCached("more", async () => "x");
    expect(readCache("k0")).not.toBeNull();
    expect(readCache("k1")).toBeNull();
  });

  it("shares a load, but not one started before a clear", async () => {
    const first = held();
    const second = held();
    const a = shareLoad("k", first.loader);
    expect(shareLoad("k", first.loader)).toBe(a);
    expect(first.loader).toHaveBeenCalledOnce();

    clearCache();
    const b = shareLoad("k", second.loader);
    expect(second.loader).toHaveBeenCalledOnce();
    first.answer("before");
    await a;
    expect(readCache("k")).toBeNull();
    second.answer("after");
    await b;
    expect(readCache("k")?.data).toBe("after");
  });

  it("keeps the latest request's answer, whichever comes last", async () => {
    const slow = held();
    const loading = loadCached("k", slow.loader);
    await loadCached("k", async () => "new");
    slow.answer("old");
    await loading;
    expect(readCache("k")?.data).toBe("new");
  });

  it("keeps what it had when a load fails", async () => {
    await loadCached("k", async () => 1);
    await expect(loadCached("k", async () => Promise.reject(new Error("network")))).rejects.toThrow();
    expect(readCache("k")?.data).toBe(1);
  });
});
