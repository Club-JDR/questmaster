import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import { takePendingFlashes } from "../../flash";
import DiscordMessageFormPage from "./DiscordMessageFormPage.vue";
import DiscordMessagesAdminPage from "./DiscordMessagesAdminPage.vue";
import { confirmDelete, mountAdmin } from "./testing";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "1", is_admin: false, permissions: ["discord.send"] } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const SEND = { permission: "discord.send" };
const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/discord/", component: DiscordMessagesAdminPage, meta: { admin: SEND } },
  { path: "/admin/discord/compose", component: DiscordMessageFormPage, meta: { admin: SEND } },
  { path: "/admin/discord/:id(\\d+)/edit", component: DiscordMessageFormPage, meta: { admin: SEND } },
];

// Discord ids beyond Number's safe integers: must reach the API unchanged.
const CHANNELS = [
  { label: "accueil", channel_id: "1200000000000000003", category: null },
  { label: "annonces", channel_id: "1200000000000000001", category: "Le club" },
  { label: "général", channel_id: "1200000000000000002", category: "Le club" },
];
const TEXT = {
  id: 7,
  discord_msg_id: "1300000000000000007",
  channel_id: CHANNELS[1]!.channel_id,
  channel_label: "annonces",
  content: "Bonne semaine !",
  embeds: [],
  buttons: [],
  // Naive UTC: 20:30 UTC is 21:30 in Paris.
  sent_at: "2026-11-20T20:30:00",
};
const EMBED = {
  ...TEXT,
  id: 8,
  channel_label: "général",
  content: null,
  embeds: [{ title: "Soirée jeux", description: "Vendredi", color: 0xff8000, footer: null, image_url: null }],
  buttons: [{ label: "S'inscrire", url: "https://questmaster.club-jdr.fr/" }],
};

let DIRECTORY: Record<string, unknown> = { channels: [], roles: [], read_at: null, refreshing: false };

beforeEach(() => {
  DIRECTORY = { channels: [], roles: [], read_at: null, refreshing: false };
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/discord/channels/") return CHANNELS;
    if (path === "/discord/directory/") return DIRECTORY;
    if (path === "/discord/messages/") return { items: [TEXT, EMBED], page: 1, pages: 1, total: 2, per_page: 25 };
    if (path === "/discord/messages/{messageId}/") return EMBED;
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockResolvedValue({});
});
afterEach(() => {
  vi.clearAllMocks();
  takePendingFlashes();
});

describe("the Discord messages", () => {
  it("lists the sent messages grouped by channel", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/discord/?q=soirée");
    expect(apiGet).toHaveBeenCalledWith("/discord/messages/", {}, { page: 1, per_page: 25, search: "soirée" });
    const captions = wrapper.findAll("caption").map((caption) => caption.text());
    expect(captions).toEqual(["annonces", "général"]);
    expect(wrapper.text()).toContain("2026-11-20 21:30");
    expect(wrapper.text()).toContain("Soirée jeux");
  });

  it("filters by what the messages hold and by channel, once the channels are known", async () => {
    await mountAdmin(ROUTES, "/admin/discord/?q=type:embed -type:boutons salon:général");
    const listed = apiGet.mock.calls.filter((call) => call[0] === "/discord/messages/");
    expect(listed).toEqual([
      [
        "/discord/messages/",
        {},
        { page: 1, per_page: 25, channel_id: CHANNELS[2]!.channel_id, with: ["embeds"], without: ["buttons"] },
      ],
    ]);
  });

  it("deletes a message after confirmation, and says when Discord refused", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/discord/");
    await confirmDelete(wrapper, "le message du 2026-11-20 21:30");
    expect(apiSend).toHaveBeenCalledWith("delete", "/discord/messages/{messageId}/", { messageId: 7 });
    expect(wrapper.text()).toContain("Message supprimé.");

    apiSend.mockRejectedValueOnce(new ApiError(502, "DISCORD_API_ERROR", "x"));
    await confirmDelete(wrapper, "le message du 2026-11-20 21:30");
    expect(wrapper.text()).toContain("La suppression a échoué");
  });

  it("offers the delegates' channels to the admins alone", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/discord/");
    expect(wrapper.findAll("button").some((each) => each.text().includes("Salons des personnes déléguées"))).toBe(false);
  });

  it("lets an admin tick the delegates' channels, by category", async () => {
    session.user = { id: "1", is_admin: true, permissions: [] };
    try {
      const listed = CHANNELS.map((channel, index) => ({ ...channel, delegates: index === 0 }));
      apiGet.mockImplementation(async (path: string) =>
        path === "/discord/channels/" ? listed : { items: [], page: 1, pages: 1, total: 0, per_page: 25 },
      );
      apiSend.mockResolvedValue(listed.map((channel) => ({ ...channel, delegates: true })));
      const { wrapper } = await mountAdmin(ROUTES, "/admin/discord/");
      await wrapper.findAll("button").find((each) => each.text().includes("Salons des personnes déléguées"))!.trigger("click");
      const dialog = wrapper.findAll("dialog").find((each) => each.text().includes("Salons des personnes déléguées"))!;
      expect(dialog.findAll("legend").map((legend) => legend.text())).toEqual(["Sans catégorie", "Le club"]);
      const boxes = dialog.findAll('input[type="checkbox"]');
      expect(boxes.map((box) => (box.element as HTMLInputElement).checked)).toEqual([true, false, false]);
      await boxes[2]!.setValue(true);
      await dialog.get("form").trigger("submit");
      await flushPromises();

      expect(apiSend).toHaveBeenCalledWith("put", "/discord/channels/delegates/", {}, {
        channel_ids: [CHANNELS[0]!.channel_id, CHANNELS[2]!.channel_id],
      });
      expect(wrapper.text()).toContain("Salons des personnes déléguées enregistrés.");
    } finally {
      session.user = { id: "1", is_admin: false, permissions: ["discord.send"] };
    }
  });
});

