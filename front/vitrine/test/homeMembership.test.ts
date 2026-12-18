import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { computed, defineComponent, h, ref, Suspense, watch, type Component } from "vue";

import SiteFrame from "../app/components/SiteFrame.vue";
import type { Site } from "../app/composables/usePublicApi";
import HomePage from "../app/pages/index.vue";

const DONATION = "https://www.helloasso.com/associations/club-jdr/formulaires/1";
const MEMBERSHIP = {
  season: 2027,
  label: "Adhésion",
  price_cents: 1500,
  text_html: "<p>Les adhésions sont ouvertes.</p>",
  join_url: "https://questmaster.club-jdr.fr/adherer/",
};
const HOME = {
  figures: { players: 120, gms: 30, members: 40, open_games: 0, games_total: 900, systems: 60 },
  events: [],
  games: [],
  sessions: [],
  posts: [],
};

let layout: Site["PublicLayout"];
const followLink = vi.fn();

// What Nuxt auto-imports into the components' scripts.
beforeEach(() => {
  layout = {
    menu: [],
    discord_url: "https://discord.gg/club",
    questmaster_url: "https://questmaster.club-jdr.fr",
    donation_url: DONATION,
    association_html: "<p>Une association loi 1901.</p>",
    membership: MEMBERSHIP,
  };
  vi.stubGlobal("computed", computed);
  vi.stubGlobal("watch", watch);
  vi.stubGlobal("useSiteLayout", async () => ref(layout));
  vi.stubGlobal("usePublicApi", async () => ({ data: ref(HOME), error: ref(null) }));
  vi.stubGlobal("useSiteSeo", vi.fn());
  vi.stubGlobal("useProseLinks", () => followLink);
  vi.stubGlobal("useRoute", () => ({ fullPath: "/", meta: {} }));
  vi.stubGlobal("useConsent", () => ({}));
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

/** Mount a component whose setup awaits, as Nuxt does. */
async function mountAsync(component: Component) {
  const host = defineComponent({ render: () => h(Suspense, null, { default: () => h(component) }) });
  const empty = { render: () => null };
  const wrapper = mount(host, {
    global: {
      components: { ClientOnly: empty, CookieBanner: empty, NuxtLink: empty, SiteNavLinks: empty },
      stubs: { ClubHeader: true },
    },
  });
  await flushPromises();
  return wrapper;
}

describe("the home page's membership and association call-out", () => {
  it("shows joining beside the association while a season is open", async () => {
    const page = await mountAsync(HomePage);
    const callout = page.get("#adherer");

    expect(callout.attributes("aria-labelledby")).toBe("adherer-titre");
    expect(callout.find(".encart-duo").exists()).toBe(true);
    expect(callout.get(`a[href="${MEMBERSHIP.join_url}"]`).text()).toBe("Adhérer pour 2027");
    expect(callout.get(`a[href="${layout.discord_url}"]`).text()).toContain("Une question ?");
    expect(callout.text()).toContain("Une association loi 1901.");
    expect(callout.get(`a[href="${DONATION}"]`).classes()).toContain("btn-contour");

    for (const text of callout.findAll(".encart-texte")) await text.trigger("click");
    expect(followLink).toHaveBeenCalledTimes(2);
  });

  it("leaves out the links that are not set", async () => {
    layout = { ...layout, donation_url: null, discord_url: null };
    const callout = (await mountAsync(HomePage)).get("#adherer");

    expect(callout.text()).not.toContain("Faire un don");
    expect(callout.text()).not.toContain("Une question ?");
  });

  it("keeps the association alone, its donation first, when joining is closed", async () => {
    layout = { ...layout, membership: null };
    const page = await mountAsync(HomePage);
    const callout = page.get("#don");

    expect(page.find("#adherer").exists()).toBe(false);
    expect(callout.attributes("aria-labelledby")).toBe("asso-titre");
    expect(callout.find(".encart-seul").exists()).toBe(true);
    expect(callout.get(`a[href="${DONATION}"]`).classes()).toContain("btn-orange");
  });

  it("goes away without a season nor a donation link", async () => {
    layout = { ...layout, membership: null, donation_url: null };
    expect((await mountAsync(HomePage)).find(".adhesion").exists()).toBe(false);
  });
});

describe("the footer's donation link", () => {
  it("shows only once the form is set", async () => {
    expect((await mountAsync(SiteFrame)).get(`a[href="${DONATION}"]`).text()).toBe("Faire un don");
    layout = { ...layout, donation_url: null };
    expect((await mountAsync(SiteFrame)).text()).not.toContain("Faire un don");
  });
});
