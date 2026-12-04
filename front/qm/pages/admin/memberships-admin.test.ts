import { flushPromises, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import MembershipsAdminPage from "./MembershipsAdminPage.vue";
import { mountAdmin } from "./testing";

const apiGet = vi.fn();
const apiSend = vi.fn();
const apiDownload = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "1", is_admin: false, permissions: ["membership.view", "membership.manage"] } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
  apiDownload: (...args: unknown[]) => apiDownload(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/memberships/", component: MembershipsAdminPage, meta: { admin: { permission: "membership.view" } } },
];
const TIER = {
  id: 1,
  season: 2027,
  label: "Adhésion",
  price_cents: 1500,
  description: null,
  description_html: null,
  rules_url: "https://discord.com/channels/1/2/3",
  site_text: "Les adhésions {saison} sont ouvertes : **{prix}**.",
  is_active: true,
  has_discord_role: false,
};
const MEMBERSHIP = {
  id: 3,
  season: 2027,
  status: "active",
  first_name: "Ada",
  last_name: "Lovelace",
  email: "ada@example.org",
  activated_at: "2027-01-04T18:12:00+00:00",
  expires_on: "2027-12-31",
  created_at: "2027-01-04T18:10:00+00:00",
  user: { id: "123456789012345678", name: "Ada", avatar: "/a.webp" },
  tier: TIER,
  payment_method: "helloasso",
};

