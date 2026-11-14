import { flushPromises } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import { ApiError } from "../api/client";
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
