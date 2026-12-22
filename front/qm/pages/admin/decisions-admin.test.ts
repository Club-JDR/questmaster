import { flushPromises } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import type { Schemas } from "@shared/api/client";

import DecisionsAdminPage from "./DecisionsAdminPage.vue";
import { mountAdmin } from "./testing";

const apiGet = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "111111111111111111", is_admin: true, permissions: [] } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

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
  closes_early: true,
  outcome: null,
  votes: [],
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

async function mountPage(items: Decision[], query = "") {
  apiGet.mockResolvedValue({ items, total: items.length, page: 1, per_page: 25, pages: 1 });
  const { wrapper, router } = await mountAdmin(ROUTES, `/admin/decisions/${query}`);
  return { cards: wrapper.findAll("article"), wrapper, router };
}

beforeEach(() => apiGet.mockReset());

describe("the admins' decisions", () => {
  it("shows an open vote, its end and its links", async () => {
    const { cards } = await mountPage([OPEN]);
    expect(cards[0]!.text()).toContain("En cours");
    expect(cards[0]!.text()).toContain("Fin du vote : 4 décembre 2027");
    expect(cards[0]!.text()).toContain("dès que tous les admins ont voté");
    expect(cards[0]!.text()).toContain("Majorité simple");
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
});
