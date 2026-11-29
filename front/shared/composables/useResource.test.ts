import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import { FRESH_MS } from "../resourceCache";
import { useResource } from "./useResource";

describe("useResource", () => {
  it("loads at once and reports ready", async () => {
    const resource = useResource(async () => [1, 2]);
    expect(resource.state.value).toBe("loading");
    await flushPromises();
    expect(resource.state.value).toBe("ready");
    expect(resource.data.value).toEqual([1, 2]);
  });

  it("tells an API 404 from any other failure", async () => {
    const missing = useResource(async () => {
      throw new ApiError(404, "NOT_FOUND", "nope");
    });
    const broken = useResource(async () => {
      throw new Error("network");
    });
    await flushPromises();
    expect(missing.state.value).toBe("not-found");
    expect(broken.state.value).toBe("failed");
  });

  it("waits for load() when not immediate, and drops a superseded answer", async () => {
    const answers: ((value: string) => void)[] = [];
    const resource = useResource(() => new Promise<string>((resolve) => answers.push(resolve)), {
      immediate: false,
    });
    expect(answers).toHaveLength(0);

    void resource.load();
    void resource.load();
    answers[1]!("second");
    await flushPromises();
    answers[0]!("first");
    await flushPromises();
    expect(resource.data.value).toBe("second");
  });

  it("refreshes in the background and keeps the data when that fails", async () => {
    let next: () => Promise<string> = async () => "v1";
    const resource = useResource(() => next());
    await flushPromises();

    next = async () => "v2";
    const pending = resource.refresh();
    expect(resource.state.value).toBe("ready"); // no loading flash
    expect(await pending).toBe(true);
    expect(resource.data.value).toBe("v2");

    next = async () => {
      throw new Error("network");
    };
    expect(await resource.refresh()).toBe(false);
    expect(resource.state.value).toBe("ready");
    expect(resource.data.value).toBe("v2");
  });
});

describe("useResource with a key", () => {
  afterEach(() => vi.useRealTimers());

  const open = (loader: () => Promise<string>) => useResource(loader, { key: () => "k" });

  /** Loaded once, long enough ago to be reloaded. */
  async function seen() {
    vi.useFakeTimers();
    open(async () => "v1");
    await flushPromises();
    vi.advanceTimersByTime(FRESH_MS);
  }

  it("does without a reload just after one", async () => {
    open(async () => "v1");
    await flushPromises();
    const loader = vi.fn(async () => "v2");
    expect(open(loader).data.value).toBe("v1");
    expect(loader).not.toHaveBeenCalled();
  });

  it("shows what it has while it reloads", async () => {
    await seen();
    const resource = open(async () => "v2");
    expect(resource.state.value).toBe("ready");
    expect(resource.data.value).toBe("v1");
    await flushPromises();
    expect(resource.data.value).toBe("v2");
  });

  it("keeps it, marked stale, when the reload fails, until one works", async () => {
    await seen();
    let next: () => Promise<string> = async () => Promise.reject(new Error("network"));
    const resource = open(() => next());
    await flushPromises();
    expect(resource.state.value).toBe("ready");
    expect(resource.stale.value).toBe(true);
    next = async () => "v2";
    await resource.refresh();
    expect(resource.stale.value).toBe(false);
  });

  it.each([
    [404, "not-found"],
    [403, "forbidden"],
  ])("forgets it once refused (%i)", async (status, state) => {
    await seen();
    const refused = open(async () => Promise.reject(new ApiError(status, "X", "no")));
    await flushPromises();
    expect(refused.data.value).toBeNull();
    expect(refused.state.value).toBe(state);
    expect(open(async () => "v2").data.value).toBeNull();
  });
});
