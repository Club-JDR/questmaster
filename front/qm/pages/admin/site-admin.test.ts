import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import { takePendingFlashes } from "../../flash";
import SiteContentFormPage from "./SiteContentFormPage.vue";
import SiteHomePage from "./SiteHomePage.vue";
import SitePagesAdminPage from "./SitePagesAdminPage.vue";
import SitePostsAdminPage from "./SitePostsAdminPage.vue";
import SiteRedirectsAdminPage from "./SiteRedirectsAdminPage.vue";
import { confirmDelete, mountAdmin } from "./testing";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "1", is_admin: false, permissions: ["site.edit", "site.publish"] } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));
vi.mock("@shared/config", () => ({
  frontConfig: () => ({ version: "2.0.0", siteUrl: "https://club-jdr.fr" }),
}));
// EasyMDE needs CodeMirror, which jsdom cannot run: a plain textarea stands in.
vi.mock("../../components/forms/MarkdownEditor.vue", () => ({
  default: defineComponent({
    props: { modelValue: { type: String, required: true }, labelId: String },
    emits: ["update:modelValue"],
    setup: (props, { emit }) => () =>
      h("textarea", {
        id: "body_md",
        value: props.modelValue,
        onInput: (event: Event) => emit("update:modelValue", (event.target as HTMLTextAreaElement).value),
      }),
  }),
}));

const SITE = { permission: "site.edit" };
const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/site/home/", component: SiteHomePage, meta: { admin: SITE } },
  { path: "/admin/site/pages/", component: SitePagesAdminPage, meta: { admin: SITE } },
  { path: "/admin/site/pages/new", component: SiteContentFormPage, meta: { admin: SITE } },
  { path: "/admin/site/pages/:id(\\d+)/edit", component: SiteContentFormPage, meta: { admin: SITE } },
  { path: "/admin/site/posts/", component: SitePostsAdminPage, meta: { admin: SITE } },
  { path: "/admin/site/posts/new", component: SiteContentFormPage, meta: { admin: SITE } },
  { path: "/admin/site/posts/:id(\\d+)/edit", component: SiteContentFormPage, meta: { admin: SITE } },
  { path: "/admin/site/redirects/", component: SiteRedirectsAdminPage, meta: { admin: SITE } },
];

const PARENT = {
  id: 1,
  slug: "jeux",
  parent_id: null,
  title: "Jeux",
  body_md: "",
  status: "published",
  position: 1,
  show_in_menu: true,
  menu_label: null,
  seo_score: 85,
  updated_at: "2026-11-20T20:30:00+00:00",
  updated_by: { id: "9", name: "Notsag", avatar: "/n.webp" },
  has_children: true,
  path: "/jeux/",
};
const CHILD = {
  ...PARENT,
  id: 2,
  slug: "dnd",
  parent_id: 1,
  title: "D&D",
  status: "draft",
  show_in_menu: false,
  seo_score: 40,
  has_children: false,
  path: "/jeux/dnd/",
  preview_url: "https://club-jdr.fr/apercu/t/",
  public_url: null,
};
const POST = {
  id: 3,
  slug: "rentree",
  title: "La rentrée",
  excerpt: "On reprend.",
  body_md: "## Bonjour",
  status: "published",
  published_at: "2026-09-01T07:00:00+00:00",
  cover_media_id: null,
  author: { id: "9", name: "Notsag", avatar: "/n.webp" },
  updated_by: null,
  seo_score: null,
  path: "/actualites/rentree/",
  preview_url: "https://club-jdr.fr/apercu/p/",
  public_url: "https://club-jdr.fr/actualites/rentree/",
};

