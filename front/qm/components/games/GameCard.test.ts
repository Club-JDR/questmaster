import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";

import type { Schemas } from "@shared/api/client";

import GameCard from "./GameCard.vue";

const GAME = {
  slug: "la-nuit-des-des",
  name: "La Nuit des Dés",
  type: "oneshot",
  status: "open",
  length: "4h",
  restriction: "all",
  party_size: 4,
  display_date: "2026-12-05T19:30:00+00:00",
  gm: { id: "9", name: "Notsag", avatar: "/a.webp" },
  system: { id: 3, name: "L'Appel de Cthulhu", icon: null },
  player_count: 1,
} as unknown as Schemas["GameCard"];

function mountCard(reducedMotion = false) {
  vi.stubGlobal("matchMedia", () => ({ matches: reducedMotion }));
  const wrapper = mount(GameCard, {
    props: { game: GAME },
    global: { stubs: { RouterLink: { template: "<a><slot /></a>" } } },
  });
  wrapper.element.getBoundingClientRect = () => new DOMRect(0, 0, 200, 300);
  const link = wrapper.get<HTMLElement>(".game-card").element;
  return {
    link,
    async point(type: string, pointerType = "mouse") {
      const event = new MouseEvent(type, { clientX: 200, clientY: 0 });
      Object.defineProperty(event, "pointerType", { value: pointerType });
      wrapper.element.dispatchEvent(event);
      await nextTick();
    },
  };
}

afterEach(() => vi.unstubAllGlobals());

describe("GameCard image", () => {
  it("follows the game's image, after a broken one too", async () => {
    vi.stubGlobal("matchMedia", () => ({ matches: false }));
    const wrapper = mount(GameCard, {
      props: { game: { ...GAME, img: "/a.webp" } },
      global: { stubs: { RouterLink: { template: "<a><slot /></a>" } } },
    });
    const image = wrapper.get("img");
    expect(image.attributes("src")).toBe("/a.webp");
    await image.trigger("error");
    expect(image.attributes("src")).toContain("placeholder");
    await wrapper.setProps({ game: { ...GAME, img: "/b.webp" } });
    expect(image.attributes("src")).toBe("/b.webp");
  });
});

describe("GameCard tilt", () => {
  it("follows the mouse and levels out when it leaves", async () => {
    const { link, point } = mountCard();
    await point("pointermove");
    expect(link.style.transform).toBe("rotateX(10deg) rotateY(10deg) scale(1.02)");
    await point("pointerleave");
    expect(link.style.transform).toBe("");
  });

  it("stays flat on touch", async () => {
    const { link, point } = mountCard();
    await point("pointermove", "touch");
    expect(link.style.transform).toBe("");
  });

  it("stays flat under reduced motion", async () => {
    const { link, point } = mountCard(true);
    await point("pointermove");
    expect(link.style.transform).toBe("");
  });
});