describe("the memberships admin", () => {
  beforeEach(() => {
    apiGet.mockImplementation((path: string) =>
      Promise.resolve(
        path === "/membership-tiers/"
          ? [TIER]
          : { items: [MEMBERSHIP], total: 1, page: 1, per_page: 20, pages: 1, season: 2027 },
      ),
    );
    apiSend.mockResolvedValue(TIER);
  });
  afterEach(() => vi.resetAllMocks());

  it("lists the tiers and a season's members", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/?saison=2027&statut=active");

    expect(wrapper.text()).toContain("15,00");
    expect(wrapper.text()).toContain("En cours de création");
    expect(wrapper.text()).toContain("Lovelace");
    expect(apiGet).toHaveBeenCalledWith("/memberships/", {}, { season: 2027, page: 1, per_page: 25, status: "active" });
  });

  it("opens a season with a price typed in euros", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    await wrapper.get("#tier_season").setValue("2028");
    await wrapper.get("#tier_price").setValue("12,50");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/membership-tiers/", {}, { season: 2028, price_cents: 1250 });
    expect(wrapper.text()).toContain("Adhésions 2028 ouvertes.");
  });

  it("refuses a price that is not one, without calling the API", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    await wrapper.get("#tier_price").setValue("quinze");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("Indiquez un prix en euros");
  });

  it("closes a tier", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    await wrapper.findAll("button").find((button) => (button.attributes("aria-label") ?? "").startsWith("Fermer"))!.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/membership-tiers/{tierId}/", { tierId: 1 }, { is_active: false });
  });

  it("edits a tier's texts and rules link", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    await wrapper.findAll("button").find((button) => (button.attributes("aria-label") ?? "").startsWith("Modifier les textes"))!.trigger("click");
    await flushPromises();
    expect((wrapper.get("#tier_rules_url").element as HTMLInputElement).value).toBe("https://discord.com/channels/1/2/3");
    expect((wrapper.get("#tier_site_text").element as HTMLTextAreaElement).value).toBe(TIER.site_text);
    await wrapper.get("#tier_description").setValue("- Vote à l'AG");
    await wrapper.get("#tier_site_text").setValue("Adhérez pour {saison} : {prix}.");
    await wrapper.get("#tier_rules_url").setValue(" https://discord.com/channels/1/2/4 ");
    await (wrapper.get("#tier_description").element as HTMLTextAreaElement).form!.dispatchEvent(new Event("submit"));
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/membership-tiers/{tierId}/", { tierId: 1 }, {
      description: "- Vote à l'AG",
      site_text: "Adhérez pour {saison} : {prix}.",
      rules_url: "https://discord.com/channels/1/2/4",
    });
    expect(wrapper.find("#tier_description").exists()).toBe(false);
  });

  it("duplicates a campaign into the next season", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    await wrapper.findAll("button").find((button) => (button.attributes("aria-label") ?? "").startsWith("Dupliquer"))!.trigger("click");
    await flushPromises();
    expect((wrapper.get("#tier_price").element as HTMLInputElement).value).toBe("15,00");
    await (wrapper.get("#tier_price").element as HTMLInputElement).form!.dispatchEvent(new Event("submit"));
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/membership-tiers/", {}, expect.objectContaining({
      season: 2028,
      price_cents: 1500,
      label: "Adhésion",
      site_text: TIER.site_text,
      rules_url: "https://discord.com/channels/1/2/3",
    }));
  });

  it("exports the season as CSV, its status filter applied", async () => {
    apiDownload.mockResolvedValue({ blob: new Blob(["x"]), filename: "adherents-2027.csv" });
    vi.stubGlobal("URL", { ...URL, createObjectURL: vi.fn(() => "blob:x"), revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/?saison=2027&statut=active");

    await wrapper.findAll("button").find((button) => button.text().includes("Exporter en CSV"))!.trigger("click");
    await flushPromises();

    expect(apiDownload).toHaveBeenCalledWith("/memberships/export/", { season: 2027, status: "active" });
    expect(click).toHaveBeenCalled();
    click.mockRestore();
    vi.unstubAllGlobals();
  });

  it("previews a campaign as members see it, without paying", async () => {
    apiGet.mockImplementation((path: string) =>
      Promise.resolve(
        path === "/membership-tiers/"
          ? [{ ...TIER, description: "- Vote", description_html: "<ul><li>Vote à l'AG</li></ul>" }]
          : path === "/memberships/me/"
            ? { season: 2026, tier: null, membership: null, reasons: [], donation_max_cents: 100000 }
            : { items: [], total: 0, page: 1, per_page: 20, pages: 1, season: 2027 },
      ),
    );
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    await wrapper.findAll("button").find((button) => (button.attributes("aria-label") ?? "").startsWith("Aperçu"))!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Vote à l'AG");
    expect(wrapper.text()).toContain("Adhérent·es 2027");

    const form = () => (wrapper.get("#join-step-heading").element.closest("form") as HTMLFormElement);
    const next = async () => {
      form().dispatchEvent(new Event("submit"));
      await flushPromises();
    };
    await next();
    await next();
    await wrapper.get("#first_name").setValue("Ada");
    await next();
    await next();
    await next();

    expect(wrapper.text()).toContain("Rien n'a été envoyé");
    expect(apiSend).not.toHaveBeenCalled();
  });

  it("records a membership paid by cheque, with no Discord account", async () => {
    apiSend.mockResolvedValue(MEMBERSHIP);
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/?saison=2027");

    await wrapper.findAll("button").find((button) => button.text().includes("Ajouter un·e adhérent·e"))!.trigger("click");
    await flushPromises();
    await wrapper.get("#member_first_name").setValue("Ada");
    await wrapper.get("#member_last_name").setValue("Lovelace");
    await wrapper.get("#member_email").setValue("ada@example.org");
    await wrapper.get("#member_amount").setValue("20");
    await wrapper.get("#member_donation").setValue("5");
    await wrapper.get("#member_first_name").element.closest("form")!.dispatchEvent(new Event("submit"));
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/memberships/", {}, {
      season: 2027,
      user_id: null,
      first_name: "Ada",
      last_name: "Lovelace",
      email: "ada@example.org",
      amount_cents: 2000,
      donation_cents: 500,
      method: "cheque",
    });
    expect(wrapper.text()).toContain("Adhésion 2027 de Ada Lovelace enregistrée.");
  });

  it("says why a manual entry was refused", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "user_id" }));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/?saison=2027");

    await wrapper.findAll("button").find((button) => button.text().includes("Ajouter un·e adhérent·e"))!.trigger("click");
    await flushPromises();
    await wrapper.get("#member_amount").setValue("15");
    await wrapper.get("#member_first_name").element.closest("form")!.dispatchEvent(new Event("submit"));
    await flushPromises();

    expect(wrapper.text()).toContain("a déjà une adhésion cette saison");
  });

  it("corrects a member's email and cancels the membership", async () => {
    apiSend.mockResolvedValue(MEMBERSHIP);
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/?saison=2027");

    expect(wrapper.text()).toContain("HelloAsso");
    await wrapper.get(`[aria-label="Modifier l'adhésion de Ada Lovelace"]`).trigger("click");
    await flushPromises();
    await wrapper.get("#member_email").setValue("ada@new.org");
    await wrapper.get("#member_status").setValue("cancelled");
    await wrapper.get("#member_email").element.closest("form")!.dispatchEvent(new Event("submit"));
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/memberships/{membershipId}/", { membershipId: 3 }, {
      first_name: "Ada",
      last_name: "Lovelace",
      email: "ada@new.org",
      status: "cancelled",
    });
  });

  it("shows no tier actions to a viewer", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["membership.view"] };
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    expect(wrapper.find("#tier_price").exists()).toBe(false);
    expect(wrapper.findAll("button").some((button) => (button.attributes("aria-label") ?? "").startsWith("Fermer"))).toBe(false);
    expect(wrapper.text()).not.toContain("Ajouter un·e adhérent·e");
    expect(wrapper.find(`[aria-label^="Modifier l'adhésion"]`).exists()).toBe(false);
  });
});

