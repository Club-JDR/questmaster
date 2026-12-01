import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import KudosToasts from "./KudosToasts.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));

const kudos = (id: number, message: string | null) => ({
  id,
  giver: { id: String(id), name: `Membre ${id}`, avatar: "/a.webp" },
  receiver: { id: "1", name: "Lou", avatar: "/a.webp" },
  game: { id: 42, name: "La Nuit", slug: "la-nuit" } as { id: number; name: string; slug: string } | null,
  campaign: null as { id: number; name: string; emoji: string | null; color: number | null } | null,
  anonymous: false,
  message,
  message_html: message ? `<p>${message}</p>` : null,
  created_at: "2026-11-26T21:30:00+00:00",
  reported: false,
});

async function mountToasts(items: ReturnType<typeof kudos>[], total = items.length) {
  apiGet.mockResolvedValue({ items, total });
  const wrapper = mount(KudosToasts, {
    global: { stubs: { RouterLink: { props: ["to"], template: '<a :href="to"><slot /></a>' } } },
  });
  await flushPromises();
  return wrapper;
}

beforeEach(() => {
  apiGet.mockReset();
  apiSend.mockReset();
  apiSend.mockResolvedValue(undefined);
});

describe("KudosToasts", () => {
  it("shows three at most, then a link to the others", async () => {
    const wrapper = await mountToasts([kudos(1, "Merci !"), kudos(2, null), kudos(3, "Top"), kudos(4, null)], 5);

    expect(wrapper.findAll("li")).toHaveLength(3);
    expect(wrapper.text()).toContain("Message de Membre 1");
    expect(wrapper.text()).toContain("Membre 2 vous a laissé un pouce");
    expect(wrapper.get('a[href="/profil/?onglet=remerciements"]').text()).toContain("+2 autres");
  });

  it("dismisses one, recorded in the background", async () => {
    const wrapper = await mountToasts([kudos(1, "Merci !"), kudos(2, null)]);

    await wrapper.get('button[aria-label="Fermer le message de Membre 1"]').trigger("click");

    expect(apiSend).toHaveBeenCalledWith("post", "/kudos/{kudosId}/seen/", { kudosId: 1 });
    expect(wrapper.text()).not.toContain("Message de Membre 1");
  });

  it("dismisses them all at once", async () => {
    const wrapper = await mountToasts([kudos(1, "Merci !"), kudos(2, null)]);

    await wrapper.get("button.shadow").trigger("click");

    expect(apiSend).toHaveBeenCalledWith("post", "/users/me/kudos/seen/", {});
    expect(wrapper.find("section").exists()).toBe(false);
  });
});
