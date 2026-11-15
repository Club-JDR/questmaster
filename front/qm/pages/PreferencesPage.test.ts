import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, reactive } from "vue";

import { ApiError } from "@shared/api/client";

import PreferencesPage from "./PreferencesPage.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "9", is_gm: true } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));
vi.mock("../components/forms/MarkdownEditor.vue", () => ({
  default: defineComponent({
    props: { modelValue: { type: String, required: true }, labelId: String },
    emits: ["update:modelValue"],
    setup(props, { emit, expose }) {
      expose({ focus: () => undefined });
      return () =>
        h("textarea", {
          id: props.labelId,
          value: props.modelValue,
          onInput: (event: Event) => emit("update:modelValue", (event.target as HTMLTextAreaElement).value),
        });
    },
  }),
}));

const SAVED = { game_defaults: { type: "campaign", system_id: 3, party_size: 5, ambience: ["epic"] } };

beforeEach(() => {
  session.user = { id: "9", is_gm: true };
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/users/me/preferences/") return SAVED;
    if (path === "/systems/") return [{ id: 3, name: "Cthulhu", icon: null }];
    if (path === "/vtts/") return [];
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockImplementation(async (_m: string, _p: string, _params: unknown, body: unknown) => body);
});
afterEach(() => vi.clearAllMocks());

describe("PreferencesPage", () => {
  it("shows the saved preferences and saves only the fields set", async () => {
    const wrapper = mount(PreferencesPage);
    await flushPromises();
    expect((wrapper.find("#pref_type").element as HTMLSelectElement).value).toBe("campaign");
    expect((wrapper.find("#pref_party_size").element as HTMLInputElement).value).toBe("5");
    expect((wrapper.find('input[value="epic"]').element as HTMLInputElement).checked).toBe(true);

    await wrapper.find("#pref_type").setValue("");
    await wrapper.find("textarea#pref_description_label").setValue("## Pitch");
    await wrapper.find("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("put", "/users/me/preferences/", {}, {
      game_defaults: { system_id: 3, party_size: 5, ambience: ["epic"], description: "## Pitch" },
    });
    expect(wrapper.find("[aria-live=polite]").text()).toContain("Préférences mises à jour.");
  });

  it("says when saving failed", async () => {
    apiSend.mockRejectedValue(new ApiError(500, "INTERNAL_ERROR", "x"));
    const wrapper = mount(PreferencesPage);
    await flushPromises();
    await wrapper.find("form").trigger("submit");
    await flushPromises();
    expect(wrapper.find("[aria-live=polite]").text()).toContain("Une erreur est survenue");
  });

  it("is for GMs only", async () => {
    session.user = { id: "5", is_gm: false };
    const wrapper = mount(PreferencesPage);
    await flushPromises();
    expect(wrapper.find("form").exists()).toBe(false);
    expect(wrapper.find("[role=alert]").text()).toContain("réservées aux MJ");
    expect(apiGet).not.toHaveBeenCalled();
  });
});
