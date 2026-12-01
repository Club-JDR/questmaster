import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, reactive } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

import type { Schemas } from "@shared/api/client";
import { ApiError } from "@shared/api/client";

import GratitudePage from "./GratitudePage.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "1", name: "Lou", is_admin: false, permissions: [] as string[] },
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("../components/forms/MarkdownEditor.vue", () => ({
  __esModule: true,
  default: defineComponent({
    props: { modelValue: { type: String, required: true }, labelId: String },
    emits: ["update:modelValue"],
    setup(props, { emit }) {
      return () =>
        h("textarea", {
          "aria-labelledby": props.labelId,
          value: props.modelValue,
          onInput: (event: Event) => emit("update:modelValue", (event.target as HTMLTextAreaElement).value),
        });
    },
  }),
}));
vi.mock("@shared/composables/useSession", () => ({
  loginUrl: (next: string) => `/login/?next=${next}`,
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

type Page = Schemas["GratitudeCampaignPage"];
const REF = { id: 3, name: "Saint-Valentin 2028", emoji: "💌", color: 0xe469bb, closes_at: "2028-02-13T22:59:00+00:00" };
const RECEIVER = "234567890123456789";

function campaign(overrides: Partial<Page> = {}): Page {
  return {
    ...REF,
    intro: "Une lettre, une seule.",
    opens_at: "2028-01-31T23:00:00+00:00",
    delivers_at: "2028-02-14T07:00:00+00:00",
    delivered_at: null,
    moderated: true,
    allow_anonymous: true,
    max_letters: 1,
    status: "open",
    counts: null,
    my_letters: [],
    remaining: 1,
    ...overrides,
  };
}

const letter: Schemas["Letter"] = {
  id: 12,
  campaign: REF,
  giver: { id: "1", name: "Lou", avatar: "/a.webp" },
  receiver: { id: RECEIVER, name: "Camille", avatar: "/a.webp" },
  message: "Merci pour tout",
  message_html: "<p>Merci pour <strong>tout</strong></p>",
  anonymous: true,
  status: "pending",
  created_at: "2028-02-02T20:00:00+00:00",
  reported: false,
};

let answer: Page = campaign();

async function mountAt(url: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/lettres/:id(\\d+)/", component: GratitudePage },
      { path: "/:rest(.*)*", component: { template: "<p />" } },
    ],
  });
  await router.push(url);
  const wrapper = mount(GratitudePage, { global: { plugins: [router] }, attachTo: document.body });
  await flushPromises();
  return wrapper;
}

beforeEach(() => {
  apiGet.mockReset();
  apiSend.mockReset();
  answer = campaign();
  apiGet.mockImplementation(async () => answer);
});

