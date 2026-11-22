import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";

import ViewAsBanner from "./ViewAsBanner.vue";

const stopViewing = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: null as Record<string, unknown> | null,
});

vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
  stopViewing: () => stopViewing(),
}));

beforeEach(() => {
  session.user = { id: "2", name: "Alice", impersonator: { id: "1", name: "Notsag" } };
});
afterEach(() => vi.clearAllMocks());

describe("ViewAsBanner", () => {
  it("is hidden outside a view-as", () => {
    session.user = { id: "1", name: "Notsag", impersonator: null };
    expect(mount(ViewAsBanner).find("[role=region]").exists()).toBe(false);
  });

  it("names both identities and gives the admin their account back", async () => {
    const wrapper = mount(ViewAsBanner);
    expect(wrapper.text()).toContain("Vous incarnez Alice");
    expect(wrapper.text()).toContain("(Notsag)");

    await wrapper.get("button").trigger("click");
    expect(stopViewing).toHaveBeenCalledOnce();
  });

  it("says when the way back failed", async () => {
    stopViewing.mockRejectedValueOnce(new Error("nope"));
    const wrapper = mount(ViewAsBanner);
    await wrapper.get("button").trigger("click");
    await flushPromises();
    expect(wrapper.get("[role=alert]").text()).toContain("reconnectez-vous");
    expect(wrapper.get("button").attributes("disabled")).toBeUndefined();
  });
});
