import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { computed, defineComponent, h, ref, Suspense, watch, type Component } from "vue";

import EditedText from "../app/components/EditedText.vue";
import HomeView from "../app/components/HomeView.vue";
import SiteFrame from "../app/components/SiteFrame.vue";
import type { Site } from "../app/composables/usePublicApi";

const DONATION = "https://www.helloasso.com/associations/club-jdr/formulaires/1";
const MEMBERSHIP = {
  season: 2027,
  label: "Adhésion",
  price_cents: 1500,
  text_html: "<p>Les adhésions sont ouvertes.</p>",
  join_url: "https://questmaster.club-jdr.fr/adherer/",
};
const TEXTS: Site["PublicHomeTexts"] = {
  hero_label: "Association",
  hero_title_html: "Des histoires, <em>ensemble</em>",
  hero_html: "<p>Des rôlistes.</p>",
  club_title: "Le club",
  club_html: "<p>Toute l'année.</p>",
  pillars: [1, 2, 3].map((n) => ({ title: `Colonne ${n}`, html: `<p>Texte ${n}.</p>` })),
  questmaster_title: "L'application",
  questmaster_html: "<p>Les annonces.</p>",
  signup_note_html: "<p>Rejoignez le Discord.</p>",
  association_title: "Une association de passionné·es",
  association_html: "<p>Une association loi 1901.</p>",
  donation_url: DONATION,
};
const HOME = {
  figures: { players: 120, gms: 30, members: 40, open_games: 0, games_total: 900, systems: 60 },
  events: [],
  games: [],
  sessions: [],
  posts: [],
};

let layout: Site["PublicLayout"];
let texts: Site["PublicHomeTexts"];
const followLink = vi.fn();

// What Nuxt auto-imports into the components' scripts.
beforeEach(() => {
  layout = {
    menu: [],
    discord_url: "https://discord.gg/club",
    questmaster_url: "https://questmaster.club-jdr.fr",
    donation_url: DONATION,
    membership: MEMBERSHIP,
  };
  texts = TEXTS;
  vi.stubGlobal("computed", computed);
  vi.stubGlobal("watch", watch);
  vi.stubGlobal("useSiteLayout", async () => ref(layout));
  vi.stubGlobal("useProseLinks", () => followLink);
  vi.stubGlobal("useRoute", () => ({ fullPath: "/", meta: {} }));
  vi.stubGlobal("useConsent", () => ({}));
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

/** Mount a component whose setup awaits, as Nuxt does. */
async function mountAsync(component: Component, props: Record<string, unknown> = {}) {
  const host = defineComponent({ render: () => h(Suspense, null, { default: () => h(component, props) }) });
  const empty = { render: () => null };
  const wrapper = mount(host, {
    global: {
      components: { EditedText, ClientOnly: empty, CookieBanner: empty, NuxtLink: empty, SiteNavLinks: empty },
      stubs: { ClubHeader: true },
    },
  });
  await flushPromises();
  return wrapper;
}

const mountHome = () => mountAsync(HomeView, { data: { ...HOME, texts } });

describe("the home page's texts", () => {
  it("shows those written in the admin, the title's coloured part included", async () => {
    const page = await mountHome();
    expect(page.get("h1").html()).toContain("<em>ensemble</em>");
    expect(page.findAll(".pilier").map((pillar) => pillar.text())).toEqual([
      "Colonne 1Texte 1.",
      "Colonne 2Texte 2.",
      "Colonne 3Texte 3.",
    ]);
    expect(page.findAll(".pilier svg path").length).toBeGreaterThanOrEqual(3);
    for (const text of ["Le club", "L'application", "Rejoignez le Discord."]) expect(page.text()).toContain(text);
  });
});

describe("the home page's membership and association call-out", () => {
  it("shows joining beside the association while a season is open", async () => {
    const page = await mountHome();
    const callout = page.get("#adherer");

    expect(callout.attributes("aria-labelledby")).toBe("adherer-titre");
    expect(callout.find(".encart-duo").exists()).toBe(true);
    expect(callout.get(`a[href="${MEMBERSHIP.join_url}"]`).text()).toBe("Adhérer pour 2027");
    expect(callout.get(`a[href="${layout.discord_url}"]`).text()).toContain("Une question ?");
    expect(callout.text()).toContain("Une association loi 1901.");
    expect(callout.get(`a[href="${DONATION}"]`).classes()).toContain("btn-contour");

    for (const text of callout.findAll(".texte-edite")) await text.trigger("click");
    expect(followLink).toHaveBeenCalledTimes(2);
  });

  it("leaves out the links that are not set", async () => {
    layout = { ...layout, discord_url: null };
    texts = { ...TEXTS, donation_url: null };
    const callout = (await mountHome()).get("#adherer");

    expect(callout.text()).not.toContain("Faire un don");
    expect(callout.text()).not.toContain("Une question ?");
  });

  it("keeps the association alone, its donation first, when joining is closed", async () => {
    layout = { ...layout, membership: null };
    const page = await mountHome();
    const callout = page.get("#don");

    expect(page.find("#adherer").exists()).toBe(false);
    expect(callout.attributes("aria-labelledby")).toBe("asso-titre");
    expect(callout.find(".encart-seul").exists()).toBe(true);
    expect(callout.get(`a[href="${DONATION}"]`).classes()).toContain("btn-orange");
  });

  it("goes away without a season nor a donation link", async () => {
    layout = { ...layout, membership: null };
    texts = { ...TEXTS, donation_url: null };
    expect((await mountHome()).find(".adhesion").exists()).toBe(false);
  });
});

describe("the footer's donation link", () => {
  it("shows only once the form is set", async () => {
    expect((await mountAsync(SiteFrame)).get(`a[href="${DONATION}"]`).text()).toBe("Faire un don");
    layout = { ...layout, donation_url: null };
    expect((await mountAsync(SiteFrame)).text()).not.toContain("Faire un don");
  });
});
