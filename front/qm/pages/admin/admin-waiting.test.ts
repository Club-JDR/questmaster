import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, reactive } from "vue";
import { createMemoryHistory, createRouter, RouterView } from "vue-router";

import { badgeCount, clearWaiting, refreshWaiting, visibleWaiting, WAITING_ITEMS, waiting } from "../../admin/waiting";
import AdminShell from "../../components/admin/AdminShell.vue";
import AdminIndexPage from "./AdminIndexPage.vue";

const apiGet = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "1", is_admin: true, permissions: [] as string[] },
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

enableAutoUnmount(afterEach);

const NONE = {
  todos_mine: null,
  todos_unassigned: null,
  decisions_to_vote: null,
  projects_to_answer: null,
  letters_to_moderate: null,
  discord_tasks_failed: null,
  infractions_recent: null,
};
const COUNTS = {
  todos_mine: 2,
  todos_unassigned: 1,
  decisions_to_vote: 1,
  projects_to_answer: 0,
  letters_to_moderate: 0,
  discord_tasks_failed: 0,
  infractions_recent: 3,
};

const Blank = defineComponent({ render: () => h("p", "liste") });
const Shell = defineComponent({ render: () => h(AdminShell, null, { default: () => h(RouterView) }) });

async function mountAt(url: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/admin/", component: AdminIndexPage, meta: { admin: "panel" } },
      { path: "/admin/vtts/", component: Blank, meta: { admin: { permission: "vtt.manage" } } },
    ],
  });
  await router.push(url);
  const wrapper = mount(Shell, { global: { plugins: [router] } });
  await flushPromises();
  return wrapper;
}

const groupButton = (wrapper: Awaited<ReturnType<typeof mountAt>>, label: string) =>
  wrapper.findAll("nav button").find((button) => button.text().includes(label))!;

beforeEach(() => {
  clearWaiting();
  session.user = { id: "1", is_admin: true, permissions: [] };
  apiGet.mockResolvedValue(COUNTS);
});
afterEach(() => vi.clearAllMocks());

describe("what waits for an admin", () => {
  it("adds up a section's counts, nothing when there is nothing", () => {
    expect(badgeCount(["todos_mine", "todos_unassigned"], COUNTS)).toBe(3);
    expect(badgeCount(["discord_tasks_failed"], COUNTS)).toBeNull();
    expect(badgeCount(["todos_mine"], null)).toBeNull();
    expect(badgeCount(undefined, COUNTS)).toBeNull();
  });

  it("keeps only the items the user may see", () => {
    expect(visibleWaiting(WAITING_ITEMS, { ...NONE, infractions_recent: 4 })).toEqual([
      expect.objectContaining({ key: "infractions_recent", count: 4 }),
    ]);
    expect(visibleWaiting(WAITING_ITEMS, null)).toEqual([]);
  });

  it("shares a load under way, and keeps the counts it had when a reload fails", async () => {
    await Promise.all([refreshWaiting(), refreshWaiting()]);
    expect(apiGet).toHaveBeenCalledTimes(1);
    expect(waiting.status).toBe("ready");

    apiGet.mockRejectedValueOnce(new Error("offline"));
    await refreshWaiting();
    expect(waiting.status).toBe("ready");
    expect(waiting.counts).toEqual(COUNTS);
  });
});

describe("the admin sidebar", () => {
  it("badges the sections with something to act on", async () => {
    const wrapper = await mountAt("/admin/vtts/");
    const link = (label: string) => wrapper.findAll("nav a").find((a) => a.text().includes(label))!;
    expect(link("À faire").text()).toContain("3 à traiter");
    expect(link("Décisions").text()).toContain("1 à traiter");
    expect(link("Projets").text()).not.toContain("à traiter");
    expect(link("Modération").text()).not.toContain("à traiter");
    expect(link("Lettres de gratitude").text()).not.toContain("à traiter");
  });

  it("opens, on small screens, the current tasks and the current page's group only", async () => {
    const wrapper = await mountAt("/admin/vtts/");
    const listOf = (label: string) => wrapper.get(`#${groupButton(wrapper, label).attributes("aria-controls")}`);

    expect(groupButton(wrapper, "Tâches courantes").attributes("aria-expanded")).toBe("true");
    expect(groupButton(wrapper, "Configuration").attributes("aria-expanded")).toBe("true");
    expect(groupButton(wrapper, "Membres").attributes("aria-expanded")).toBe("false");
    expect(listOf("Membres").classes()).toContain("max-lg:hidden");

    await groupButton(wrapper, "Membres").trigger("click");
    expect(groupButton(wrapper, "Membres").attributes("aria-expanded")).toBe("true");
    expect(listOf("Membres").classes()).not.toContain("max-lg:hidden");
  });

  it("badges the projects whose validation awaits the caller", async () => {
    apiGet.mockResolvedValue({ ...COUNTS, projects_to_answer: 2 });
    const wrapper = await mountAt("/admin/vtts/");
    const link = wrapper.findAll("nav a").find((a) => a.text().includes("Projets"))!;
    expect(link.text()).toContain("2 à traiter");
  });

  it("shows what waits in a closed group", async () => {
    apiGet.mockResolvedValue({ ...COUNTS, letters_to_moderate: 5 });
    const wrapper = await mountAt("/admin/vtts/");
    expect(groupButton(wrapper, "Membres").text()).toContain("5 à traiter");
    await groupButton(wrapper, "Tâches courantes").trigger("click");
    expect(groupButton(wrapper, "Tâches courantes").text()).toContain("4 à traiter");
  });
});

describe("the admin dashboard", () => {
  it("links each count to the list it counts", async () => {
    const wrapper = await mountAt("/admin/");
    const cards = wrapper.findAll("section[aria-labelledby=waiting-title] li a");
    expect(cards.map((card) => card.findAll("p").map((p) => p.text()).join(" "))).toEqual([
      "2 Tâches à moi",
      "1 Tâches à prendre",
      "1 Décisions à voter",
      "0 Projets à valider",
      "0 Lettres de gratitude à modérer",
      "0 Envois Discord en échec",
      "3 Infractions ces 7 derniers jours",
    ]);
    expect(cards[0]!.attributes("href")).toBe("/admin/todo/?q=%C3%A9tat:%C3%A0-moi");
    expect(cards[3]!.attributes("href")).toBe("/admin/projets/?q=%C3%A9tat:%C3%A0-valider");
    expect(cards[5]!.attributes("href")).toBe("/admin/discord/tasks/?status=failed");
    expect(wrapper.text()).not.toContain("Rien ne vous attend");
  });

  it("says when nothing waits, a mere figure aside", async () => {
    apiGet.mockResolvedValue({ ...NONE, discord_tasks_failed: 0, infractions_recent: 2 });
    session.user = { id: "2", is_admin: false, permissions: ["discord_task.manage", "moderation.manage"] };
    const wrapper = await mountAt("/admin/");
    expect(wrapper.text()).toContain("Rien ne vous attend pour l'instant.");
    expect(wrapper.findAll("section[aria-labelledby=waiting-title] li")).toHaveLength(2);
  });

  it("offers to try again when the counts cannot be loaded", async () => {
    apiGet.mockRejectedValue(new Error("offline"));
    const wrapper = await mountAt("/admin/");
    expect(wrapper.get("[role=alert]").text()).toContain("Impossible de savoir ce qui vous attend");

    apiGet.mockResolvedValue(COUNTS);
    await wrapper.get("[role=alert] button").trigger("click");
    await flushPromises();
    expect(wrapper.find("[role=alert]").exists()).toBe(false);
  });
});