describe("the message form", () => {
  it("sends a message: empty embed blocks and button rows are left out", async () => {
    const { wrapper, router } = await mountAdmin(ROUTES, "/admin/discord/compose");
    expect(wrapper.findAll("fieldset")).toHaveLength(1);

    const select = wrapper.get("#channel");
    expect(select.findAll("optgroup").map((group) => group.attributes("label"))).toEqual(["Le club"]);
    expect(select.findAll("option").map((option) => option.text())).toEqual([
      "",
      "#accueil",
      "#annonces",
      "#général",
    ]);
    await select.setValue(CHANNELS[2]!.channel_id);
    await wrapper.get("#content").setValue(" Salut ");
    const add = wrapper.findAll("button").find((button) => button.text() === "Ajouter un bouton")!;
    await add.trigger("click");
    await add.trigger("click");
    const buttonInputs = wrapper.findAll('input[maxlength="80"]');
    await buttonInputs[0]!.setValue("Voir");
    await wrapper.findAll('input[type="url"]').at(-2)!.setValue("https://club-jdr.fr/");
    expect(wrapper.text()).toContain("Salut");
    await wrapper.get("#compose-form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/discord/messages/", {}, {
      channel_id: CHANNELS[2]!.channel_id,
      content: "Salut",
      embeds: [],
      buttons: [{ label: "Voir", url: "https://club-jdr.fr/" }],
    });
    expect(router.currentRoute.value.path).toBe("/admin/discord/");
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Message envoyé." }]);
  });

  it("edits a sent message, keeping its embed colour", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/discord/8/edit");
    expect((wrapper.get("#channel").element as HTMLSelectElement).value).toBe(CHANNELS[1]!.channel_id);
    expect((wrapper.get('input[type="color"]').element as HTMLInputElement).value).toBe("#ff8000");
    await wrapper.get("#compose-form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("put", "/discord/messages/{messageId}/", { messageId: 8 }, {
      channel_id: CHANNELS[1]!.channel_id,
      content: null,
      embeds: [{ title: "Soirée jeux", description: "Vendredi", color: 0xff8000, footer: null, image_url: null }],
      buttons: [{ label: "S'inscrire", url: "https://questmaster.club-jdr.fr/" }],
    });
  });

  it("words a message refused by the service or by Discord", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "content" }));
    apiSend.mockRejectedValueOnce(new ApiError(502, "DISCORD_API_ERROR", "x"));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/discord/compose");
    await wrapper.get("#channel").setValue(CHANNELS[1]!.channel_id);

    await wrapper.get("#compose-form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Un message doit avoir un contenu ou au moins un embed.");

    await wrapper.get("#compose-form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Discord a refusé le message");
  });
});

describe("the message form's channels", () => {
  it("keeps an edited message in its own channel, no longer listed", async () => {
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/discord/channels/") return CHANNELS;
      if (path === "/discord/directory/") return DIRECTORY;
      return { ...EMBED, channel_id: "1500000000000000009", channel_label: "partie-du-jeudi" };
    });
    const { wrapper } = await mountAdmin(ROUTES, "/admin/discord/8/edit");
    const select = wrapper.get("#channel");
    expect((select.element as HTMLSelectElement).value).toBe("1500000000000000009");
    expect(select.findAll("option")[1]!.text()).toBe("#partie-du-jeudi (salon actuel)");
  });

  it("reads the server's channels again, offering one created since", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/discord/compose");
    expect(wrapper.text()).toContain("n'ont pas encore été lus sur Discord : relisez-les.");
    const added = { label: "nouveau", channel_id: "1200000000000000004", category: null };
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/discord/channels/") return [...CHANNELS, added];
      return { channels: [], roles: [], read_at: "2026-12-28T10:00:00+00:00", refreshing: false };
    });
    const reread = wrapper.findAll("button").find((button) => button.text() === "Relire")!;
    await reread.trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/discord/directory/refresh/", {});
    expect(wrapper.get("#channel").findAll("option").map((option) => option.text())).toContain("#nouveau");
  });
});