const HOME = {
  hero_label: "hero_label",
  hero_title: "hero_title",
  club_title: "club_title",
  pillar_1_title: "pillar_1_title",
  pillar_2_title: "pillar_2_title",
  pillar_3_title: "pillar_3_title",
  questmaster_title: "questmaster_title",
  association_title: "association_title",
  hero_text: "hero_text",
  club_text: "club_text",
  pillar_1_text: "pillar_1_text",
  pillar_2_text: "pillar_2_text",
  pillar_3_text: "pillar_3_text",
  questmaster_text: "questmaster_text",
  signup_note: "signup_note",
  association_text: "association_text",
  donation_url: null,
};

beforeEach(() => {
  session.user = { id: "1", is_admin: false, permissions: ["site.edit", "site.publish"] };
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/site/home/") return HOME;
    if (path === "/site/pages/") return { items: [PARENT, CHILD], page: 1, pages: 1, total: 2, per_page: 25 };
    if (path === "/site/pages/parent-choices/") return [PARENT];
    if (path === "/site/pages/{pageId}/") return CHILD;
    if (path === "/site/posts/") return { items: [POST], page: 1, pages: 1, total: 1, per_page: 25 };
    if (path === "/site/posts/{postId}/") return POST;
    if (path === "/site/redirects/")
      return {
        items: [{ id: 4, source_path: "/old/", target_url: "/new/", status_code: 301, hits: 12, last_hit_at: "2026-11-20T09:00:00", created_at: "2026-11-01T09:00:00" }],
        page: 1,
        pages: 1,
        total: 1,
        per_page: 25,
      };
    if (path === "/media/images/") return [];
    if (path === "/site/seo-check/") return { slug: [], seo_title: [], focus_keyphrase: [] };
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockImplementation(async (method: string, _path: string, _params: unknown, body: Record<string, unknown>) =>
    method === "delete" ? undefined : { ...CHILD, ...body, id: 2 },
  );
});
afterEach(() => {
  vi.clearAllMocks();
  takePendingFlashes();
});

