import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

import { ApiError } from "@shared/api/client";

import SystemPage from "./SystemPage.vue";

const apiGet = vi.fn();
const apiPost = vi.fn();
const session = reactive({
  status: "anonymous" as "anonymous" | "authenticated",
  user: null as { is_gm: boolean } | null,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiPost: (...args: unknown[]) => apiPost(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  loginUrl: (next: string) => `/login/?next=${next}`,
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const user = (name: string) => ({ id: name, name, avatar: "/a.webp" });
let mine = { player: false, gm: false };

function respond({ systemStatus = 200 } = {}) {
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/systems/{id}/") {
      if (systemStatus !== 200) throw new ApiError(systemStatus, "NOT_FOUND", "nope");
      return {
        id: 3,
        name: "L'Appel de Cthulhu",
        icon: null,
        description: "**Enquêtes**",
        description_html: "<p><strong>Enquêtes</strong></p>",
        reference_url: null,
      };
    }
    if (path === "/systems/{id}/matchmaking/") {
      return {
        gm_history: [user("Notsag")],
        gms_interested: [],
        players_interested: mine.player ? [user("Alice")] : [],
        my_interests: { ...mine },
      };
    }
    throw new Error(`unexpected ${path}`);
  });
}

async function mountAt(url: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/systemes/:id(\\d+)/", component: SystemPage }],
  });
  await router.push(url);
  const wrapper = mount(SystemPage, { global: { plugins: [router] } });
  await flushPromises();
  return wrapper;
}

beforeEach(() => {
  apiGet.mockReset();
  apiPost.mockReset();
  mine = { player: false, gm: false };
  session.status = "anonymous";
  session.user = null;
  respond();
});

describe("SystemPage", () => {
  it("shows the system, its rendered description and the matchmaking lists", async () => {
    const wrapper = await mountAt("/systemes/3/");
    expect(wrapper.get("h1").text()).toBe("L'Appel de Cthulhu");
    expect(wrapper.get(".prose strong").text()).toBe("Enquêtes");
    expect(wrapper.text()).toContain("Notsag");
    expect(wrapper.text()).toContain("Personne pour l'instant.");
    expect(wrapper.get('a[href="/annonces/?system=3"]').text()).toContain("Voir les annonces");
    expect(document.title).toBe("QuestMaster - L'Appel de Cthulhu");
    expect(apiGet).toHaveBeenCalledWith("/systems/{id}/", { id: 3 });
  });

  it("invites anonymous visitors to log in instead of the toggles", async () => {
    const wrapper = await mountAt("/systemes/3/");
    expect(wrapper.find("button").exists()).toBe(false);
    expect(wrapper.get('a[href^="/login/"]').text()).toBe("Connectez-vous");
  });

  it("toggles a member's interest and refreshes the lists", async () => {
    session.status = "authenticated";
    session.user = { is_gm: false };
    apiPost.mockImplementation(async () => {
      mine.player = true;
      return { added: true };
    });
    const wrapper = await mountAt("/systemes/3/");

    const buttons = wrapper.findAll("button");
    expect(buttons).toHaveLength(1); // no GM toggle for a player
    expect(buttons[0]!.attributes("aria-pressed")).toBe("false");
    await buttons[0]!.trigger("click");
    await flushPromises();

    expect(apiPost).toHaveBeenCalledWith("/systems/{id}/interests/", { id: 3 }, { role: "player" });
    expect(wrapper.get("button").attributes("aria-pressed")).toBe("true");
    expect(wrapper.get("button").text()).toBe("Intéressé·e pour jouer");
    expect(wrapper.get('[role="status"]').text()).toBe("Intérêt enregistré.");
    expect(wrapper.text()).toContain("Alice");
  });

  it("sends a double-clicked toggle once", async () => {
    session.status = "authenticated";
    session.user = { is_gm: false };
    apiPost.mockResolvedValue({ added: true });
    const wrapper = await mountAt("/systemes/3/");

    // Both clicks land before the disabled state is rendered.
    const button = wrapper.get("button").element as HTMLButtonElement;
    button.click();
    button.click();
    await flushPromises();

    expect(apiPost).toHaveBeenCalledOnce();
  });

  it("offers GMs the GM toggle too", async () => {
    session.status = "authenticated";
    session.user = { is_gm: true };
    const wrapper = await mountAt("/systemes/3/");
    expect(wrapper.findAll("button").map((b) => b.text())).toEqual([
      "Je veux jouer à ce système",
      "Je veux faire tourner ce système",
    ]);
  });

  it("reports an unknown system", async () => {
    respond({ systemStatus: 404 });
    const wrapper = await mountAt("/systemes/999/");
    expect(wrapper.findAll("h1").map((h1) => h1.text())).toEqual(["Système introuvable"]);
    expect(wrapper.get('a[href="/systemes/"]').text()).toContain("Voir les systèmes");
  });
});