describe("the memberships admin, its filters and failures", () => {
  const MANAGER = { id: "1", is_admin: false, permissions: ["membership.view", "membership.manage"] };
  const CLOSED = { ...TIER, id: 2, season: 2026, is_active: false, has_discord_role: true };

  /** The API answering with these tiers and memberships. */
  function serve(tiers: object[] = [TIER, CLOSED], items: object[] = [MEMBERSHIP]) {
    apiGet.mockImplementation((path: string) =>
      Promise.resolve(
        path === "/membership-tiers/"
          ? tiers
          : path === "/memberships/me/"
            ? Promise.reject(new ApiError(503, "SERVICE_UNAVAILABLE", "x"))
            : { items, total: items.length, page: 1, per_page: 25, pages: 1, season: 2027 },
      ),
    );
  }
  const status = (wrapper: VueWrapper) => wrapper.get("[aria-live=polite]").text();
  const byLabel = (wrapper: VueWrapper, start: string) =>
    wrapper.findAll("button").find((button) => (button.attributes("aria-label") ?? "").startsWith(start))!;

  beforeEach(() => {
    session.user = MANAGER;
    serve();
    apiSend.mockResolvedValue(TIER);
  });
  afterEach(() => vi.resetAllMocks());

  it("filters the members by season and status through the URL", async () => {
    const { wrapper, router } = await mountAdmin(ROUTES, "/admin/memberships/?saison=2027");

    await wrapper.get("#filter_status").setValue("pending");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ saison: "2027", statut: "pending" });
    expect(apiGet).toHaveBeenLastCalledWith("/memberships/", {}, { season: 2027, page: 1, per_page: 25, status: "pending" });

    await wrapper.get("#filter_season").setValue("2026");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ saison: "2026", statut: "pending" });

    await wrapper.get("#filter_status").setValue("");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ saison: "2026" });
  });

  it("reopens a closed season", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    expect(wrapper.text()).toContain("Fermée");
    await byLabel(wrapper, "Ouvrir les adhésions 2026").trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/membership-tiers/{tierId}/", { tierId: 2 }, { is_active: true });
    expect(status(wrapper)).toContain("Adhésions 2026 ouvertes.");
  });

  it("says in French why a tier was refused, by its field", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "label" }));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    await wrapper.get("#tier_price").setValue("15");
    await wrapper.get("#tier_price").element.closest("form")!.dispatchEvent(new Event("submit"));
    await flushPromises();

    expect(status(wrapper)).toContain("Cette saison a déjà cette formule, ou son nom est vide.");
  });

  it("says when closing a season or saving its text failed", async () => {
    apiSend.mockRejectedValue(new Error("offline"));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    await byLabel(wrapper, "Fermer les adhésions 2027").trigger("click");
    await flushPromises();
    expect(status(wrapper)).toContain("La formule n'a pas pu être modifiée.");

    await byLabel(wrapper, "Modifier les textes").trigger("click");
    await flushPromises();
    await (wrapper.get("#tier_description").element as HTMLTextAreaElement).form!.dispatchEvent(new Event("submit"));
    await flushPromises();
    expect(status(wrapper)).toContain("Le texte n'a pas pu être enregistré.");
    expect(wrapper.find("#tier_description").exists()).toBe(true);
  });

  it("closes the text editor without saving", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    await byLabel(wrapper, "Modifier les textes").trigger("click");
    await flushPromises();
    await wrapper.findAll("button").find((button) => button.text() === "Annuler")!.trigger("click");

    expect(wrapper.find("#tier_description").exists()).toBe(false);
    expect(apiSend).not.toHaveBeenCalled();
  });

  it("duplicates into the first season the name does not have yet, or not at all", async () => {
    serve([TIER, { ...TIER, id: 4, season: 2028 }]);
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    await byLabel(wrapper, "Dupliquer").trigger("click");
    await flushPromises();
    expect((wrapper.get("#tier_season").element as HTMLInputElement).value).toBe("2029");
    expect(wrapper.text()).toContain("Copie des adhésions 2027 : nom « Adhésion », texte du site, lien du règlement");

    await wrapper.findAll("button").find((button) => button.text() === "Ne pas copier")!.trigger("click");
    expect(wrapper.text()).not.toContain("Copie des adhésions");
    expect((wrapper.get("#tier_price").element as HTMLInputElement).value).toBe("");
  });

  it("says when the export or the preview could not be loaded", async () => {
    apiDownload.mockRejectedValue(new Error("offline"));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/?saison=2027");

    await wrapper.findAll("button").find((button) => button.text().includes("Exporter en CSV"))!.trigger("click");
    await flushPromises();
    expect(status(wrapper)).toContain("L'export n'a pas pu être téléchargé.");

    await byLabel(wrapper, "Aperçu").trigger("click");
    await flushPromises();
    expect(status(wrapper)).toContain("L'aperçu n'a pas pu être chargé.");
  });

  it("shows a dash for what a member does not have, and says when nothing is there", async () => {
    serve([], [{ ...MEMBERSHIP, user: null, activated_at: null, payment_method: null }]);
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/?saison=2027");

    expect(wrapper.text()).toContain("Aucune formule.");
    const cells = wrapper.findAll("tbody tr").at(-1)!.findAll("td").map((cell) => cell.text());
    expect(cells.slice(0, 7)).toEqual(["Lovelace", "Ada", "ada@example.org", "—", expect.any(String), "—", "—"]);
  });
});
