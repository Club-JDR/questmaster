import { enableAutoUnmount, flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

import { ApiError } from "@shared/api/client";

import GratitudeLetters from "./GratitudeLetters.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));

enableAutoUnmount(afterEach);

const ME = { id: "1", name: "Lou", avatar: "/l.webp" };
const ADA = { id: "2", name: "Ada", avatar: "/a.webp" };
const BOB = { id: "3", name: "Bob", avatar: "/b.webp" };
const CHRISTMAS = { id: 3, name: "Lettres de gratitude 2027", emoji: "🎄", color: 0xbe2f30, closes_at: "2027-12-20T23:00:00+00:00" };
const VALENTINE = { id: 4, name: "Saint-Valentin 2028", emoji: null, color: null, closes_at: "2028-02-13T22:59:00+00:00" };

function letter(id: number, campaign: object, giver: object | null, extra: object = {}) {
  return {
    id,
    campaign,
    giver,
    receiver: ME,
    message: "Merci",
    message_html: `<p>Merci ${id}</p>`,
    anonymous: false,
    status: "approved",
    created_at: "2027-12-24T17:00:00+00:00",
    reported: false,
    ...extra,
  };
}

const Blank = defineComponent({ render: () => h("p") });

async function mountLetters(props: Record<string, unknown> = {}): Promise<VueWrapper> {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/:path(.*)*", component: Blank }] });
  await router.push("/");
  const wrapper = mount(GratitudeLetters, {
    props: { memberId: "1", name: "Lou", own: true, canModerate: false, revision: 0, ...props },
    global: { plugins: [router] },
  });
  await flushPromises();
  return wrapper;
}

const dialog = (wrapper: VueWrapper, title: string) => wrapper.findAll("dialog").find((each) => each.text().includes(title))!;

beforeEach(() => {
  apiGet.mockResolvedValue([letter(1, CHRISTMAS, ADA), letter(2, CHRISTMAS, null, { anonymous: true }), letter(3, VALENTINE, BOB)]);
  apiSend.mockResolvedValue(undefined);
});
afterEach(() => vi.resetAllMocks());

describe("GratitudeLetters", () => {
  it("shows one band per campaign, its letters under it", async () => {
    const wrapper = await mountLetters();

    expect(apiGet).toHaveBeenCalledWith("/users/{userId}/gratitude/", { userId: "1" });
    const bands = wrapper.findAll("h3").map((each) => each.text().replace(/\s+/g, " "));
    expect(bands).toEqual(["🎄Lettres de gratitude 2027 · 2 lettres", "Saint-Valentin 2028 · 1 lettre"]);
    expect(wrapper.get("#letters-3").attributes("style")).toContain("background");
    expect(wrapper.text()).toContain("Vos lettres sont privées");
    expect(wrapper.html()).toContain("<p>Merci 1</p>");
  });

  it("keeps an anonymous writer unnamed to the receiver", async () => {
    const wrapper = await mountLetters();

    expect(wrapper.text()).toContain("Une personne anonyme");
    expect(wrapper.find('[aria-label="Signaler la lettre de Anonyme"]').exists()).toBe(true);
    expect(wrapper.find('[aria-label^="Supprimer"]').exists()).toBe(false);
  });

  it("names an anonymous writer to a moderator, who may delete the letter", async () => {
    apiGet.mockResolvedValue([letter(5, CHRISTMAS, ADA, { anonymous: true, reported: true })]);
    const wrapper = await mountLetters({ memberId: "9", name: "Bob", own: false, canModerate: true });

    expect(wrapper.text()).toContain("Lettres privées de Bob, affichées pour la modération.");
    expect(wrapper.text()).toContain("Anonyme pour Bob");
    expect(wrapper.text()).toContain("Signalée");
    expect(wrapper.html()).toContain("<p>Merci 5</p>");
    expect(wrapper.find('[aria-label^="Signaler"]').exists()).toBe(false);

    await wrapper.get('[aria-label="Supprimer la lettre de Ada"]').trigger("click");
    const confirm = dialog(wrapper, "Supprimer cette lettre ?");
    expect(confirm.text()).toContain("La lettre de Ada sera supprimée.");
    await confirm.findAll("button").find((each) => each.text() === "Supprimer")!.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("delete", "/kudos/{kudosId}/", { kudosId: 5 });
    expect(wrapper.emitted("changed")![0]).toEqual(["Lettre supprimée."]);
  });

  it("hides a reported letter from its receiver, with nothing left to report", async () => {
    apiGet.mockResolvedValue([letter(6, CHRISTMAS, ADA, { reported: true })]);
    const wrapper = await mountLetters();

    expect(wrapper.text()).toContain("Lettre signalée aux admins : elle ne vous est plus affichée.");
    expect(wrapper.html()).not.toContain("<p>Merci 6</p>");
    expect(wrapper.find('[aria-label^="Signaler"]').exists()).toBe(false);
  });

  it("reports a letter with its reason", async () => {
    const wrapper = await mountLetters();

    await wrapper.get('[aria-label="Signaler la lettre de Ada"]').trigger("click");
    const report = dialog(wrapper, "Signaler cette lettre");
    await report.get("textarea").setValue("  Pas gentil  ");
    await report.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/kudos/{kudosId}/report/", { kudosId: 1 }, { reason: "Pas gentil" });
    expect(wrapper.emitted("changed")![0]).toEqual(["Signalement envoyé aux admins. La lettre ne vous est plus affichée."]);
  });

  it("says why a report failed and sends no reason when none is given", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(404, "NOT_FOUND", "gone"));
    const wrapper = await mountLetters();

    await wrapper.get('[aria-label="Signaler la lettre de Bob"]').trigger("click");
    await dialog(wrapper, "Signaler cette lettre").get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/kudos/{kudosId}/report/", { kudosId: 3 }, { reason: null });
    expect(wrapper.text()).toContain("Cette lettre ou ce membre n'existe plus.");
    expect(wrapper.emitted("changed")).toBeUndefined();
  });

  it("shows nothing without letters", async () => {
    apiGet.mockResolvedValue([]);
    const wrapper = await mountLetters();

    expect(wrapper.find("#lettres").exists()).toBe(false);
  });

  it("says when the letters could not be loaded", async () => {
    apiGet.mockRejectedValue(new Error("offline"));
    const wrapper = await mountLetters();

    expect(wrapper.get("[role=alert]").text()).toBe("Impossible de charger les lettres. Réessayez.");
  });

  it("reads the letters again when the page says they changed", async () => {
    const wrapper = await mountLetters();
    apiGet.mockClear();

    await wrapper.setProps({ revision: 1 });
    await flushPromises();

    expect(apiGet).toHaveBeenCalledTimes(1);
  });
});
