import { enableAutoUnmount, flushPromises, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError, type Schemas } from "@shared/api/client";

import DecisionsAdminPage from "./DecisionsAdminPage.vue";
import { mountAdmin } from "./testing";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "111111111111111111", is_admin: true, permissions: [] } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

enableAutoUnmount(afterEach);

type Decision = Schemas["Decision"];
const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/decisions/", component: DecisionsAdminPage, meta: { admin: { permission: null } } },
];
const ADA = { id: "1", name: "Ada", avatar: "/a.webp" };
const OPEN: Decision = {
  id: 2,
  subject: "Convention",
  detail: "Le club y va.",
  link: "https://discord.com/channels/1/2/3",
  message_url: null,
  created_by: ADA,
  created_at: "2027-12-01T09:00:00+00:00",
  ends_at: "2027-12-04T09:00:00+00:00",
  closed_at: null,
  majority: "simple",
  min_votes: 1,
  closes_early: true,
  outcome: null,
  votes: [],
  edits: [],
};
const CLOSED: Decision = {
  ...OPEN,
  id: 1,
  subject: "Logo",
  link: null,
  message_url: "https://discord.com/channels/1/4/5",
  created_by: null,
  closed_at: "2027-12-03T09:00:00+00:00",
  outcome: "adopted",
  votes: [
    { id: 1, user: ADA, choice: "for" },
    { id: 2, user: null, choice: "for" },
    { id: 3, user: { ...ADA, id: "2", name: "Bob" }, choice: "abstain" },
  ],
};

const BOB = { ...ADA, id: "2", name: "Bob" };
const CARL = { ...ADA, id: "3", name: "Carl" };

async function mountPage(items: Decision[], query = "") {
  apiGet.mockImplementation((path: string) =>
    Promise.resolve(path === "/projects/admins/" ? [ADA, BOB, CARL] : { items, total: items.length, page: 1, per_page: 25, pages: 1 }),
  );
  const { wrapper, router } = await mountAdmin(ROUTES, `/admin/decisions/${query}`);
  return { cards: wrapper.findAll("article"), wrapper, router };
}

beforeEach(() => {
  apiGet.mockReset();
  apiSend.mockReset();
  apiSend.mockResolvedValue({});
});

const dialog = (wrapper: VueWrapper, title: string) => wrapper.findAll("dialog").find((each) => each.text().includes(title))!;
async function click(scope: VueWrapper | ReturnType<VueWrapper["get"]>, text: string): Promise<void> {
  await scope.findAll("button").find((each) => each.text().includes(text))!.trigger("click");
  await flushPromises();
}

