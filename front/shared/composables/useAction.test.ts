import { describe, expect, it, vi } from "vitest";

import { useAction } from "./useAction";

describe("useAction", () => {
  it("is busy while the task runs, then reports success", async () => {
    const { busy, run } = useAction();
    const onError = vi.fn();
    let finish = () => {};
    const result = run(() => new Promise<void>((resolve) => (finish = resolve)), onError);
    expect(busy.value).toBe(true);
    finish();
    expect(await result).toBe(true);
    expect(busy.value).toBe(false);
    expect(onError).not.toHaveBeenCalled();
  });

  it("ignores a second send while one is running, and takes the next one after", async () => {
    const { run } = useAction();
    const second = vi.fn(async () => {});
    let finish = () => {};
    const first = run(() => new Promise<void>((resolve) => (finish = resolve)), vi.fn());
    expect(await run(second, vi.fn())).toBe(false);
    expect(second).not.toHaveBeenCalled();
    finish();
    await first;
    expect(await run(second, vi.fn())).toBe(true);
    expect(second).toHaveBeenCalledOnce();
  });

  it("hands the failure over and stays busy until it is dealt with", async () => {
    const { busy, run } = useAction();
    const failure = new Error("network");
    const seen: unknown[] = [];
    const ok = await run(
      () => Promise.reject(failure),
      async (error) => {
        await Promise.resolve();
        seen.push(error, busy.value);
      },
    );
    expect(ok).toBe(false);
    expect(seen).toEqual([failure, true]);
    expect(busy.value).toBe(false);
  });

  it("is released even when the failure handler throws", async () => {
    const { busy, run } = useAction();
    const broken = run(
      () => Promise.reject(new Error("network")),
      () => {
        throw new Error("handler");
      },
    );
    await expect(broken).rejects.toThrow("handler");
    expect(busy.value).toBe(false);
  });
});
