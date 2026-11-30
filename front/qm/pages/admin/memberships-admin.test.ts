import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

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

  it("edits a tier's text and rules link", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    await wrapper.findAll("button").find((button) => (button.attributes("aria-label") ?? "").startsWith("Modifier le texte"))!.trigger("click");
    await flushPromises();
    expect((wrapper.get("#tier_rules_url").element as HTMLInputElement).value).toBe("https://discord.com/channels/1/2/3");
    await wrapper.get("#tier_description").setValue("- Vote à l'AG");
    await wrapper.get("#tier_rules_url").setValue(" https://discord.com/channels/1/2/4 ");
    await (wrapper.get("#tier_description").element as HTMLTextAreaElement).form!.dispatchEvent(new Event("submit"));
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/membership-tiers/{tierId}/", { tierId: 1 }, {
      description: "- Vote à l'AG",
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

    it("shows no tier actions to a viewer", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["membership.view"] };
    const { wrapper } = await mountAdmin(ROUTES, "/admin/memberships/");

    expect(wrapper.find("#tier_price").exists()).toBe(false);
    expect(wrapper.findAll("button").some((button) => (button.attributes("aria-label") ?? "").startsWith("Fermer"))).toBe(false);
  });
});