describe("the admins' decisions", () => {
  it("shows an open vote, its end and its links", async () => {
    const { cards } = await mountPage([OPEN]);
    expect(cards[0]!.text()).toContain("En cours");
    expect(cards[0]!.text()).toContain("Fin du vote : 4 décembre 2027");
    expect(cards[0]!.text()).toContain("dès que tous les admins ont voté");
    expect(cards[0]!.text()).toContain("Majorité simple (plus de la moitié), 1 vote au minimum");
    expect(cards[0]!.text()).toContain("Pour (0)");
    expect(cards[0]!.findAll("a").map((link) => link.text())).toEqual(["Message d'origine"]);
  });

  it("shows a closed one, who voted what, a deleted account included", async () => {
    const { cards } = await mountPage([CLOSED]);
    const text = cards[0]!.text();
    expect(text).toContain("Actée");
    expect(text).toContain("Ancien membre");
    expect(cards[0]!.findAll("dd").map((each) => each.text())).toEqual(["Ada, Ancien membre", "—", "Bob"]);
    expect(cards[0]!.get("a").attributes("href")).toBe(CLOSED.message_url);
    expect(cards[0]!.find("details").exists()).toBe(false);
  });

  it("has « Aide » in its title row: it has no guided tour", async () => {
    const { wrapper } = await mountPage([]);
    const help = wrapper.get("h1").element.parentElement!.querySelector("[data-admin-help]");
    expect(help?.getAttribute("href")).toBe("/aide/admin-decisions/");
    expect(wrapper.findAll("[data-admin-help]")).toHaveLength(1);
  });

  it("says how to ask for one when there is none, and follows the page", async () => {
    const { wrapper, router } = await mountPage([]);
    expect(wrapper.text()).toContain("Aucune décision");
    await router.push("/admin/decisions/?page=2");
    await flushPromises();
    expect(apiGet).toHaveBeenLastCalledWith("/decisions/", {}, { page: 2, per_page: 25 });
  });

  it("asks for one from QuestMaster, ending on Paris time", async () => {
    const { wrapper } = await mountPage([]);
    await click(wrapper, "Demander une décision");
    const form = dialog(wrapper, "Demander une décision").get("form");
    expect((form.get('input[type="datetime-local"]').element as HTMLInputElement).value).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/);
    await form.get("input").setValue(" Convention ");
    await form.get("textarea").setValue("Le club y va.");
    await form.get('input[type="datetime-local"]').setValue("2027-12-04T20:00");
    await form.trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/decisions/", {}, {
      subject: "Convention",
      detail: "Le club y va.",
      link: null,
      ends_at: "2027-12-04T20:00",
    });
    expect(wrapper.text()).toContain("le bot la poste dans le salon des décisions");
  });

  it("says in French when no channel is set, the form kept open", async () => {
    apiSend.mockRejectedValue(new ApiError(400, "DECISIONS_NO_CHANNEL", "No channel."));
    const { wrapper } = await mountPage([]);
    await click(wrapper, "Demander une décision");
    const asking = dialog(wrapper, "Demander une décision");
    await asking.get("input").setValue("Convention");
    await asking.get("textarea").setValue("Le club y va.");
    await asking.get("form").trigger("submit");
    await flushPromises();
    expect(asking.get('[role="alert"]').text()).toContain("Le salon des décisions n'est pas réglé");
  });

  it("edits an open one's text, with no reason asked nor outcome or votes, sending only what changed", async () => {
    const { wrapper } = await mountPage([OPEN]);
    await click(wrapper.get("article"), "Modifier");
    const form = dialog(wrapper, "Modifier la décision").get("form");
    expect(form.find("select").exists()).toBe(false); // no vote to correct while open
    expect(form.text()).not.toContain("Pourquoi");
    expect(form.findAll("textarea")).toHaveLength(1); // the detail alone
    expect(form.find("[data-reset-votes]").exists()).toBe(false); // no vote to reset yet
    await form.get("input").setValue("Convention 2027");
    await form.trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("put", "/decisions/{decisionId}/", { decisionId: 2 }, {
      subject: "Convention 2027",
    });
  });

  it("resets the votes of an open one from a warning, saying so once ticked", async () => {
    const voted: Decision = { ...OPEN, votes: [{ id: 1, user: ADA, choice: "for" }, { id: 2, user: BOB, choice: "against" }] };
    const { wrapper } = await mountPage([voted]);
    await click(wrapper.get("article"), "Modifier");
    const form = dialog(wrapper, "Modifier la décision").get("form");
    const warning = form.get("[data-reset-votes]");
    expect(warning.classes()).toContain("alert-warning");
    expect(warning.get("label").text()).toBe("Réinitialiser les votes");
    expect(warning.find('[role="status"]').exists()).toBe(false);
    await form.get("textarea").setValue("Le club y va deux jours.");
    await form.get('input[type="checkbox"]').setValue(true);
    expect(warning.get('[role="status"]').text()).toBe("Les 2 votes seront remis à zéro à l'enregistrement.");
    await form.trigger("submit");
    await flushPromises();
    expect(apiSend.mock.calls[0]![3]).toEqual({ detail: "Le club y va deux jours.", reset_votes: true });
    expect(wrapper.text()).toContain("le bot demande aux admins de revoter");
  });

  it("says nothing changed rather than sending an empty edit", async () => {
    const { wrapper } = await mountPage([OPEN]);
    await click(wrapper.get("article"), "Modifier");
    const edition = dialog(wrapper, "Modifier la décision");
    await edition.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend).not.toHaveBeenCalled();
    expect(edition.get('[role="alert"]').text()).toBe("Rien n'a changé.");
  });

  it("corrects only the votes of a closed one, saying why, a deleted account's left alone", async () => {
    const { wrapper } = await mountPage([CLOSED]);
    await click(wrapper.get("article"), "Corriger les votes");
    const edition = dialog(wrapper, "Corriger les votes");
    expect(apiGet).toHaveBeenCalledWith("/projects/admins/");
    expect(edition.findAll("input")).toHaveLength(0); // no subject, link nor end
    expect(edition.findAll("textarea")).toHaveLength(1); // the reason alone
    expect(edition.text()).toContain("Ancien membre : Pour (compte supprimé, non modifiable)");
    await edition.get(`select[id$="-vote-${ADA.id}"]`).setValue("against");
    await click(edition, "Retirer le vote de Bob");
    await edition.get('select[id$="-add"]').setValue(CARL.id);
    await click(edition, "Ajouter");
    await edition.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend).not.toHaveBeenCalled();
    expect(edition.get('[role="alert"]').text()).toBe("Dites pourquoi vous corrigez les votes.");

    await edition.get("textarea").setValue(" Ada avait voté Contre ");
    await edition.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend.mock.calls[0]![3]).toEqual({
      reason: "Ada avait voté Contre",
      votes: [
        { user_id: ADA.id, choice: "against" },
        { user_id: CARL.id, choice: "for" },
      ],
    });
    expect(wrapper.text()).toContain("Les votes de « Logo » sont corrigés et recomptés.");
  });

  it("offers no correction of a cancelled vote", async () => {
    const { cards } = await mountPage([{ ...CLOSED, outcome: "cancelled" }]);
    expect(cards[0]!.findAll("button").some((each) => each.text().includes("Corriger"))).toBe(false);
  });

  it("words a vote that ended meanwhile in French", async () => {
    apiSend.mockRejectedValue(new ApiError(400, "DECISION_CLOSED", "Over."));
    const { wrapper } = await mountPage([OPEN]);
    await click(wrapper.get("article"), "Modifier");
    const edition = dialog(wrapper, "Modifier la décision");
    await edition.get("input").setValue("Autre");
    await edition.get("form").trigger("submit");
    await flushPromises();
    expect(edition.get('[role="alert"]').text()).toContain("Le vote vient de se terminer");
  });

  it("shows the edits, the latest first: who, why, what changed", async () => {
    const edited: Decision = {
      ...CLOSED,
      outcome: "rejected",
      edits: [
        {
          id: 1,
          user: BOB,
          created_at: "2027-12-03T10:00:00+00:00",
          reason: "Coquille",
          reset_votes: false,
          changes: [{ field: "subject", before: "Logos", after: "Logo" }],
          votes: [],
        },
        {
          id: 2,
          user: null,
          created_at: "2027-12-03T11:00:00+00:00",
          reason: "Ada avait voté Contre",
          reset_votes: false,
          changes: [{ field: "outcome", before: "adopted", after: "rejected" }],
          votes: [
            { user: ADA, before: "for", after: "against" },
            { user: CARL, before: null, after: "for" },
          ],
        },
      ],
    };
    const { cards } = await mountPage([edited]);
    const toggle = cards[0]!.get("[data-details-toggle]");
    expect(toggle.text()).toBe("Modifications (2)");
    await toggle.trigger("click");
    const history = cards[0]!.get('ol[aria-label="Modifications"]');
    const entries = history.findAll(":scope > li").map((entry) => entry.text());
    expect(entries[0]).toContain("Par Ancien membre");
    expect(entries[0]).toContain("« Ada avait voté Contre »");
    expect(entries[0]).toContain("Résultat : Actée → Rejetée");
    expect(entries[0]).toContain("Vote de Ada : Pour → Contre");
    expect(entries[0]).toContain("Vote de Carl ajouté : Pour");
    expect(entries[1]).toContain("Par Bob");
    expect(entries[1]).toContain("Sujet : Logos → Logo");
  });
});