describe("the site pages", () => {
  it("lists parents and sub-pages; a page with sub-pages cannot be deleted", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/pages/");
    const rows = wrapper.findAll("tbody tr");
    expect(rows[1]!.text()).toContain("Sous-page");
    expect(rows[0]!.text()).toContain("1 · Jeux");
    expect(rows[0]!.text()).toContain("85 sur 100, bon");
    expect(rows[0]!.find('[aria-label="Supprimer Jeux"]').exists()).toBe(false);
    expect(rows[1]!.find('[aria-label="Supprimer D&D"]').exists()).toBe(true);
  });

  it("hides deletion without the publish right", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["site.edit"] };
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/pages/");
    expect(wrapper.find('[aria-label="Supprimer D&D"]').exists()).toBe(false);
  });

  it("saves a page with its live SEO score, and stays on the form", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/pages/2/edit");
    expect(wrapper.text()).toContain("club-jdr.fr/jeux/");
    await wrapper.get("#focus_keyphrase").setValue("dnd");
    await wrapper.get("#content-form").trigger("submit");
    await flushPromises();
    const body = apiSend.mock.calls[0]![3] as Record<string, unknown>;
    expect(apiSend.mock.calls[0]!.slice(0, 3)).toEqual(["put", "/site/pages/{pageId}/", { pageId: 2 }]);
    expect(body).toMatchObject({ title: "D&D", parent_id: 1, focus_keyphrase: "dnd", status: "draft" });
    expect(typeof body.seo_score).toBe("number");
    expect(wrapper.text()).toContain("Page enregistrée.");
  });

  it("compares the keyphrase with the other contents a moment after the typing stops", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/pages/2/edit");
    apiGet.mockClear();
    vi.useFakeTimers();
    try {
      await wrapper.get("#focus_keyphrase").setValue("rentrée");
      const other = { kind: "post", id: 3, title: "La rentrée", path: "/actualites/rentree/" };
      apiGet.mockResolvedValueOnce({ slug: [], seo_title: [], focus_keyphrase: [other] });
      await vi.advanceTimersByTimeAsync(600);
    } finally {
      vi.useRealTimers();
    }
    await flushPromises();
    const [path, , query] = apiGet.mock.calls.at(-1)!;
    expect(path).toBe("/site/seo-check/");
    expect(query).toMatchObject({ kind: "page", id: 2, parent_id: 1, title: "D&D", focus_keyphrase: "rentrée" });
    expect(wrapper.text()).toContain("Expression clé déjà visée par « La rentrée » (/actualites/rentree/)");
  });

  it("warns when the API kept the status asked for (no publish right)", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/pages/2/edit");
    await wrapper.get("#status").setValue("published");
    // The rights changed meanwhile: the API saved the page but kept it a draft.
    apiSend.mockResolvedValueOnce({ ...CHILD, status: "draft" });
    await wrapper.get("#content-form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Seul·e un·e éditeur·rice autorisé·e peut changer le statut de publication.");

    session.user = { id: "1", is_admin: false, permissions: ["site.edit"] };
    const editor = await mountAdmin(ROUTES, "/admin/site/pages/2/edit");
    expect(editor.wrapper.get("#status").attributes("disabled")).toBeDefined();
  });

  it("locks a published page for an editor who may not publish", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["site.edit"] };
    apiGet.mockImplementation(async (path: string) =>
      path === "/site/pages/{pageId}/" ? { ...CHILD, status: "published" } : path === "/media/images/" ? [] : [PARENT],
    );
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/pages/2/edit");
    expect(wrapper.text()).toContain("Ce contenu est en ligne");
    expect(wrapper.get('#content-form button[type="submit"]').attributes("disabled")).toBeDefined();
  });

  it("words a refusal to change content online", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(403, "PUBLISH_REQUIRED", "x", { permission: "site.publish" }));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/pages/2/edit");
    await wrapper.get("#content-form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("seul·e une personne pouvant publier le contenu du site peut le modifier");
  });

  it("creates a page and opens its form, wording a taken slug", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "SLUG_TAKEN", "x", { field: "slug" }));
    const { wrapper, router } = await mountAdmin(ROUTES, "/admin/site/pages/new");
    await wrapper.get("#title").setValue("Nous rejoindre");
    await wrapper.get("#content-form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Ce slug est déjà utilisé par un autre contenu.");

    await wrapper.get("#content-form").trigger("submit");
    await flushPromises();
    expect(router.currentRoute.value.path).toBe("/admin/site/pages/2/edit");
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Page créée." }]);
  });
});

describe("the site articles", () => {
  it("lists them with their author and publication date (Paris time)", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/posts/");
    const row = wrapper.get("tbody tr");
    expect(row.text()).toContain("2026-09-01 09:00");
    expect(row.text()).toContain("Notsag");
    expect(row.text()).toContain("pas encore analysé");
  });

  it("edits an article, its date typed in Paris time", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/posts/3/edit");
    expect((wrapper.get("#published_at").element as HTMLInputElement).value).toBe("2026-09-01T09:00");
    expect(wrapper.text()).toContain("club-jdr.fr/actualites/rentree/");
    expect(wrapper.get('a[href="https://club-jdr.fr/actualites/rentree/"]').text()).toContain("Voir en ligne");
    await wrapper.get("#content-form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "put",
      "/site/posts/{postId}/",
      { postId: 3 },
      expect.objectContaining({ excerpt: "On reprend.", published_at: "2026-09-01T09:00", cover_media_id: null }),
    );
  });
});