describe("GratitudePage", () => {
  it("shows the campaign's band and rules, and writes an anonymous letter", async () => {
    apiSend.mockImplementation(async () => {
      answer = campaign({ my_letters: [letter], remaining: 0 });
      return letter;
    });
    const wrapper = await mountAt("/lettres/3/");

    expect(apiGet).toHaveBeenCalledWith("/gratitude/campaigns/{campaignId}/", { campaignId: 3 });
    expect(wrapper.get("h1").text()).toContain("Saint-Valentin 2028");
    expect(wrapper.text()).toContain("Une seule lettre, pour la personne de votre choix.");
    expect(wrapper.text()).toContain("Les admins relisent chaque lettre avant sa distribution.");

    await wrapper.get("#letter-receiver").setValue(RECEIVER);
    await wrapper.get("textarea").setValue("  Merci pour tout  ");
    await wrapper.get('input[type="checkbox"]').setValue(true);
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "post",
      "/gratitude/campaigns/{campaignId}/letters/",
      { campaignId: 3 },
      { receiver_id: RECEIVER, message: "Merci pour tout", anonymous: true },
    );
    expect(wrapper.text()).toContain("Vous avez écrit toutes les lettres que permet cette campagne.");
    expect(wrapper.text()).toContain("Pour Camille");
    expect(wrapper.text()).toContain("En attente de validation par les admins.");
    wrapper.unmount();
  });

  it("words a refusal by its code", async () => {
    apiSend.mockRejectedValue(new ApiError(409, "LETTER_ALREADY_WRITTEN", "nope"));
    const wrapper = await mountAt("/lettres/3/");

    await wrapper.get("#letter-receiver").setValue(RECEIVER);
    await wrapper.get("textarea").setValue("Merci");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(wrapper.get('[role="alert"]').text()).toBe("Vous avez déjà écrit à ce membre : modifiez votre lettre.");
    wrapper.unmount();
  });

  it("sends to the letters received once delivered, without the form", async () => {
    answer = campaign({ status: "delivered", delivered_at: "2028-02-14T07:00:00+00:00", my_letters: [{ ...letter, status: "approved" }] });
    const wrapper = await mountAt("/lettres/3/");

    expect(wrapper.find("#letter-receiver").exists()).toBe(false);
    expect(wrapper.get('a[href="/profil/?onglet=remerciements#lettres"]').text()).toContain("Lire mes lettres reçues");
    expect(wrapper.text()).toContain("Distribuée.");
    wrapper.unmount();
  });

  it("states each campaign's rules, and links its managers to its letters", async () => {
    session.user.permissions = ["gratitude.manage"];
    answer = campaign({ max_letters: 3, remaining: 2, allow_anonymous: false, moderated: false });
    const wrapper = await mountAt("/lettres/3/");

    expect(wrapper.text()).toContain("Jusqu'à 3 lettres, une par membre.");
    expect(wrapper.text()).toContain("Les lettres sont signées.");
    expect(wrapper.text()).not.toContain("Les admins relisent");
    expect(wrapper.text()).toContain("Encore 2 lettres possibles.");
    expect(wrapper.find('input[type="checkbox"]').exists()).toBe(false);
    expect(wrapper.get('a[href="/admin/gratitude/3/letters"]').text()).toContain("Gérer les lettres");
    session.user.permissions = [];
    wrapper.unmount();
  });

  it("allows as many letters as one wants when there is no limit", async () => {
    answer = campaign({ max_letters: null, remaining: null });
    const wrapper = await mountAt("/lettres/3/");

    expect(wrapper.text()).toContain("Autant de lettres que vous voulez, une par membre.");
    expect(wrapper.text()).not.toContain("possible");
    expect(wrapper.find('a[href="/admin/gratitude/3/letters"]').exists()).toBe(false);
    wrapper.unmount();
  });

  it("asks for a few words before sending an empty letter", async () => {
    const wrapper = await mountAt("/lettres/3/");

    await wrapper.get("#letter-receiver").setValue(RECEIVER);
    await wrapper.get("textarea").setValue("   ");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).not.toHaveBeenCalled();
    expect(wrapper.get('[role="alert"]').text()).toBe("Écrivez quelques mots.");
    wrapper.unmount();
  });

  it("rewrites one's letter, signed this time", async () => {
    answer = campaign({ my_letters: [letter], remaining: 0 });
    apiSend.mockResolvedValue(letter);
    const wrapper = await mountAt("/lettres/3/");
    apiGet.mockClear();

    await wrapper.get('[aria-label="Modifier la lettre pour Camille"]').trigger("click");
    await flushPromises();
    const dialog = wrapper.findAll("dialog").find((each) => each.text().includes("Lettre pour Camille"))!;
    expect((dialog.get("textarea").element as HTMLTextAreaElement).value).toBe("Merci pour tout");
    expect(dialog.text()).toContain("Modifiée, elle repasse en validation.");
    await dialog.get("textarea").setValue(" Merci pour tout, vraiment ");
    await dialog.get('input[type="checkbox"]').setValue(false);
    await dialog.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/gratitude/letters/{letterId}/", { letterId: 12 }, {
      message: "Merci pour tout, vraiment",
      anonymous: false,
    });
    expect(apiGet).toHaveBeenCalled();
    wrapper.unmount();
  });

  it("keeps the editor open and says why a rewrite was refused", async () => {
    answer = campaign({ my_letters: [letter], remaining: 0 });
    apiSend.mockRejectedValue(new ApiError(400, "CAMPAIGN_NOT_OPEN", "closed"));
    const wrapper = await mountAt("/lettres/3/");

    await wrapper.get('[aria-label="Modifier la lettre pour Camille"]').trigger("click");
    await flushPromises();
    const dialog = wrapper.findAll("dialog").find((each) => each.text().includes("Lettre pour Camille"))!;
    await dialog.get("form").trigger("submit");
    await flushPromises();

    expect(dialog.get('[role="alert"]').text()).toBe("L'écriture des lettres est close pour cette campagne.");
    wrapper.unmount();
  });

  it("withdraws one's letter after confirmation", async () => {
    answer = campaign({ my_letters: [letter], remaining: 0 });
    apiSend.mockResolvedValue(undefined);
    const wrapper = await mountAt("/lettres/3/");

    await wrapper.get('[aria-label="Retirer la lettre pour Camille"]').trigger("click");
    const dialog = wrapper.findAll("dialog").find((each) => each.text().includes("Retirer cette lettre ?"))!;
    expect(dialog.text()).toContain("La lettre pour Camille sera retirée");
    await dialog.findAll("button").find((each) => each.text() === "Retirer")!.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("delete", "/gratitude/letters/{letterId}/", { letterId: 12 });
    wrapper.unmount();
  });

  it("says why a letter could not be withdrawn", async () => {
    answer = campaign({ my_letters: [letter], remaining: 0 });
    apiSend.mockRejectedValue(new ApiError(404, "NOT_FOUND", "gone"));
    const wrapper = await mountAt("/lettres/3/");

    await wrapper.get('[aria-label="Retirer la lettre pour Camille"]').trigger("click");
    const dialog = wrapper.findAll("dialog").find((each) => each.text().includes("Retirer cette lettre ?"))!;
    await dialog.findAll("button").find((each) => each.text() === "Retirer")!.trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("Cette lettre ou ce membre n'existe plus.");
    wrapper.unmount();
  });
});
