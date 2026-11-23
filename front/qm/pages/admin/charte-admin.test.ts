import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import built from "../../../../assets/public/brand/tokens.json";
import type { DesignTokens } from "../../admin/brand";
import CharteAdminPage from "./CharteAdminPage.vue";
import { mountAdmin } from "./testing";

const session = reactive({
  status: "authenticated" as const,
  user: { id: "1", is_admin: false, permissions: ["site.edit"] } as Record<string, unknown>,
});
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/charte/", component: CharteAdminPage, meta: { admin: { permission: "site.edit" } } },
];

// The real resolved tokens (what the build copies to /static/dist/brand/tokens.json).
const TOKENS = built as unknown as DesignTokens;

const fetchMock = vi.fn();
beforeEach(() => {
  fetchMock.mockResolvedValue(new Response(JSON.stringify(TOKENS), { status: 200 }));
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

describe("the charte", () => {
  it("renders every token of the build", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/charte/");
    expect(fetchMock).toHaveBeenCalledWith("/static/dist/brand/tokens.json", { credentials: "omit" });
    const text = wrapper.text();
    for (const color of [...TOKENS.brand, ...TOKENS.semantic]) {
      expect(text).toContain(color.name);
      expect(text).toContain(color.hex);
    }
    for (const font of TOKENS.font) expect(text).toContain(font.name);
    for (const theme of TOKENS.themes) expect(text).toContain(`Thème ${theme.name.toLowerCase()}`);
    expect(wrapper.findAll("#contrastes tbody tr")).toHaveLength(
      TOKENS.contrast.required.length + TOKENS.contrast.forbidden.length,
    );
    // Frosted themes get their glass sample and contrast table.
    expect(wrapper.find("#surfaces").exists()).toBe(TOKENS.themes.some((theme) => theme.frost));
  });

  it("says when the assets have not been built", async () => {
    fetchMock.mockResolvedValueOnce(new Response("", { status: 404 }));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/charte/");
    expect(wrapper.get("[role=alert]").text()).toContain("npm run build");
  });

  it("is for site editors", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["media.upload"] };
    const { wrapper } = await mountAdmin(ROUTES, "/admin/charte/");
    expect(wrapper.get("[role=alert]").text()).toContain("n'est pas ouverte à votre compte");
    expect(fetchMock).not.toHaveBeenCalled();
    session.user = { id: "1", is_admin: false, permissions: ["site.edit"] };
  });
});