describe("the redirections", () => {
  it("creates one, wording an address already redirected, and deletes one", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "TAKEN", "x", { field: "source_path" }));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/redirects/");
    expect(wrapper.get("tbody tr").text()).toContain("2026-11-01 10:00");
    expect(wrapper.get("tbody tr").text()).toContain("12 fois");
    expect(wrapper.get("tbody tr").text()).toContain("dernière : 2026-11-20 10:00");
    await wrapper.get("#source_path").setValue("/2023/old/");
    await wrapper.get("#target_url").setValue("/new/");
    await wrapper.get("#redirect-form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Une redirection existe déjà pour cette adresse.");

    await wrapper.get("#redirect-form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenLastCalledWith("post", "/site/redirects/", {}, {
      source_path: "/2023/old/",
      target_url: "/new/",
      status_code: 301,
    });
    expect(wrapper.text()).toContain("Redirection créée.");

    await confirmDelete(wrapper, "la redirection de /old/");
    expect(apiSend).toHaveBeenLastCalledWith("delete", "/site/redirects/{redirectId}/", { redirectId: 4 });
  });

  it("only lists them without the publish right", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["site.edit"] };
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/redirects/");
    expect(wrapper.get("tbody tr").text()).toContain("/old/");
    expect(wrapper.find("#redirect-form").exists()).toBe(false);
    expect(wrapper.find('[aria-label="Supprimer la redirection de /old/"]').exists()).toBe(false);
    expect(wrapper.text()).toContain("réservé aux personnes ayant le droit « Publier le contenu du site »");
  });
});

describe("the home page's texts", () => {
  it("saves them and shows what is stored", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/home/");
    apiSend.mockResolvedValueOnce({ ...HOME, hero_title: "Jouez *ensemble*", club_text: "Défaut" });

    await wrapper.get("#hero_title").setValue("Jouez *ensemble*");
    await wrapper.get("#club_text").setValue("");
    await wrapper.get("#home-form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/site/home/", {}, {
      ...HOME,
      hero_title: "Jouez *ensemble*",
      club_text: "",
    });
    expect(wrapper.text()).toContain("Page d'accueil mise à jour.");
    expect((wrapper.get("#club_text").element as HTMLTextAreaElement).value).toBe("Défaut");
  });

  it("previews what is typed in a new tab, nothing saved", async () => {
    const tab = { opener: window, location: { replace: vi.fn() }, close: vi.fn() };
    const open = vi.spyOn(window, "open").mockReturnValue(tab as unknown as Window);
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/home/");
    const button = wrapper.findAll("#home-form button").find((each) => each.text().startsWith("Aperçu"))!;
    await wrapper.get("#hero_title").setValue("Jouez");

    apiSend.mockResolvedValueOnce({ preview_url: "https://club-jdr.fr/apercu/accueil/t/" });
    await button.trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/site/home/preview/", {}, { ...HOME, hero_title: "Jouez" });
    expect(tab.opener).toBeNull();
    expect(tab.location.replace).toHaveBeenCalledWith("https://club-jdr.fr/apercu/accueil/t/");

    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "hero_title" }));
    await button.trigger("click");
    await flushPromises();
    expect(tab.close).toHaveBeenCalled();
    expect(wrapper.text()).toContain("« Titre » est trop long");

    open.mockReturnValue(null);
    apiSend.mockResolvedValueOnce({ preview_url: "https://club-jdr.fr/apercu/accueil/t/" });
    await button.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Le navigateur a bloqué l'aperçu");
  });

  it("words a refused field, what was typed kept", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/home/");
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "donation_url" }));

    await wrapper.get("#donation_url").setValue("http://exemple.fr");
    await wrapper.get("#home-form").trigger("submit");
    await flushPromises();

    expect(wrapper.text()).toContain("Le lien de don doit être une adresse complète");
    expect((wrapper.get("#donation_url").element as HTMLInputElement).value).toBe("http://exemple.fr");
  });

  it("is read-only without the publish right", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["site.edit"] };
    const { wrapper } = await mountAdmin(ROUTES, "/admin/site/home/");
    expect(wrapper.get("#hero_text").attributes("readonly")).toBeDefined();
    expect(wrapper.find("#home-form button[type=submit]").exists()).toBe(false);
    expect(wrapper.text()).toContain("réservé aux personnes ayant le droit « Publier le contenu du site »");
  });
});
