import { describe, expect, it, vi } from "vitest";

import { watchPageCacheVersion } from "../server/utils/pageCacheVersion";

function setup(versions: Array<string | Error>) {
  const fetchVersion = vi.fn(async () => {
    const next = versions.shift();
    if (next instanceof Error) throw next;
    return next as string;
  });
  const clear = vi.fn(async () => {});
  const check = watchPageCacheVersion({ fetchVersion, clear, intervalMs: 5000 });
  return { fetchVersion, clear, check };
}

describe("the page cache version", () => {
  it("drops the pages when the version changes, not on the first read", async () => {
    const { clear, check } = setup(["a", "a", "b"]);
    await check(0);
    await check(5000);
    expect(clear).not.toHaveBeenCalled();
    await check(10000);
    expect(clear).toHaveBeenCalledOnce();
  });

  it("reads the version at most once per interval, concurrent requests sharing it", async () => {
    const { fetchVersion, check } = setup(["a", "b"]);
    await Promise.all([check(0), check(0), check(4999)]);
    expect(fetchVersion).toHaveBeenCalledOnce();
    await check(5000);
    expect(fetchVersion).toHaveBeenCalledTimes(2);
  });

  it("keeps the pages while the API cannot be reached, then catches up", async () => {
    const { clear, check } = setup(["a", new Error("down"), "b"]);
    await check(0);
    await check(5000);
    expect(clear).not.toHaveBeenCalled();
    await check(10000);
    expect(clear).toHaveBeenCalledOnce();
  });
});
