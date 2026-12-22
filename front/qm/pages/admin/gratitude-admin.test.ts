import { enableAutoUnmount, flushPromises, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import { takePendingFlashes } from "../../flash";
import GratitudeCampaignFormPage from "./GratitudeCampaignFormPage.vue";
import GratitudeCampaignsAdminPage from "./GratitudeCampaignsAdminPage.vue";
import GratitudeLettersAdminPage from "./GratitudeLettersAdminPage.vue";
import { GRATITUDE_LETTERS_TOUR } from "../../tours";
import { confirmDelete, mountAdmin } from "./testing";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "1", is_admin: false, permissions: ["gratitude.manage"] } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

// A page left mounted would refresh itself during the next tests.
enableAutoUnmount(afterEach);

const MANAGE = { admin: { permission: "gratitude.manage" } };
const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/gratitude/", component: GratitudeCampaignsAdminPage, meta: MANAGE },
  { path: "/admin/gratitude/new", component: GratitudeCampaignFormPage, meta: MANAGE },
  { path: "/admin/gratitude/:id(\\d+)/edit", component: GratitudeCampaignFormPage, meta: MANAGE },
  { path: "/admin/gratitude/:id(\\d+)/letters", component: GratitudeLettersAdminPage, meta: MANAGE },
];

const CAMPAIGN = {
  id: 3,
  name: "Lettres de gratitude 2027",
  emoji: "🎄",
  color: 0xbe2f30,
  intro: "Un mot gentil.",
  opens_at: "2027-12-01T00:00:00+00:00",
  closes_at: "2027-12-20T23:00:00+00:00",
  delivers_at: "2027-12-24T17:00:00+00:00",
  delivered_at: null,
  moderated: true,
  allow_anonymous: true,
  max_letters: null,
  status: "closed",
  counts: { pending: 2, approved: 1, rejected: 1 },
};
const ADA = { id: "111111111111111111", name: "Ada", avatar: "/a.webp" };
const BOB = { id: "222222222222222222", name: "Bob", avatar: "/b.webp" };
const CAROL = { id: "333333333333333333", name: "Carol", avatar: "/c.webp" };
const REF = { id: 3, name: CAMPAIGN.name, emoji: "🎄", color: CAMPAIGN.color, closes_at: CAMPAIGN.closes_at };
const LETTERS = [
  {
    id: 12,
    campaign: REF,
    giver: ADA,
    receiver: BOB,
    message: "Merci !",
    message_html: "<p>Merci pour les soirées !</p>",
    anonymous: true,
    status: "pending",
    created_at: "2027-12-05T21:30:00+00:00",
    reported: false,
  },
  {
    id: 13,
    campaign: REF,
    giver: BOB,
    receiver: CAROL,
    message: "Bravo",
    message_html: "<p>Bravo</p>",
    anonymous: false,
    status: "approved",
    created_at: "2027-12-06T10:00:00+00:00",
    reported: true,
  },
];

/** The API answering with these campaign and letters. */
function serve(campaign: object = CAMPAIGN, letters: object[] = LETTERS): void {
  apiGet.mockImplementation((path: string) => {
    if (path === "/gratitude/campaigns/") return Promise.resolve([campaign]);
    if (path === "/gratitude/campaigns/{campaignId}/") return Promise.resolve(campaign);
    return Promise.resolve({ items: letters, total: letters.length, page: 1, per_page: 50, pages: 1 });
  });
}

const button = (wrapper: VueWrapper, text: string) =>
  wrapper.findAll("button").find((each) => each.text().includes(text))!;

beforeEach(() => {
  serve();
  apiSend.mockResolvedValue({});
  takePendingFlashes();
});
afterEach(() => vi.resetAllMocks());

