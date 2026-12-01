import { enableAutoUnmount, flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

import { ApiError } from "@shared/api/client";

import KudosList from "./KudosList.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));

enableAutoUnmount(afterEach);

const ME = { id: "1", name: "Moi", avatar: "/m.webp" };
const ADA = { id: "2", name: "Ada", avatar: "/a.webp" };
const BOB = { id: "3", name: "Bob", avatar: "/b.webp" };
const DUNGEON = { id: 42, name: "Le donjon", slug: "le-donjon" };
const TOWER = { id: 43, name: "La tour", slug: "la-tour" };

function kudos(id: number, giver: object, receiver: object, game: object | null, extra: object = {}) {
  return {
    id,
    giver,
    receiver,
    game,
    campaign: null,
    anonymous: false,
    message: "Merci !",
    message_html: "<p>Merci !</p>",
    created_at: "2027-03-05T20:00:00+00:00",
    reported: false,
    ...extra,
  };
}

const page = (items: object[], total = items.length) => Promise.resolve({ items, total, page: 1, per_page: 20, pages: 1 });

const Blank = defineComponent({ render: () => h("p") });

async function mountList(props: Record<string, unknown> = {}): Promise<VueWrapper> {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/:path(.*)*", component: Blank }] });
  await router.push("/");
  const wrapper = mount(KudosList, {
    props: { mode: "received", memberId: "1", name: "Moi", sort: "date", own: true, canModerate: false, revision: 0, ...props },
    global: { plugins: [router], stubs: { KudosDialog: true } },
  });
  await flushPromises();
  return wrapper;
}

const dialog = (wrapper: VueWrapper, title: string) => wrapper.findAll("dialog").find((each) => each.text().includes(title))!;

beforeEach(() => {
  apiSend.mockResolvedValue({});
});
afterEach(() => vi.resetAllMocks());

describe("KudosList", () => {
  it("groups the received kudos by game, a deleted game under its own heading", async () => {
    apiGet.mockReturnValue(
      page([kudos(1, ADA, ME, DUNGEON), kudos(2, BOB, ME, DUNGEON), kudos(3, ADA, ME, null, { message: null, message_html: null })]),
    );
    const wrapper = await mountList({ sort: "game" });

    const headings = wrapper.findAll("h3").map((each) => each.text());
    expect(headings).toEqual(["Le donjon", "Annonce supprimée"]);
    expect(wrapper.get("h3 a").attributes("href")).toBe("/annonces/le-donjon/");
    expect(wrapper.findAll("h3")[0]!.element.nextElementSibling!.querySelectorAll("li")).toHaveLength(2);
    expect(wrapper.text()).toContain("Un pouce, sans message.");
  });

  it("groups the sent kudos by member, their game named in each", async () => {
    apiGet.mockReturnValue(page([kudos(4, ME, ADA, DUNGEON), kudos(5, ME, ADA, TOWER), kudos(6, ME, BOB, null)]));
    const wrapper = await mountList({ mode: "sent", sort: "member" });

    expect(apiGet).toHaveBeenCalledWith("/users/me/kudos/sent/", {}, { sort: "member", page: 1, per_page: 20 });
    expect(wrapper.findAll("h3").map((each) => each.text())).toEqual(["Ada", "Bob"]);
    expect(wrapper.text()).toContain("La tour");
    expect(wrapper.text()).toContain("Annonce supprimée");
  });

  it("loads the next page after the first one", async () => {
    const first = Array.from({ length: 20 }, (_, index) => kudos(index + 1, ADA, ME, DUNGEON));
    apiGet.mockReturnValueOnce(page(first, 21)).mockReturnValueOnce(page([kudos(21, BOB, ME, TOWER)], 21));
    const wrapper = await mountList();

    await wrapper.findAll("button").find((each) => each.text() === "Voir plus")!.trigger("click");
    await flushPromises();

    expect(apiGet).toHaveBeenLastCalledWith("/users/{userId}/kudos/", { userId: "1" }, { sort: "date", page: 2, per_page: 20 });
    expect(wrapper.findAll("li")).toHaveLength(21);
    expect(wrapper.text()).not.toContain("Voir plus");
  });

  it("says when the list could not be loaded", async () => {
    apiGet.mockRejectedValue(new Error("offline"));
    const wrapper = await mountList();

    expect(wrapper.get("[role=alert]").text()).toContain("Impossible de charger les remerciements");
  });

  it("says when there is nothing yet, in the words of whose list it is", async () => {
    apiGet.mockReturnValue(page([]));

    expect((await mountList()).text()).toContain("Pas encore de remerciement.");
    expect((await mountList({ own: false, name: "Ada" })).text()).toContain("Pas encore de remerciement pour Ada.");
    expect((await mountList({ mode: "sent" })).text()).toContain("Vous n'avez pas encore laissé de pouce.");
  });

  it("reports a received message with its reason, then hides it", async () => {
    apiGet.mockReturnValue(page([kudos(1, ADA, ME, DUNGEON)]));
    const wrapper = await mountList();

    await wrapper.get('[aria-label="Signaler le message de Ada"]').trigger("click");
    const report = dialog(wrapper, "Signaler ce remerciement");
    await report.get("textarea").setValue("  Méchant  ");
    await report.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/kudos/{kudosId}/report/", { kudosId: 1 }, { reason: "Méchant" });
    expect(wrapper.emitted("changed")![0]).toEqual(["Signalement envoyé aux admins. Le message ne vous est plus affiché."]);
  });

  it("keeps the report dialog open when the report fails", async () => {
    apiGet.mockReturnValue(page([kudos(1, ADA, ME, DUNGEON)]));
    apiSend.mockRejectedValueOnce(new ApiError(429, "RATE_LIMITED", "x"));
    const wrapper = await mountList();

    await wrapper.get('[aria-label="Signaler le message de Ada"]').trigger("click");
    await dialog(wrapper, "Signaler ce remerciement").get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/kudos/{kudosId}/report/", { kudosId: 1 }, { reason: null });
    expect(wrapper.text()).toContain("Trop de pouces d'un coup");
    expect(wrapper.emitted("changed")).toBeUndefined();
  });

  it("shows a reported message to its receiver as hidden, to others as flagged", async () => {
    apiGet.mockReturnValue(page([kudos(1, ADA, ME, DUNGEON, { reported: true })]));

    const own = await mountList();
    expect(own.text()).toContain("Message signalé aux admins");
    expect(own.find('[aria-label="Signaler le message de Ada"]').exists()).toBe(false);
    const other = await mountList({ own: false });
    expect(other.text()).toContain("Signalé");
    expect(other.html()).toContain("<p>Merci !</p>");
  });

  it("lets a moderator delete a received kudos after confirmation", async () => {
    apiGet.mockReturnValue(page([kudos(1, ADA, BOB, DUNGEON)]));
    const wrapper = await mountList({ own: false, canModerate: true });

    await wrapper.get('[aria-label="Supprimer le remerciement de Ada"]').trigger("click");
    const confirm = dialog(wrapper, "Supprimer ce remerciement ?");
    expect(confirm.text()).toContain("Le remerciement de Ada sera supprimé.");
    await confirm.findAll("button").find((each) => each.text() === "Supprimer")!.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("delete", "/kudos/{kudosId}/", { kudosId: 1 });
    expect(wrapper.emitted("changed")![0]).toEqual(["Remerciement supprimé."]);
  });

  it("withdraws a sent kudos, its deleted game named as such", async () => {
    apiGet.mockReturnValue(page([kudos(6, ME, BOB, null)]));
    const wrapper = await mountList({ mode: "sent" });

    await wrapper.get('[aria-label="Retirer le pouce laissé à Bob pour une partie supprimée"]').trigger("click");
    const confirm = dialog(wrapper, "Retirer ce pouce ?");
    expect(confirm.text()).toContain("Le pouce laissé à Bob pour une partie supprimée sera retiré.");
    await confirm.findAll("button").find((each) => each.text() === "Retirer")!.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("delete", "/kudos/{kudosId}/", { kudosId: 6 });
    expect(wrapper.emitted("changed")![0]).toEqual(["Pouce retiré."]);
  });

  it("opens the editor on a sent kudos", async () => {
    apiGet.mockReturnValue(page([kudos(4, ME, ADA, DUNGEON)]));
    const wrapper = await mountList({ mode: "sent" });

    expect(wrapper.find("kudos-dialog-stub").exists()).toBe(false);
    await wrapper.get('[aria-label="Modifier le pouce laissé à Ada pour Le donjon"]').trigger("click");

    expect(wrapper.get("kudos-dialog-stub").attributes("name")).toBe("Ada");
  });

  it("reads the list again when the page says it changed", async () => {
    apiGet.mockReturnValue(page([]));
    const wrapper = await mountList();
    apiGet.mockClear();

    await wrapper.setProps({ revision: 1 });
    await flushPromises();

    expect(apiGet).toHaveBeenCalledTimes(1);
  });
});
