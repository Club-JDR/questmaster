import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import UserTypeahead from "./UserTypeahead.vue";

const apiGet = vi.fn();

vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));

const USERS = [
  { id: "1", name: "Alice", username: "alice", avatar: "/a.webp" },
  { id: "2", name: "Bob", username: null, avatar: "/b.webp" },
];

function mountTypeahead() {
  return mount(UserTypeahead, {
    props: { inputId: "who", label: "Rechercher" },
    attachTo: document.body,
  });
}

async function typeAndWait(wrapper: ReturnType<typeof mountTypeahead>, value: string) {
  await wrapper.get("input").setValue(value);
  vi.advanceTimersByTime(250);
  await flushPromises();
}

beforeEach(() => {
  vi.useFakeTimers();
  apiGet.mockReset();
  apiGet.mockResolvedValue(USERS);
});
afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

describe("UserTypeahead", () => {
  it("searches after two characters, once typing pauses", async () => {
    const wrapper = mountTypeahead();
    await typeAndWait(wrapper, "a");
    expect(apiGet).not.toHaveBeenCalled();

    await typeAndWait(wrapper, "al");
    expect(apiGet).toHaveBeenCalledWith("/users/search/", {}, { q: "al" });
    const input = wrapper.get("input");
    expect(input.attributes("aria-expanded")).toBe("true");
    expect(wrapper.findAll('[role="option"]').map((o) => o.text())).toEqual([
      "Alice (alice)",
      "Bob",
    ]);
  });

  it("picks with the keyboard and resolves to the picked id", async () => {
    const wrapper = mountTypeahead();
    await typeAndWait(wrapper, "al");
    const input = wrapper.get("input");

    await input.trigger("keydown", { key: "ArrowDown" });
    await input.trigger("keydown", { key: "ArrowDown" });
    expect(input.attributes("aria-activedescendant")).toBe("who-list-opt-1");
    expect(wrapper.get("#who-list-opt-1").attributes("aria-selected")).toBe("true");
    await input.trigger("keydown", { key: "Enter" });

    expect((input.element as HTMLInputElement).value).toBe("Bob");
    expect(input.attributes("aria-expanded")).toBe("false");
    expect((wrapper.vm as unknown as { resolve: () => string | null }).resolve()).toBe("2");
  });

  it("closes on Escape", async () => {
    const wrapper = mountTypeahead();
    await typeAndWait(wrapper, "al");
    await wrapper.get("input").trigger("keydown", { key: "Escape" });
    expect(wrapper.findAll('[role="option"]')).toHaveLength(0);
  });

  it("accepts a raw Discord id, and explains what is expected otherwise", async () => {
    const wrapper = mountTypeahead();
    const resolve = () => (wrapper.vm as unknown as { resolve: () => string | null }).resolve();

    await wrapper.get("input").setValue("@123456789012345678");
    expect(resolve()).toBe("123456789012345678");

    await wrapper.get("input").setValue("nobody");
    expect(resolve()).toBeNull();
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toContain("Choisissez une personne");
    expect(wrapper.get("input").attributes("aria-describedby")).toBe("who-error");
  });
});