describe("the gratitude campaigns' list", () => {
  it("shows each campaign's moment, period and letters per status", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/");

    const row = wrapper.get("tbody tr").text().replace(/\s+/g, " ");
    expect(row).toContain("Lettres de gratitude 2027");
    expect(row).toContain("Écriture close");
    expect(row).toContain("1 décembre 2027 → 21 décembre 2027");
    expect(row).toContain("2 à valider · 1 validée · 1 refusée");
    expect(wrapper.get('[aria-label="Lettres de Lettres de gratitude 2027"]').attributes("href")).toBe("/admin/gratitude/3/letters");
  });

  it("counts an unmoderated campaign's letters without a pending count", async () => {
    serve({ ...CAMPAIGN, moderated: false, counts: { pending: 0, approved: 4, rejected: 0 } });
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/");

    const cell = wrapper.findAll("tbody td")[4]!.text();
    expect(cell).toBe("4 validées");
  });

  it("says when there is no campaign", async () => {
    apiGet.mockResolvedValue([]);
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/");

    expect(wrapper.text()).toContain("Aucune campagne.");
  });

  it("deletes a campaign after confirmation", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/");

    await confirmDelete(wrapper, CAMPAIGN.name);

    expect(apiSend).toHaveBeenCalledWith("delete", "/gratitude/campaigns/{campaignId}/", { campaignId: 3 });
    expect(wrapper.get("[aria-live=polite]").text()).toContain("Campagne supprimée.");
  });

  it("says why a campaign with letters cannot be deleted", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(409, "RESOURCE_IN_USE", "x"));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/");

    await confirmDelete(wrapper, CAMPAIGN.name);

    expect(wrapper.get("[aria-live=polite]").text()).toContain("Des lettres ont été écrites dans cette campagne");
  });
});

describe("the gratitude campaign form", () => {
  it("edits a campaign, dates shown and sent in Paris time", async () => {
    const { wrapper, router } = await mountAdmin(ROUTES, "/admin/gratitude/3/edit");
    expect((wrapper.get("#opens_at").element as HTMLInputElement).value).toBe("2027-12-01T01:00");
    expect((wrapper.get("#color").element as HTMLInputElement).value).toBe("#be2f30");

    await wrapper.get("#name").setValue("  Lettres 2027 ");
    await wrapper.get("#emoji").setValue(" ");
    await wrapper.get("#max_letters").setValue("3");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/gratitude/campaigns/{campaignId}/", { campaignId: 3 }, {
      name: "Lettres 2027",
      emoji: null,
      color: 0xbe2f30,
      intro: "Un mot gentil.",
      opens_at: "2027-12-01T01:00",
      closes_at: "2027-12-21T00:00",
      delivers_at: "2027-12-24T18:00",
      moderated: true,
      allow_anonymous: true,
      max_letters: 3,
    });
    expect(router.currentRoute.value.path).toBe("/admin/gratitude/");
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Campagne mise à jour." }]);
  });

  it("creates a campaign from the Valentine's Day model", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/new");
    const next = new Date().getFullYear() + 1;

    await button(wrapper, "Saint-Valentin").trigger("click");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/gratitude/campaigns/", {}, expect.objectContaining({
      name: `Saint-Valentin ${next}`,
      emoji: "💌",
      color: 0xe469bb,
      delivers_at: `${next}-02-14T08:00`,
      max_letters: 1,
      moderated: true,
    }));
  });

  it("stays on the form and says why the period was refused", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "closes_at" }));
    const { wrapper, router } = await mountAdmin(ROUTES, "/admin/gratitude/new");

    await button(wrapper, "Noël").trigger("click");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(router.currentRoute.value.path).toBe("/admin/gratitude/new");
    expect(wrapper.text()).toContain("L'écriture doit se terminer après son ouverture.");
  });

  it("locks the moderation of a delivered campaign", async () => {
    serve({ ...CAMPAIGN, status: "delivered", delivered_at: "2027-12-24T17:00:00+00:00" });
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/3/edit");

    const toggles = wrapper.findAll('input[type="checkbox"]');
    expect((toggles[0]!.element as HTMLInputElement).disabled).toBe(true);
    expect((toggles[1]!.element as HTMLInputElement).disabled).toBe(false);
    expect(wrapper.text()).not.toContain("Partir d'un modèle");
  });

  it("says when the campaign does not exist", async () => {
    apiGet.mockRejectedValue(new ApiError(404, "NOT_FOUND", "x"));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/99/edit");

    expect(wrapper.text()).toContain("Campagne introuvable");
    expect(wrapper.find("form").exists()).toBe(false);
  });
});

describe("the letters page's guided tour", () => {
  // The E2E stack holds no campaign (the letters journey makes its own).
  it("finds every element it points at, on a closed moderated campaign", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/3/letters");
    for (const step of GRATITUDE_LETTERS_TOUR.filter((step) => step.target)) {
      expect(wrapper.find(`[data-tour="${step.target}"]`).exists(), step.title).toBe(true);
    }
  });
});

