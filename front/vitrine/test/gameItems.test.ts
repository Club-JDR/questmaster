import { mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick, onMounted, ref, useTemplateRef, watch } from "vue";

import GameImage from "../app/components/GameImage.vue";
import GameItem from "../app/components/GameItem.vue";
import SessionItem from "../app/components/SessionItem.vue";
import * as format from "../app/utils/format";
import { placesLabel } from "../app/utils/places";

// What Nuxt auto-imports into the components' scripts and templates.
beforeEach(() => {
  vi.stubGlobal("ref", ref);
  vi.stubGlobal("watch", watch);
  vi.stubGlobal("onMounted", onMounted);
  vi.stubGlobal("useTemplateRef", useTemplateRef);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const global = { components: { GameImage }, mocks: { ...format, placesLabel } };

const GAME = {
  slug: "les-masques",
  name: "Les Masques de Nyarlathotep",
  type: "campaign" as const,
  date: "2026-12-05T19:30:00Z",
  img: "https://i.imgur.com/masques.webp",
  system: "L'Appel de Cthulhu",
  gm: "notsag",
  party_size: 5,
  player_count: 3,
  party_selection: false,
};

describe("an open game's card", () => {
  it("shows its cover, day, format, seats and one gauge mark a seat", () => {
    const card = mount(GameItem, { props: { game: GAME, href: "/annonces/les-masques/" }, global });

    expect(card.find("img").attributes("src")).toBe(GAME.img);
    expect(card.find(".hexa").classes()).toContain("hexa-campagne");
    expect(card.find(".hexa").text()).toBe("05déc.");
    expect(card.find("a").attributes("href")).toBe("/annonces/les-masques/");
    expect(card.find(".format").text()).toBe("Campagne");
    expect(card.find(".places").text()).toContain("2 places sur 5");
    expect(card.findAll(".jauge i")).toHaveLength(5);
    expect(card.findAll(".jauge i.prise")).toHaveLength(3);
  });

  it("gives up the gauge for a large party", () => {
    const game = { ...GAME, type: "oneshot" as const, party_size: 20 };
    const card = mount(GameItem, { props: { game, href: "/" }, global });

    expect(card.find(".format").text()).toBe("One-shot");
    expect(card.find(".jauge").exists()).toBe(false);
  });

  it("stays open past its seats while the GM picks the players", () => {
    const game = { ...GAME, party_size: 4, player_count: 6, party_selection: true };
    const card = mount(GameItem, { props: { game, href: "/" }, global });

    expect(card.find(".places").text()).toContain("Sur sélection · 6 inscrit·es pour 4 places");
    expect(card.findAll(".jauge i.prise")).toHaveLength(4);
  });
});

describe("a next session's line", () => {
  const SESSION = { ...GAME, status: "open" as const, start: "2026-12-05T19:30:00Z" };

  it("shows the date over the title, system and GM, format and seats", () => {
    const line = mount(SessionItem, { props: { session: SESSION, href: "/x/" }, global });

    expect(line.find(".session-date").text()).toContain("Sam. 5 déc. · 20 h 30");
    expect(line.find(".session-titre").text()).toBe(GAME.name);
    expect(line.find(".session-meta").text()).toBe("L'Appel de Cthulhu · avec notsag");
    expect(line.find(".session-infos").text()).toContain("2 places sur 5");
  });

  it("says when registration is closed", () => {
    const session = { ...SESSION, status: "closed" as const };
    const line = mount(SessionItem, { props: { session, href: "/x/" }, global });

    expect(line.find(".session-infos").text()).toContain("Inscriptions closes");
  });

  it("stays open past its seats while the GM picks the players", () => {
    const session = { ...SESSION, player_count: 7, party_selection: true };
    const line = mount(SessionItem, { props: { session, href: "/x/" }, global });

    expect(line.find(".session-infos").text()).toContain("Sur sélection · 7 inscrit·es pour 5 places");
  });
});

describe("an announcement's cover", () => {
  it("leaves the backdrop alone without an image", () => {
    expect(mount(GameImage, { props: { src: null } }).find("img").exists()).toBe(false);
  });

  it("drops an image that fails to load, and tries a new one", async () => {
    const cover = mount(GameImage, { props: { src: "https://example.org/gone.webp" } });

    await cover.find("img").trigger("error");
    expect(cover.find("img").exists()).toBe(false);

    await cover.setProps({ src: "https://example.org/new.webp" });
    expect(cover.find("img").attributes("src")).toBe("https://example.org/new.webp");
  });

  it("drops an image that failed before the page came alive", async () => {
    vi.spyOn(HTMLImageElement.prototype, "complete", "get").mockReturnValue(true);
    vi.spyOn(HTMLImageElement.prototype, "naturalWidth", "get").mockReturnValue(0);

    const cover = mount(GameImage, { props: { src: "https://example.org/gone.webp" } });
    await nextTick();

    expect(cover.find("img").exists()).toBe(false);
  });
});
