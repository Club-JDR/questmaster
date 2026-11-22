import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import { takePendingFlashes } from "../../flash";
import MediaAdminPage from "./MediaAdminPage.vue";
import MediaFormPage from "./MediaFormPage.vue";
import { mountAdmin } from "./testing";

const apiGet = vi.fn();
const apiSend = vi.fn();
const apiUpload = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "1", is_admin: false, permissions: ["media.upload"] } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
  apiUpload: (...args: unknown[]) => apiUpload(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const MEDIA = { permission: "media.upload" };
const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/media/", component: MediaAdminPage, meta: { admin: MEDIA } },
  { path: "/admin/media/:id(\\d+)/edit", component: MediaFormPage, meta: { admin: MEDIA } },
];

const IMAGE = {
  id: 42,
  uuid: "u",
  original_name: "dnd.png",
  path: "2026/11/u.webp",
  mime: "image/webp",
  kind: "image",
  size: 20480,
  width: 1280,
  height: 720,
  alt_text: "Dé à vingt faces",
  is_decorative: false,
  created_at: "2026-11-20T20:30:00",
  url: "https://m/u.webp",
  srcset: "https://m/u-320.webp 320w",
};
const PDF = { ...IMAGE, id: 43, original_name: "statuts.pdf", kind: "document", alt_text: null, srcset: null };

beforeEach(() => {
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/media/") return { items: [IMAGE, PDF], page: 1, pages: 1, total: 2, per_page: 25, max_upload_bytes: 20 * 1024 * 1024 };
    if (path === "/media/{mediaId}/") return { ...IMAGE, references: 0, uploaded_by: { id: "9", name: "Notsag", avatar: "/n.webp" } };
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockResolvedValue(IMAGE);
  apiUpload.mockResolvedValue(IMAGE);
});
afterEach(() => {
  vi.clearAllMocks();
  takePendingFlashes();
});

describe("the media library", () => {
  it("shows images and documents, and the upload limit", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/media/?q=dnd");
    expect(apiGet).toHaveBeenCalledWith("/media/", {}, { page: 1, per_page: 25, search: "dnd" });
    expect(wrapper.text()).toContain("20 Mo maximum.");
    expect(wrapper.findAll("main li, ul.grid > li")).toHaveLength(2);
    expect(wrapper.text()).toContain("Document PDF");
  });

  it("uploads a file and opens it, wording a refusal", async () => {
    apiUpload.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "alt_text" }));
    const { wrapper, router } = await mountAdmin(ROUTES, "/admin/media/");
    const input = wrapper.get("#file").element as HTMLInputElement;
    const file = new File(["png"], "dnd.png", { type: "image/png" });
    Object.defineProperty(input, "files", { value: [file] });

    await wrapper.get("#upload-form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Décrivez l'image (texte alternatif)");

    await wrapper.get("#alt_text").setValue("Un dé");
    await wrapper.get("#upload-form").trigger("submit");
    await flushPromises();
    const form = apiUpload.mock.calls[1]![0] as FormData;
    expect(form.get("file")).toBe(file);
    expect(form.get("alt_text")).toBe("Un dé");
    expect(form.get("is_decorative")).toBe("false");
    expect(router.currentRoute.value.path).toBe("/admin/media/42/edit");
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Fichier ajouté à la médiathèque." }]);
  });
});

describe("a media", () => {
  it("shows its address and uploader, and saves its description", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/media/42/edit");
    expect(wrapper.text()).toContain("![Dé à vingt faces](https://m/u.webp)");
    expect(wrapper.text()).toContain("2026-11-20 21:30 par Notsag");
    expect(wrapper.text()).toContain("20.0 Ko");

    await wrapper.get("#alt_text").setValue(" Un d20 ");
    await wrapper.get("#description-form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("patch", "/media/{mediaId}/", { mediaId: 42 }, { alt_text: "Un d20", is_decorative: false });
    expect(wrapper.text()).toContain("Description enregistrée.");
  });

  it("refuses to delete a used media, then deletes it once free", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(409, "RESOURCE_IN_USE", "x"));
    const { wrapper, router } = await mountAdmin(ROUTES, "/admin/media/42/edit");
    const remove = () => wrapper.findAll("button").find((button) => button.text().includes("Supprimer le fichier"))!;
    const confirm = () => wrapper.get("dialog").findAll("button").find((button) => button.text() === "Supprimer")!;

    await remove().trigger("click");
    await confirm().trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Ce média est utilisé (page, actualité, système ou VTT)");

    await remove().trigger("click");
    await confirm().trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.path).toBe("/admin/media/");
  });
});