describe("a gratitude campaign's letters", () => {
  it("lists the letters with their writers, named even when anonymous", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/3/letters");

    expect(wrapper.text()).toContain("Lettres : Lettres de gratitude 2027");
    expect(wrapper.text()).toContain("2 à valider");
    const [first, second] = wrapper.findAll("li.card");
    expect(first!.text()).toContain("Ada");
    expect(first!.text()).toContain("Anonyme");
    expect(first!.text()).toContain("À valider");
    expect(first!.html()).toContain("Merci pour les soirées !");
    expect(second!.text()).toContain("Signalée");
    // An approved letter can only be rejected, a pending one either way.
    expect(first!.findAll("button")).toHaveLength(2);
    expect(second!.findAll("button").map((each) => each.text())).toEqual(["Refuser"]);
  });

  it("asks the API for the status of the URL", async () => {
    await mountAdmin(ROUTES, "/admin/gratitude/3/letters?status=pending");

    expect(apiGet).toHaveBeenCalledWith(
      "/gratitude/campaigns/{campaignId}/letters/",
      { campaignId: 3 },
      { status: "pending", page: 1, per_page: 50 },
    );
  });

  it("reloads when another status tab is chosen", async () => {
    const { router } = await mountAdmin(ROUTES, "/admin/gratitude/3/letters");
    apiGet.mockClear();

    await router.replace({ query: { status: "rejected" } });
    await flushPromises();

    expect(apiGet).toHaveBeenCalledWith(
      "/gratitude/campaigns/{campaignId}/letters/",
      { campaignId: 3 },
      { status: "rejected", page: 1, per_page: 50 },
    );
  });

  it("approves a letter, then refreshes the campaign and the letters", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/3/letters");
    apiGet.mockClear();

    await wrapper.get('[aria-label="Valider la lettre pour Bob"]').trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/gratitude/letters/{letterId}/approve/", { letterId: 12 });
    expect(apiGet).toHaveBeenCalledWith("/gratitude/campaigns/{campaignId}/", { campaignId: 3 });
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Lettre pour Bob validée." }]);
  });

  it("rejects a letter", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/3/letters");

    await wrapper.get('[aria-label="Refuser la lettre pour Carol"]').trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/gratitude/letters/{letterId}/reject/", { letterId: 13 });
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Lettre pour Carol refusée." }]);
  });

  it("approves every pending letter at once", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/3/letters");

    await button(wrapper, "Valider les 2 en attente").trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/gratitude/campaigns/{campaignId}/approve-pending/", { campaignId: 3 });
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Lettres en attente validées." }]);
  });

  it("delivers after confirmation, warning of the letters still pending, and shows them all", async () => {
    const { wrapper, router } = await mountAdmin(ROUTES, "/admin/gratitude/3/letters?status=pending");

    await button(wrapper, "Distribuer maintenant").trigger("click");
    const dialog = wrapper.findAll("dialog").find((each) => each.text().includes("Distribuer les lettres maintenant"))!;
    expect(dialog.text()).toContain("Les 2 lettres encore à valider attendront");
    await dialog.findAll("button").find((each) => each.text() === "Distribuer")!.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/gratitude/campaigns/{campaignId}/deliver/", { campaignId: 3 });
    expect(router.currentRoute.value.query).toEqual({});
  });

  it("says in French why an action was refused", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(409, "CAMPAIGN_DELIVERED", "x"));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/3/letters");

    await wrapper.get('[aria-label="Valider la lettre pour Bob"]').trigger("click");
    await flushPromises();

    expect(wrapper.get("[role=alert]").text()).toBe("Les lettres sont distribuées : la validation ne peut plus changer.");
  });

  it("offers no moderation for a campaign without it, nor delivery while writing is open", async () => {
    serve({ ...CAMPAIGN, moderated: false, status: "open", counts: { pending: 0, approved: 2, rejected: 0 } });
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/3/letters");

    expect(wrapper.text()).toContain("Cette campagne ne demande pas de validation.");
    expect(wrapper.find('nav[aria-label="Lettres par statut"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label^="Valider la lettre"]').exists()).toBe(false);
    expect(wrapper.text()).not.toContain("Distribuer maintenant");
  });

  it("says when there is no letter", async () => {
    serve(CAMPAIGN, []);
    const { wrapper } = await mountAdmin(ROUTES, "/admin/gratitude/3/letters");

    expect(wrapper.text()).toContain("Aucune lettre.");
  });
});
